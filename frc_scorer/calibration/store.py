from __future__ import annotations

import json
from pathlib import Path

from frc_scorer.models import CalibrationData, FieldPolygonData


def calibration_path_for_video(video_path: str | Path) -> Path:
    video = Path(video_path)
    return video.with_suffix(f"{video.suffix}.calib.json")


def field_polygon_path_for_video(video_path: str | Path) -> Path:
    video = Path(video_path)
    return video.with_suffix(f"{video.suffix}.field.json")


def save_calibration(path: str | Path, calibration: CalibrationData) -> None:
    Path(path).write_text(json.dumps(calibration.to_json(), indent=2) + "\n", encoding="utf-8")


def load_calibration(path: str | Path) -> CalibrationData:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return CalibrationData(
        video=data["video"],
        crop_rect=tuple(data["crop_rect"]) if data.get("crop_rect") is not None else None,
        blue_hub_center=tuple(data["blue_hub_center"]),
        red_hub_center=tuple(data["red_hub_center"]),
        blue_outpost=tuple(data["blue_outpost"]),
        red_outpost=tuple(data["red_outpost"]),
        hub_ingress_radius_px=int(data["hub_ingress_radius_px"]),
        hub_approach_radius_px=int(data["hub_approach_radius_px"]),
        outpost_radius_px=int(data["outpost_radius_px"]),
        frame_width=int(data["frame_width"]),
        frame_height=int(data["frame_height"]),
        created_at=data["created_at"],
    )


def save_field_polygon(path: str | Path, field_polygon: FieldPolygonData) -> None:
    Path(path).write_text(json.dumps(field_polygon.to_json(), indent=2) + "\n", encoding="utf-8")


def load_field_polygon(path: str | Path) -> FieldPolygonData:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return FieldPolygonData(
        video=data["video"],
        crop_rect=tuple(data["crop_rect"]) if data.get("crop_rect") is not None else None,
        points=tuple(tuple(point) for point in data["points"]),  # type: ignore[arg-type]
        frame_width=int(data["frame_width"]),
        frame_height=int(data["frame_height"]),
        calibration_frame_seconds=float(data["calibration_frame_seconds"]),
        created_at=data["created_at"],
    )
