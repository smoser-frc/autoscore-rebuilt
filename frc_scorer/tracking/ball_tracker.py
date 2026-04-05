from __future__ import annotations

from collections import defaultdict

import numpy as np

from frc_scorer.config import LAUNCH_SEARCH_Y_OFFSET_PX, MIN_POINTS_FOR_FIT, ROBOT_HEIGHT_BAND_PX
from frc_scorer.models import BallTrajectory, FuelBallDetection, IngressEvent


class BallTracker:
    def __init__(self, frame_height: int) -> None:
        self.frame_height = frame_height
        self._history: dict[int, list[tuple[int, int]]] = defaultdict(list)

    def update(self, detections: list[FuelBallDetection]) -> None:
        for detection in detections:
            if detection.state == "in_flight":
                history = self._history[detection.track_id]
                history.append(detection.centroid)
                if len(history) > 20:
                    del history[0]

    def trajectory_for_event(self, event: IngressEvent) -> BallTrajectory:
        positions = list(self._history.get(event.ball_track_id, []))
        if len(positions) < 2:
            return BallTrajectory(track_id=event.ball_track_id, ingress_event=event, positions=positions, launch_point=None, fit_quality="failed")
        if len(positions) == 2:
            return BallTrajectory(track_id=event.ball_track_id, ingress_event=event, positions=positions, launch_point=positions[0], fit_quality="low")

        launch_y = self.frame_height - ROBOT_HEIGHT_BAND_PX + LAUNCH_SEARCH_Y_OFFSET_PX
        xs = np.array([point[0] for point in positions], dtype=float)
        ys = np.array([point[1] for point in positions], dtype=float)
        try:
            coeffs = np.polyfit(xs, ys, 2)
            candidate_xs = np.linspace(xs.min() - 100, xs.max() + 100, 200)
            candidate_ys = np.polyval(coeffs, candidate_xs)
            idx = int(np.argmin(np.abs(candidate_ys - launch_y)))
            launch_point = (int(candidate_xs[idx]), int(candidate_ys[idx]))
            residual = float(np.mean(np.abs(np.polyval(coeffs, xs) - ys)))
            if len(positions) >= 5 and residual < 12:
                quality = "high"
            elif len(positions) >= MIN_POINTS_FOR_FIT and residual < 30:
                quality = "medium"
            else:
                quality = "low"
            return BallTrajectory(track_id=event.ball_track_id, ingress_event=event, positions=positions, launch_point=launch_point, fit_quality=quality)
        except np.linalg.LinAlgError:
            return BallTrajectory(track_id=event.ball_track_id, ingress_event=event, positions=positions, launch_point=None, fit_quality="failed")

