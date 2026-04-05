from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from frc_scorer.calibration.setup import collect_calibration, collect_field_polygon
from frc_scorer.calibration.store import (
    calibration_path_for_video,
    field_polygon_path_for_video,
    load_calibration,
    load_field_polygon,
    save_calibration,
    save_field_polygon,
)
from frc_scorer.calibration.zones import compute_zones
from frc_scorer.config import (
    BALL_ACTIVITY_HEIGHT_RATIO,
    DEFAULT_DEBUG_EVERY_N_FRAMES,
    DEFAULT_FRAME_STRIDE,
    HSV_BLUE_BUMPER_DEFAULT,
    HSV_RED_BUMPER_DEFAULT,
    HSV_YELLOW_FUEL_DEFAULT,
)
from frc_scorer.detection.fuel_ball import FuelBallDetector
from frc_scorer.detection.robot import RobotDetector
from frc_scorer.models import CropRect, FieldPolygon, FieldPolygonData
from frc_scorer.scoring.accumulator import ScoreAccumulator
from frc_scorer.scoring.output import render_human_readable, write_json_output
from frc_scorer.scoring.period import analysis_window_for_period, get_period_state, parse_period_selector
from frc_scorer.tracking.attribution import attribute_score
from frc_scorer.tracking.ball_tracker import BallTracker
from frc_scorer.tracking.ingress import IngressDetector
from frc_scorer.tracking.robot_tracker import RobotTracker
from frc_scorer.utils import viz
from frc_scorer.utils.video import iter_video, probe_video, read_frame


def _load_hsv(path: str | None) -> dict[str, Any]:
    data = (
        {
            "fuel": HSV_YELLOW_FUEL_DEFAULT,
            "red": HSV_RED_BUMPER_DEFAULT,
            "blue": HSV_BLUE_BUMPER_DEFAULT,
        }
        if not path
        else json.loads(Path(path).read_text(encoding="utf-8"))
    )
    if isinstance(data.get("red"), dict):
        data["red"] = [data["red"]]
    return data


def _parse_crop_rect(value: str | None) -> CropRect | None:
    if not value:
        return None
    parts = [int(part.strip()) for part in value.split(",")]
    if len(parts) != 4:
        raise ValueError("Crop must be x,y,width,height")
    x, y, width, height = parts
    if width <= 0 or height <= 0:
        raise ValueError("Crop width and height must be positive")
    return CropRect(x=x, y=y, width=width, height=height)


def _parse_field_polygon(value: str | None) -> FieldPolygon | None:
    if not value:
        return None
    parts = [int(part.strip()) for part in value.split(",")]
    if len(parts) != 8:
        raise ValueError("Field polygon must be x1,y1,x2,y2,x3,y3,x4,y4")
    points = tuple((parts[i], parts[i + 1]) for i in range(0, 8, 2))
    return FieldPolygon(points=points)  # type: ignore[arg-type]


def _build_roi_masks(frame_shape: tuple[int, int, int], field_polygon: FieldPolygon | None) -> tuple[np.ndarray | None, np.ndarray | None]:
    if field_polygon is None:
        return None, None
    height, width = frame_shape[:2]
    pts = np.array(field_polygon.points, dtype=np.int32)
    robot_mask = np.zeros((height, width), dtype=np.uint8)
    cv2.fillConvexPoly(robot_mask, pts, 255)

    x, y, w, h = cv2.boundingRect(pts)
    top = max(0, int(y - h * BALL_ACTIVITY_HEIGHT_RATIO))
    ball_poly = np.array([(x, top), (x + w, top), (x + w, y + h), (x, y + h)], dtype=np.int32)
    ball_mask = np.zeros((height, width), dtype=np.uint8)
    cv2.fillConvexPoly(ball_mask, ball_poly, 255)
    return robot_mask, ball_mask


