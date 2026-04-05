from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


def draw_polygon(frame: np.ndarray, points: list[tuple[int, int]], color: tuple[int, int, int], thickness: int = 2) -> np.ndarray:
    if not points:
        return frame
    pts = np.array(points, dtype=np.int32).reshape((-1, 1, 2))
    cv2.polylines(frame, [pts], isClosed=True, color=color, thickness=thickness)
    return frame


def draw_circle(frame: np.ndarray, center: tuple[int, int], radius: int, color: tuple[int, int, int], thickness: int = 2) -> np.ndarray:
    cv2.circle(frame, center, radius, color, thickness)
    return frame


def draw_bbox(frame: np.ndarray, bbox: tuple[int, int, int, int], color: tuple[int, int, int], label: str | None = None) -> np.ndarray:
    x, y, w, h = bbox
    cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
    if label:
        cv2.putText(frame, label, (x, max(20, y - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2, cv2.LINE_AA)
    return frame


def draw_text(frame: np.ndarray, text: str, origin: tuple[int, int], color: tuple[int, int, int] = (255, 255, 255)) -> np.ndarray:
    cv2.putText(frame, text, origin, cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2, cv2.LINE_AA)
    return frame


def save_frame(frame: np.ndarray, output_path: str | Path) -> None:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), frame)


def mask_to_bgr(mask: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(mask, cv2.COLOR_GRAY2BGR)


def overlay_mask(frame: np.ndarray, mask: np.ndarray, color: tuple[int, int, int], alpha: float = 0.35) -> np.ndarray:
    overlay = frame.copy()
    overlay[mask > 0] = color
    return cv2.addWeighted(overlay, alpha, frame, 1.0 - alpha, 0)


def create_video_writer(output_path: str | Path, fps: float, frame_size: tuple[int, int]) -> cv2.VideoWriter:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    return cv2.VideoWriter(str(path), fourcc, fps, frame_size)
