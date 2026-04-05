from __future__ import annotations

from datetime import datetime, UTC
from pathlib import Path

import cv2
import numpy as np

from frc_scorer.config import HUB_APPROACH_RADIUS_PX, HUB_INGRESS_RADIUS_PX, OUTPOST_RADIUS_PX
from frc_scorer.models import CalibrationData, CropRect, FieldPolygonData
from frc_scorer.utils.video import probe_video, read_frame, timestamp_to_frame_index

_PROMPTS = [
    "Click blue hub opening center",
    "Click red hub opening center",
    "Click blue outpost",
    "Click red outpost",
]

_FIELD_PROMPTS = [
    "Click field polygon corner 1",
    "Click field polygon corner 2",
    "Click field polygon corner 3",
    "Click field polygon corner 4",
]


def collect_calibration(
    video_path: str | Path,
    crop_rect: CropRect | None = None,
    calibration_frame_seconds: float = 15.0,
) -> CalibrationData:
    info = probe_video(video_path)
    frame_index = timestamp_to_frame_index(calibration_frame_seconds, info.fps)
    if info.frame_count > 0:
        frame_index = min(frame_index, max(0, info.frame_count - 1))
    frame = read_frame(video_path, frame_index, crop_rect=crop_rect)
    clicks: list[tuple[int, int]] = []
    window_name = "Calibration"

    def on_mouse(event: int, x: int, y: int, flags: int, param: object) -> None:
        del flags, param
        if event == cv2.EVENT_LBUTTONDOWN and len(clicks) < 4:
            clicks.append((x, y))

    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
    cv2.setMouseCallback(window_name, on_mouse)

    try:
        while True:
            display = frame.copy()
            prompt = _PROMPTS[min(len(clicks), len(_PROMPTS) - 1)]
            cv2.putText(display, prompt, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2, cv2.LINE_AA)
            cv2.putText(display, f"Calibration frame: {calibration_frame_seconds:.1f}s", (20, 75), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2, cv2.LINE_AA)
            if crop_rect is not None:
                cv2.putText(display, f"Crop x={crop_rect.x} y={crop_rect.y} w={crop_rect.width} h={crop_rect.height}", (20, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2, cv2.LINE_AA)
            for idx, click in enumerate(clicks):
                cv2.circle(display, click, 8, (0, 255, 255), -1)
                cv2.putText(display, str(idx + 1), (click[0] + 10, click[1] - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2, cv2.LINE_AA)
            cv2.imshow(window_name, display)
            key = cv2.waitKey(20) & 0xFF
            if key == ord("q"):
                raise KeyboardInterrupt("Calibration canceled")
            if key == ord("r"):
                clicks.clear()
            if len(clicks) == 4:
                break
    finally:
        cv2.destroyWindow(window_name)

    return CalibrationData(
        video=str(video_path),
        crop_rect=(crop_rect.x, crop_rect.y, crop_rect.width, crop_rect.height) if crop_rect is not None else None,
        blue_hub_center=clicks[0],
        red_hub_center=clicks[1],
        blue_outpost=clicks[2],
        red_outpost=clicks[3],
        hub_ingress_radius_px=HUB_INGRESS_RADIUS_PX,
        hub_approach_radius_px=HUB_APPROACH_RADIUS_PX,
        outpost_radius_px=OUTPOST_RADIUS_PX,
        frame_width=frame.shape[1],
        frame_height=frame.shape[0],
        created_at=datetime.now(UTC).isoformat(),
    )


def collect_field_polygon(
    video_path: str | Path,
    crop_rect: CropRect | None = None,
    calibration_frame_seconds: float = 15.0,
) -> FieldPolygonData:
    info = probe_video(video_path)
    frame_index = timestamp_to_frame_index(calibration_frame_seconds, info.fps)
    if info.frame_count > 0:
        frame_index = min(frame_index, max(0, info.frame_count - 1))
    frame = read_frame(video_path, frame_index, crop_rect=crop_rect)
    clicks: list[tuple[int, int]] = []
    window_name = "Field Polygon"

    def on_mouse(event: int, x: int, y: int, flags: int, param: object) -> None:
        del flags, param
        if event == cv2.EVENT_LBUTTONDOWN and len(clicks) < 4:
            clicks.append((x, y))

    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
    cv2.setMouseCallback(window_name, on_mouse)

    try:
        while True:
            display = frame.copy()
            prompt = _FIELD_PROMPTS[min(len(clicks), len(_FIELD_PROMPTS) - 1)]
            cv2.putText(display, prompt, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2, cv2.LINE_AA)
            cv2.putText(display, f"Calibration frame: {calibration_frame_seconds:.1f}s", (20, 75), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2, cv2.LINE_AA)
            cv2.putText(display, "Click the four field travel corners in order. R resets. Q quits.", (20, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2, cv2.LINE_AA)
            if crop_rect is not None:
                cv2.putText(display, f"Crop x={crop_rect.x} y={crop_rect.y} w={crop_rect.width} h={crop_rect.height}", (20, 145), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2, cv2.LINE_AA)
            for idx, click in enumerate(clicks):
                cv2.circle(display, click, 8, (0, 255, 0), -1)
                cv2.putText(display, str(idx + 1), (click[0] + 10, click[1] - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2, cv2.LINE_AA)
            if len(clicks) >= 2:
                pts = np.array(clicks, dtype=np.int32).reshape((-1, 1, 2))
                cv2.polylines(display, [pts], False, (0, 255, 0), 2)
            cv2.imshow(window_name, display)
            key = cv2.waitKey(20) & 0xFF
            if key == ord("q"):
                raise KeyboardInterrupt("Field polygon calibration canceled")
            if key == ord("r"):
                clicks.clear()
            if len(clicks) == 4:
                break
    finally:
        cv2.destroyWindow(window_name)

    return FieldPolygonData(
        video=str(video_path),
        crop_rect=(crop_rect.x, crop_rect.y, crop_rect.width, crop_rect.height) if crop_rect is not None else None,
        points=(clicks[0], clicks[1], clicks[2], clicks[3]),
        frame_width=frame.shape[1],
        frame_height=frame.shape[0],
        calibration_frame_seconds=calibration_frame_seconds,
        created_at=datetime.now(UTC).isoformat(),
    )