def _render_debug_frame(
    frame: np.ndarray,
    state: Any,
    timestamp: float,
    zones: Any,
    fuel_detections: list[Any],
    robot_tracks: list[Any],
    fuel_detector: FuelBallDetector,
    robot_detector: RobotDetector,
    ingress_detector: IngressDetector,
    field_polygon: FieldPolygon | None,
    debug_stage: str,
    ingress_events: list[Any] | None = None,
) -> np.ndarray:
    debug_frame = frame.copy()
    if debug_stage in {"all", "fuel"} and fuel_detector.last_mask is not None:
        debug_frame = viz.overlay_mask(debug_frame, fuel_detector.last_mask, (0, 255, 255))
    if debug_stage in {"all", "robot"}:
        if robot_detector.last_masks.get("red") is not None:
            debug_frame = viz.overlay_mask(debug_frame, robot_detector.last_masks["red"], (0, 0, 255), alpha=0.2)
        if robot_detector.last_masks.get("blue") is not None:
            debug_frame = viz.overlay_mask(debug_frame, robot_detector.last_masks["blue"], (255, 0, 0), alpha=0.2)
        if robot_detector.last_motion_mask is not None:
            debug_frame = viz.overlay_mask(debug_frame, robot_detector.last_motion_mask, (255, 255, 255), alpha=0.1)
    if field_polygon is not None:
        viz.draw_polygon(debug_frame, list(field_polygon.points), (0, 255, 0))
    viz.draw_polygon(debug_frame, zones.blue_hub_ingress_polygon, (255, 0, 0))
    viz.draw_polygon(debug_frame, zones.red_hub_ingress_polygon, (0, 0, 255))
    for detection in fuel_detections:
        color = (0, 255, 255) if detection.state == "in_flight" else (0, 180, 180) if detection.state == "unknown" else (120, 120, 120)
        viz.draw_circle(debug_frame, detection.centroid, detection.radius_px, color)
        viz.draw_text(debug_frame, f"ball {detection.track_id} {detection.state}", (detection.centroid[0] + 8, detection.centroid[1] - 8), color)
    for track in robot_tracks:
        color = (255, 0, 0) if track.alliance == "blue" else (0, 0, 255)
        viz.draw_bbox(debug_frame, track.bbox, color, label=f"{track.team_number or '?'}")
    if ingress_events:
        for idx, event in enumerate(ingress_events):
            center = zones.blue_hub_center if event.alliance == "blue" else zones.red_hub_center
            viz.draw_text(debug_frame, f"score {event.alliance}", (center[0] + 10, center[1] + 30 + idx * 20), (255, 255, 255))
    viz.draw_text(debug_frame, f"{state.period} blue={state.blue_active} red={state.red_active}", (20, 30))
    viz.draw_text(debug_frame, f"video_t={timestamp:.2f}s match_t={state.match_seconds:.2f}s", (20, 54))
    fuel_stats = fuel_detector.last_stats
    robot_stats = robot_detector.last_stats
    ingress_stats = ingress_detector.last_stats
    lines = [
        f"fuel contours={fuel_stats.get('fuel_contours', 0)} candidates={fuel_stats.get('fuel_candidates', 0)} in_flight={fuel_stats.get('fuel_in_flight', 0)}",
        f"robot total={robot_stats.get('robot_total_detections', 0)} red={robot_stats.get('robot_red_detections', 0)} blue={robot_stats.get('robot_blue_detections', 0)} ocr={robot_stats.get('robot_ocr_enabled', False)}",
        f"ingress blue act/inact={ingress_stats.get('ingress_blue_inside_active', 0)}/{ingress_stats.get('ingress_blue_inside_inactive', 0)} red act/inact={ingress_stats.get('ingress_red_inside_active', 0)}/{ingress_stats.get('ingress_red_inside_inactive', 0)}",
        f"gate blue act/inact={ingress_stats.get('ingress_blue_gate_active', 0)}/{ingress_stats.get('ingress_blue_gate_inactive', 0)} red act/inact={ingress_stats.get('ingress_red_gate_active', 0)}/{ingress_stats.get('ingress_red_gate_inactive', 0)}",
    ]
    for idx, line in enumerate(lines):
        viz.draw_text(debug_frame, line, (20, 84 + idx * 24))
    return debug_frame


