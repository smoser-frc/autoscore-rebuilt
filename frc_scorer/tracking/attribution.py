from __future__ import annotations

import math

from frc_scorer.config import ATTRIBUTION_MAX_DISTANCE_PX
from frc_scorer.models import AttributedScore, BallTrajectory, RobotTrack, ZoneSet


def _point_in_bbox(point: tuple[int, int], bbox: tuple[int, int, int, int]) -> bool:
    x, y, w, h = bbox
    return x <= point[0] <= x + w and y <= point[1] <= y + h


def _distance(a: tuple[int, int], b: tuple[int, int]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def attribute_score(trajectory: BallTrajectory, robot_tracks: list[RobotTrack], zones: ZoneSet) -> AttributedScore:
    launch_point = trajectory.launch_point
    if launch_point is None:
        return AttributedScore(ingress_event=trajectory.ingress_event, team_number=None, source="unattributed", confidence="low", uncertainty_balls=1)

    matching = [track for track in robot_tracks if _point_in_bbox(launch_point, track.bbox)]
    if len(matching) == 1:
        confidence = "high" if trajectory.fit_quality == "high" else "medium"
        uncertainty = 0 if confidence == "high" else 1
        return AttributedScore(
            ingress_event=trajectory.ingress_event,
            team_number=matching[0].team_number,
            source="robot",
            confidence=confidence,
            uncertainty_balls=uncertainty,
        )

    active_center = zones.blue_outpost_center if trajectory.ingress_event.alliance == "blue" else zones.red_outpost_center
    if _distance(launch_point, active_center) <= zones.outpost_radius_px:
        return AttributedScore(ingress_event=trajectory.ingress_event, team_number=None, source="human_player", confidence="medium", uncertainty_balls=1)

    nearby = [track for track in robot_tracks if _distance(launch_point, track.centroid) <= ATTRIBUTION_MAX_DISTANCE_PX]
    if len(nearby) == 1:
        confidence = "medium" if trajectory.fit_quality in {"high", "medium"} else "low"
        return AttributedScore(
            ingress_event=trajectory.ingress_event,
            team_number=nearby[0].team_number,
            source="robot",
            confidence=confidence,
            uncertainty_balls=1 if confidence == "medium" else 2,
        )

    return AttributedScore(ingress_event=trajectory.ingress_event, team_number=None, source="unattributed", confidence="low", uncertainty_balls=1)

