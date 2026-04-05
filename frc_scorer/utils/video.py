from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import cv2
import numpy as np

from frc_scorer.models import CropRect


@dataclass
class VideoInfo:
    path: Path
    fps: float
    frame_count: int
    width: int
    height: int

    @property
    def duration_seconds(self) -> float:
        if self.fps <= 0:
            return 0.0
        return self.frame_count / self.fps


def apply_crop(frame: np.ndarray, crop_rect: CropRect | None) -> np.ndarray:
    if crop_rect is None:
        return frame
    x0 = max(0, crop_rect.x)
    y0 = max(0, crop_rect.y)
    x1 = min(frame.shape[1], x0 + crop_rect.width)
    y1 = min(frame.shape[0], y0 + crop_rect.height)
    if x0 >= x1 or y0 >= y1:
        raise ValueError(f"Invalid crop rectangle for frame size {frame.shape[1]}x{frame.shape[0]}: {crop_rect}")
    return frame[y0:y1, x0:x1].copy()


def open_capture(video_path: str | Path) -> cv2.VideoCapture:
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise FileNotFoundError(f"Unable to open video: {video_path}")
    return capture


def probe_video(video_path: str | Path) -> VideoInfo:
    capture = open_capture(video_path)
    try:
        fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        return VideoInfo(Path(video_path), fps=fps, frame_count=frame_count, width=width, height=height)
    finally:
        capture.release()


def read_frame(video_path: str | Path, frame_index: int, crop_rect: CropRect | None = None) -> np.ndarray:
    capture = open_capture(video_path)
    try:
        capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
        ok, frame = capture.read()
        if not ok or frame is None:
            raise ValueError(f"Unable to read frame {frame_index} from {video_path}")
        return apply_crop(frame, crop_rect)
    finally:
        capture.release()


def iter_video(
    video_path: str | Path,
    crop_rect: CropRect | None = None,
    start_seconds: float = 0.0,
    end_seconds: float | None = None,
    frame_stride: int = 1,
) -> Iterator[tuple[int, float, np.ndarray]]:
    capture = open_capture(video_path)
    fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
    frame_stride = max(1, frame_stride)
    start_frame = timestamp_to_frame_index(start_seconds, fps) if fps > 0 else 0
    end_frame = timestamp_to_frame_index(end_seconds, fps) if fps > 0 and end_seconds is not None else None
    capture.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
    frame_index = start_frame
    try:
        while True:
            if end_frame is not None and frame_index > end_frame:
                break
            ok, frame = capture.read()
            if not ok or frame is None:
                break
            timestamp = frame_index / fps if fps > 0 else 0.0
            yield frame_index, timestamp, apply_crop(frame, crop_rect)
            for _ in range(frame_stride - 1):
                if end_frame is not None and frame_index + 1 > end_frame:
                    break
                if not capture.grab():
                    return
                frame_index += 1
            frame_index += 1
    finally:
        capture.release()


def timestamp_to_frame_index(timestamp_seconds: float, fps: float) -> int:
    return max(0, int(round(timestamp_seconds * fps)))