def _write_inspect_outputs(
    output_dir: Path,
    frame_index: int,
    frame: np.ndarray,
    debug_frame: np.ndarray,
    fuel_detector: FuelBallDetector,
    robot_detector: RobotDetector,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    viz.save_frame(frame, output_dir / f"inspect_{frame_index:06d}_raw.jpg")
    viz.save_frame(debug_frame, output_dir / f"inspect_{frame_index:06d}_annotated.jpg")
    if fuel_detector.last_mask is not None:
        viz.save_frame(viz.mask_to_bgr(fuel_detector.last_mask), output_dir / f"inspect_{frame_index:06d}_fuel_mask.jpg")
    if robot_detector.last_masks.get("red") is not None:
        viz.save_frame(viz.mask_to_bgr(robot_detector.last_masks["red"]), output_dir / f"inspect_{frame_index:06d}_robot_red_mask.jpg")
    if robot_detector.last_masks.get("blue") is not None:
        viz.save_frame(viz.mask_to_bgr(robot_detector.last_masks["blue"]), output_dir / f"inspect_{frame_index:06d}_robot_blue_mask.jpg")
    if robot_detector.last_motion_mask is not None:
        viz.save_frame(viz.mask_to_bgr(robot_detector.last_motion_mask), output_dir / f"inspect_{frame_index:06d}_robot_motion_mask.jpg")


def _field_polygon_from_data(field_data: FieldPolygonData) -> FieldPolygon:
    return FieldPolygon(points=field_data.points)


def _load_shift_totals(path: str | None) -> dict[str, Any] | None:
    if not path:
        return None
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _ensure_calibration(
    video: str,
    use_saved_cal: bool,
    crop_rect: CropRect | None,
    calibration_frame_seconds: float,
) -> Any:
    cal_path = calibration_path_for_video(video)
    if cal_path.exists():
        calibration = load_calibration(cal_path)
        stored_crop = calibration.crop_rect
        requested_crop = (crop_rect.x, crop_rect.y, crop_rect.width, crop_rect.height) if crop_rect is not None else None
        if stored_crop != requested_crop:
            raise ValueError(
                f"Calibration crop mismatch for {cal_path}: saved={stored_crop} requested={requested_crop}. "
                "Delete the calib file or rerun with matching --crop."
            )
        return calibration
    if use_saved_cal:
        raise FileNotFoundError(f"Saved calibration requested but missing: {cal_path}")
    calibration = collect_calibration(video, crop_rect=crop_rect, calibration_frame_seconds=calibration_frame_seconds)
    save_calibration(cal_path, calibration)
    return calibration


def _ensure_field_polygon(
    video: str,
    crop_rect: CropRect | None,
    calibration_frame_seconds: float,
    field_polygon_arg: FieldPolygon | None,
) -> FieldPolygon | None:
    if field_polygon_arg is not None:
        return field_polygon_arg

    field_path = field_polygon_path_for_video(video)
    requested_crop = (crop_rect.x, crop_rect.y, crop_rect.width, crop_rect.height) if crop_rect is not None else None
    if field_path.exists():
        field_data = load_field_polygon(field_path)
        if field_data.crop_rect != requested_crop:
            raise ValueError(
                f"Field polygon crop mismatch for {field_path}: saved={field_data.crop_rect} requested={requested_crop}. "
                "Delete the field file or rerun with matching --crop."
            )
        return _field_polygon_from_data(field_data)

    field_data = collect_field_polygon(video, crop_rect=crop_rect, calibration_frame_seconds=calibration_frame_seconds)
    save_field_polygon(field_path, field_data)
    return _field_polygon_from_data(field_data)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Analyze an FRC 2026 REBUILT match video.")
    parser.add_argument("--video", required=True)
    parser.add_argument("--blue", nargs=3, required=True, type=int)
    parser.add_argument("--red", nargs=3, required=True, type=int)
    parser.add_argument("--match-start", required=True, type=float)
    parser.add_argument("--auto-winner", required=True, choices=("blue", "red"))
    parser.add_argument("--hsv")
    parser.add_argument("--shift-totals")
    parser.add_argument("--use-saved-cal", action="store_true")
    parser.add_argument("--output")
    parser.add_argument("--debug", action="store_true")
    parser.add_argument("--debug-stage", choices=("all", "fuel", "robot", "ingress"), default="all", help="Choose which stage to emphasize in debug artifacts")
    parser.add_argument("--debug-video", action="store_true", help="Write an annotated debug video for the processed window")
    parser.add_argument("--inspect-frame", type=int, help="Write masks and overlays for one absolute frame index and exit")
    parser.add_argument("--inspect-frame-context", type=int, default=30, help="Warm the detector/tracker over this many prior frames before --inspect-frame")
    parser.add_argument("--crop", help="Optional crop rectangle as x,y,width,height")
    parser.add_argument("--field-polygon", help="Optional robot travel polygon as x1,y1,x2,y2,x3,y3,x4,y4")
    parser.add_argument("--analysis-start", type=float, default=0.0, help="Only analyze video at or after this absolute video timestamp in seconds")
    parser.add_argument("--analysis-end", type=float, help="Only analyze video up to this absolute video timestamp in seconds")
    parser.add_argument(
        "--period",
        type=parse_period_selector,
        help="Analyze one match scoring period relative to --match-start; accepts 1-7, auto, transition, shift1, shift2, shift3, shift4, endgame",
    )
    parser.add_argument("--frame-stride", type=int, default=DEFAULT_FRAME_STRIDE, help="Process every Nth frame; larger is faster")
    parser.add_argument(
        "--calibration-frame-seconds",
        type=float,
        default=15.0,
        help="Timestamp to open for first-run calibration clicks; defaults to 15 seconds",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    crop_rect = _parse_crop_rect(args.crop)
    field_polygon = _parse_field_polygon(args.field_polygon)
    hsv = _load_hsv(args.hsv)
    shift_totals = _load_shift_totals(args.shift_totals)
    analysis_start = args.analysis_start
    analysis_end = args.analysis_end
    if args.period is not None:
        analysis_start, analysis_end = analysis_window_for_period(args.match_start, args.period)
    window_source = f"period={args.period}" if args.period is not None else "explicit timestamps"
    info = probe_video(args.video)
    calibration = _ensure_calibration(
        args.video,
        args.use_saved_cal,
        crop_rect,
        args.calibration_frame_seconds,
    )
    field_polygon = _ensure_field_polygon(
        args.video,
        crop_rect,
        args.calibration_frame_seconds,
        field_polygon,
    )
    zones = compute_zones(calibration)
    first_frame = next(iter_video(args.video, crop_rect=crop_rect, start_seconds=analysis_start, end_seconds=analysis_start, frame_stride=1), None)
    if first_frame is None:
        raise ValueError("Unable to read a frame inside the requested analysis window")
    _, _, sample_frame = first_frame
    robot_roi_mask, ball_roi_mask = _build_roi_masks(sample_frame.shape, field_polygon)

    fuel_detector = FuelBallDetector(hsv["fuel"], roi_mask=ball_roi_mask)
    robot_detector = RobotDetector(
        red_teams=args.red,
        blue_teams=args.blue,
        red_ranges=hsv.get("red", HSV_RED_BUMPER_DEFAULT),
        blue_range=hsv.get("blue", HSV_BLUE_BUMPER_DEFAULT),
        roi_mask=robot_roi_mask,
    )
    robot_tracker = RobotTracker(robot_detector)
    frame_height = crop_rect.height if crop_rect is not None else info.height
    ball_tracker = BallTracker(frame_height)
    ingress_detector = IngressDetector(zones)
    accumulator = ScoreAccumulator(blue_teams=args.blue, red_teams=args.red, match_start=args.match_start, auto_winner=args.auto_winner, shift_totals=shift_totals)
    diagnostics = {
        "processed_frames": 0,
        "fuel_contours": 0,
        "fuel_candidates": 0,
        "fuel_in_flight": 0,
        "fuel_free": 0,
        "fuel_unknown": 0,
        "robot_total_detections": 0,
        "robot_red_detections": 0,
        "robot_blue_detections": 0,
        "robot_motion_pixels": 0,
        "ingress_eligible_checked": 0,
        "ingress_recent_in_flight_used": 0,
        "ingress_blue_inside": 0,
        "ingress_blue_gate": 0,
        "ingress_blue_inside_active": 0,
        "ingress_blue_inside_inactive": 0,
        "ingress_blue_gate_active": 0,
        "ingress_blue_gate_inactive": 0,
        "ingress_red_inside": 0,
        "ingress_red_gate": 0,
        "ingress_red_inside_active": 0,
        "ingress_red_inside_inactive": 0,
        "ingress_red_gate_active": 0,
        "ingress_red_gate_inactive": 0,
        "ingress_events": 0,
    }

    if args.inspect_frame is not None:
        start_frame = max(0, args.inspect_frame - max(0, args.inspect_frame_context))
        frame = None
        fuel_detections = []
        robot_tracks = []
        ingress_events = []
        inspect_timestamp = args.inspect_frame / info.fps
        state = get_period_state(inspect_timestamp, args.match_start, args.auto_winner)
        for warm_frame_index in range(start_frame, args.inspect_frame + 1):
            warm_frame = read_frame(args.video, warm_frame_index, crop_rect=crop_rect)
            warm_timestamp = warm_frame_index / info.fps
            warm_state = get_period_state(warm_timestamp, args.match_start, args.auto_winner)
            fuel_detections = fuel_detector.detect(warm_frame)
            robot_tracks = robot_tracker.update(warm_frame, frame_index=warm_frame_index)
            ingress_events = ingress_detector.update(warm_frame_index, warm_timestamp, warm_state, fuel_detections)
            if warm_frame_index == args.inspect_frame:
                frame = warm_frame
                inspect_timestamp = warm_timestamp
                state = warm_state
        if frame is None:
            raise ValueError(f"Unable to inspect frame {args.inspect_frame}")
        debug_frame = _render_debug_frame(
            frame,
            state,
            inspect_timestamp,
            zones,
            fuel_detections,
            robot_tracks,
            fuel_detector,
            robot_detector,
            ingress_detector,
            field_polygon,
            args.debug_stage,
            ingress_events=ingress_events,
        )
        _write_inspect_outputs(Path("debug"), args.inspect_frame, frame, debug_frame, fuel_detector, robot_detector)
        print(
            f"[inspect] wrote debug artifacts for frame {args.inspect_frame} to debug/ "
            f"using context frames {start_frame}..{args.inspect_frame}"
        )
        return 0

    video_writer = None
    if args.debug_video:
        debug_video_path = Path("debug") / "annotated.mp4"
        video_writer = viz.create_video_writer(debug_video_path, max(1.0, info.fps / max(1, args.frame_stride)), (sample_frame.shape[1], sample_frame.shape[0]))

    print(
        f"[analysis-window] source={window_source} "
        f"video_start={analysis_start:.2f}s "
        f"video_end={analysis_end if analysis_end is not None else info.duration_seconds:.2f}s "
        f"duration={(analysis_end if analysis_end is not None else info.duration_seconds) - analysis_start:.2f}s "
        f"match_start={args.match_start:.2f}s"
    )

    last_progress_second = -1
    processed_frames = 0
    fuel_candidates = 0
    ingress_count = 0
    for frame_index, timestamp, frame in iter_video(
        args.video,
        crop_rect=crop_rect,
        start_seconds=analysis_start,
        end_seconds=analysis_end,
        frame_stride=args.frame_stride,
    ):
        processed_frames += 1
        diagnostics["processed_frames"] += 1
        state = get_period_state(timestamp, args.match_start, args.auto_winner)
        fuel_detections = fuel_detector.detect(frame)
        fuel_candidates += len(fuel_detections)
        for key, value in fuel_detector.last_stats.items():
            diagnostics[key] += int(value)
        robot_tracks = robot_tracker.update(frame, frame_index=frame_index)
        for key, value in robot_detector.last_stats.items():
            if key != "robot_ocr_enabled":
                diagnostics[key] += int(value)
        ball_tracker.update(fuel_detections)
        ingress_events = ingress_detector.update(frame_index, timestamp, state, fuel_detections)
        ingress_count += len(ingress_events)
        for key, value in ingress_detector.last_stats.items():
            diagnostics[key] += int(value)
        for event in ingress_events:
            trajectory = ball_tracker.trajectory_for_event(event)
            attributed = attribute_score(trajectory, robot_tracks, zones)
            accumulator.add(attributed)

        current_progress = int(timestamp)
        if current_progress % 5 == 0 and current_progress != last_progress_second:
            print(
                f"[progress] t={current_progress:>3}s"
                f" processed_frames={processed_frames}"
                f" fuel_detections={fuel_candidates}"
                f" ingress_events={ingress_count}"
                f" attributed_scores={len(accumulator.events)}"
            )
            last_progress_second = current_progress

        if args.debug and frame_index % DEFAULT_DEBUG_EVERY_N_FRAMES == 0:
            debug_frame = _render_debug_frame(
                frame,
                state,
                timestamp,
                zones,
                fuel_detections,
                robot_tracks,
                fuel_detector,
                robot_detector,
                ingress_detector,
                field_polygon,
                args.debug_stage,
                ingress_events=ingress_events,
            )
            viz.save_frame(debug_frame, Path("debug") / f"frame_{frame_index:06d}.jpg")
        if video_writer is not None:
            debug_frame = _render_debug_frame(
                frame,
                state,
                timestamp,
                zones,
                fuel_detections,
                robot_tracks,
                fuel_detector,
                robot_detector,
                ingress_detector,
                field_polygon,
                args.debug_stage,
                ingress_events=ingress_events,
            )
            video_writer.write(debug_frame)

    if video_writer is not None:
        video_writer.release()

    meta = {
        "video": args.video,
        "crop_rect": [crop_rect.x, crop_rect.y, crop_rect.width, crop_rect.height] if crop_rect is not None else None,
        "field_polygon": [value for point in field_polygon.points for value in point] if field_polygon is not None else None,
        "analysis_start": analysis_start,
        "analysis_end": analysis_end,
        "period": args.period,
        "frame_stride": args.frame_stride,
        "match_start_ts": args.match_start,
        "auto_winner": args.auto_winner,
        "shift_totals_provided": bool(shift_totals),
        "diagnostics": diagnostics,
        "processed_at": datetime.now(UTC).isoformat(),
    }
    result = accumulator.build_result(meta)
    text = render_human_readable(result)
    print(text)
    if args.output:
        write_json_output(result, args.output)
    return 0
