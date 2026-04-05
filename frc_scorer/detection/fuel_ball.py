from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from frc_scorer.config import (
    BALL_MAX_TRACK_MISSES,
    BALL_MIN_CIRCULARITY,
    FIELD_MASK_TOP_RATIO,
    FUEL_RADIUS_MAX_PX,
    FUEL_RADIUS_MIN_PX,
)
from frc_scorer.models import FuelBallDetection


@dataclass
class _BallTrackState:
    track_id: int
    centroid: tuple[int, int]
    velocity: tuple[float, float]
    misses: int = 0


class FuelBallDetector:
    def __init__(self, hsv_config: dict[str, object], roi_mask: np.ndarray | None = None) -> None:
        self.hsv_config = hsv_config
        self.roi_mask = roi_mask
        self._next_track_id = 1
        self._tracks: dict[int, _BallTrackState] = {}
        self.last_mask: np.ndarray | None = None
        self.last_stats: dict[str, Any] = {}

    def detect(self, frame: np.ndarray) -> list[FuelBallDetection]:
        mask = self._yellow_mask(frame)
        self.last_mask = mask
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        candidates: list[tuple[tuple[int, int], int]] = []
        for contour in contours:
            area = cv2.contourArea(contour)
            perimeter = cv2.arcLength(contour, True)
            if area <= 0 or perimeter <= 0:
                continue
            circularity = 4 * np.pi * area / (perimeter * perimeter)
            if circularity < BALL_MIN_CIRCULARITY:
                continue
            (x, y), radius = cv2.minEnclosingCircle(contour)
            radius_i = int(radius)
            if not (FUEL_RADIUS_MIN_PX <= radius_i <= FUEL_RADIUS_MAX_PX):
                continue
            candidates.append(((int(x), int(y)), radius_i))

        detections = self._assign_tracks(candidates, frame.shape[0])
        self.last_stats = {
            "fuel_contours": len(contours),
            "fuel_candidates": len(candidates),
            "fuel_in_flight": sum(1 for detection in detections if detection.state == "in_flight"),
            "fuel_free": sum(1 for detection in detections if detection.state == "free"),
            "fuel_unknown": sum(1 for detection in detections if detection.state == "unknown"),
        }
        return detections

    def _yellow_mask(self, frame: np.ndarray) -> np.ndarray:
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        lower = np.array(self.hsv_config["lower"], dtype=np.uint8)
        upper = np.array(self.hsv_config["upper"], dtype=np.uint8)
        mask = cv2.inRange(hsv, lower, upper)
        cutoff = int(frame.shape[0] * FIELD_MASK_TOP_RATIO)
        if cutoff > 0:
            mask[:cutoff, :] = 0
        if self.roi_mask is not None:
            mask = cv2.bitwise_and(mask, self.roi_mask)
        kernel = np.ones((3, 3), dtype=np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        mask = cv2.GaussianBlur(mask, (5, 5), 0)
        return mask

    def _assign_tracks(self, candidates: list[tuple[tuple[int, int], int]], frame_height: int) -> list[FuelBallDetection]:
        used_tracks: set[int] = set()
        detections: list[FuelBallDetection] = []

        for centroid, radius in candidates:
            track = self._match_track(centroid, used_tracks)
            if track is None:
                track = _BallTrackState(track_id=self._next_track_id, centroid=centroid, velocity=(0.0, 0.0))
                self._tracks[track.track_id] = track
                self._next_track_id += 1
            velocity = (float(centroid[0] - track.centroid[0]), float(centroid[1] - track.centroid[1]))
            track.centroid = centroid
            track.velocity = velocity
            track.misses = 0
            used_tracks.add(track.track_id)
            state = self._classify_state(centroid, velocity, frame_height)
            detections.append(FuelBallDetection(centroid=centroid, radius_px=radius, state=state, velocity=velocity, track_id=track.track_id))

        for track_id in list(self._tracks):
            if track_id not in used_tracks:
                self._tracks[track_id].misses += 1
                if self._tracks[track_id].misses > BALL_MAX_TRACK_MISSES:
                    del self._tracks[track_id]

        return detections

    def _match_track(self, centroid: tuple[int, int], used_tracks: set[int]) -> _BallTrackState | None:
        best_track: _BallTrackState | None = None
        best_distance = 40.0
        for track in self._tracks.values():
            if track.track_id in used_tracks:
                continue
            distance = float(np.hypot(track.centroid[0] - centroid[0], track.centroid[1] - centroid[1]))
            if distance < best_distance:
                best_distance = distance
                best_track = track
        return best_track

    def _classify_state(self, centroid: tuple[int, int], velocity: tuple[float, float], frame_height: int) -> str:
        if velocity == (0.0, 0.0):
            return "unknown"
        upper_band = centroid[1] < int(frame_height * 0.65)
        moving_up = velocity[1] < -1.0
        if upper_band and moving_up:
            return "in_flight"
        if centroid[1] >= int(frame_height * 0.65) or abs(velocity[1]) <= 1.0:
            return "free"
        return "unknown"
