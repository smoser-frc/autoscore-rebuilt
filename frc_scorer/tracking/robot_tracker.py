from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import linear_sum_assignment

from frc_scorer.config import ROBOT_MAX_TRACK_MISSES, ROBOT_OCR_SAMPLE_EVERY_N_FRAMES
from frc_scorer.detection.robot import RobotDetector
from frc_scorer.models import RobotDetection, RobotTrack


@dataclass
class _TrackedRobot:
    track_id: int
    detection: RobotDetection
    team_number: int | None = None
    ocr_confidence: float = 0.0
    misses: int = 0


class RobotTracker:
    def __init__(self, detector: RobotDetector) -> None:
        self.detector = detector
        self._tracks: dict[int, _TrackedRobot] = {}
        self._next_track_id = 1

    def update(self, frame: np.ndarray, frame_index: int) -> list[RobotTrack]:
        enable_ocr = frame_index % ROBOT_OCR_SAMPLE_EVERY_N_FRAMES == 0
        detections = self.detector.detect(frame, enable_ocr=enable_ocr)
        if not self._tracks:
            for detection in detections:
                self._register_track(detection)
            return self._export_tracks()

        if detections:
            self._assign(detections)
        else:
            for track in self._tracks.values():
                track.misses += 1
        self._prune()
        return self._export_tracks()

    def _register_track(self, detection: RobotDetection) -> None:
        team_number, confidence = self.detector.lock_team_number(self._next_track_id, detection.alliance, detection.ocr_text)
        self._tracks[self._next_track_id] = _TrackedRobot(
            track_id=self._next_track_id,
            detection=detection,
            team_number=team_number,
            ocr_confidence=max(confidence, detection.ocr_confidence),
        )
        self._next_track_id += 1

    def _assign(self, detections: list[RobotDetection]) -> None:
        track_ids = list(self._tracks)
        cost = np.full((len(track_ids), len(detections)), fill_value=1e6, dtype=float)
        for row, track_id in enumerate(track_ids):
            track = self._tracks[track_id]
            for col, detection in enumerate(detections):
                if track.detection.alliance != detection.alliance:
                    continue
                cost[row, col] = np.hypot(track.detection.centroid[0] - detection.centroid[0], track.detection.centroid[1] - detection.centroid[1])

        rows, cols = linear_sum_assignment(cost)
        matched_tracks: set[int] = set()
        matched_detections: set[int] = set()
        for row, col in zip(rows, cols, strict=False):
            if cost[row, col] > 180:
                continue
            track_id = track_ids[row]
            detection = detections[col]
            track = self._tracks[track_id]
            track.detection = detection
            track.misses = 0
            team_number, confidence = self.detector.lock_team_number(track_id, detection.alliance, detection.ocr_text)
            if team_number is not None:
                track.team_number = team_number
            track.ocr_confidence = max(track.ocr_confidence, confidence, detection.ocr_confidence)
            matched_tracks.add(track_id)
            matched_detections.add(col)

        for track_id in track_ids:
            if track_id not in matched_tracks:
                self._tracks[track_id].misses += 1
        for idx, detection in enumerate(detections):
            if idx not in matched_detections:
                self._register_track(detection)

    def _prune(self) -> None:
        for track_id in list(self._tracks):
            if self._tracks[track_id].misses > ROBOT_MAX_TRACK_MISSES:
                del self._tracks[track_id]

    def _export_tracks(self) -> list[RobotTrack]:
        return [
            RobotTrack(
                track_id=track.track_id,
                centroid=track.detection.centroid,
                bbox=track.detection.bbox,
                alliance=track.detection.alliance,
                team_number=track.team_number,
                ocr_confidence=track.ocr_confidence,
            )
            for track in self._tracks.values()
        ]
