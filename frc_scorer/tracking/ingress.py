from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from frc_scorer.config import HUB_SCORING_RADIUS_MULTIPLIER, INGRESS_DEBOUNCE_FRAMES, INGRESS_RECENT_IN_FLIGHT_FRAMES
from frc_scorer.models import FuelBallDetection, IngressEvent, PeriodState, ZoneSet


@dataclass
class _HubState:
    last_trigger_frame: int = -10_000


class IngressDetector:
    def __init__(self, zones: ZoneSet) -> None:
        self.zones = zones
        self._previous_inside: dict[int, dict[str, bool]] = {}
        self._hub_state = {"blue": _HubState(), "red": _HubState()}
        self._last_in_flight_frame: dict[int, int] = {}
        self.last_stats: dict[str, Any] = {}

    @staticmethod
    def _inside_scoring_gate(point: tuple[int, int], center: tuple[int, int], base_radius: float) -> bool:
        return float(np.hypot(point[0] - center[0], point[1] - center[1])) <= base_radius * HUB_SCORING_RADIUS_MULTIPLIER

    def update(self, frame_index: int, timestamp: float, period_state: PeriodState, detections: list[FuelBallDetection]) -> list[IngressEvent]:
        events: list[IngressEvent] = []
        blue_poly = np.array(self.zones.blue_hub_ingress_polygon, dtype=np.int32)
        red_poly = np.array(self.zones.red_hub_ingress_polygon, dtype=np.int32)
        eligible_checked = 0
        recent_in_flight_used = 0
        blue_inside_count = 0
        red_inside_count = 0
        blue_gate_count = 0
        red_gate_count = 0
        blue_inside_active = 0
        blue_inside_inactive = 0
        red_inside_active = 0
        red_inside_inactive = 0
        blue_gate_active = 0
        blue_gate_inactive = 0
        red_gate_active = 0
        red_gate_inactive = 0
        base_radius = max(1.0, self.zones.hub_approach_radius_px / 4.0)
        for detection in detections:
            if detection.state == "in_flight":
                self._last_in_flight_frame[detection.track_id] = frame_index
            recent_in_flight = (
                detection.track_id in self._last_in_flight_frame
                and frame_index - self._last_in_flight_frame[detection.track_id] <= INGRESS_RECENT_IN_FLIGHT_FRAMES
            )
            eligible_for_ingress = detection.state == "in_flight" or recent_in_flight
            if not eligible_for_ingress:
                continue
            eligible_checked += 1
            if detection.state != "in_flight" and recent_in_flight:
                recent_in_flight_used += 1
            previous = self._previous_inside.setdefault(detection.track_id, {"blue": False, "red": False})
            inside_blue = cv2.pointPolygonTest(blue_poly, detection.centroid, False) >= 0
            inside_red = cv2.pointPolygonTest(red_poly, detection.centroid, False) >= 0
            inside_blue_gate = self._inside_scoring_gate(detection.centroid, self.zones.blue_hub_center, base_radius)
            inside_red_gate = self._inside_scoring_gate(detection.centroid, self.zones.red_hub_center, base_radius)
            blue_inside_count += int(inside_blue)
            red_inside_count += int(inside_red)
            blue_gate_count += int(inside_blue_gate)
            red_gate_count += int(inside_red_gate)
            if inside_blue:
                if period_state.blue_active:
                    blue_inside_active += 1
                else:
                    blue_inside_inactive += 1
            if inside_blue_gate:
                if period_state.blue_active:
                    blue_gate_active += 1
                else:
                    blue_gate_inactive += 1
            if inside_red:
                if period_state.red_active:
                    red_inside_active += 1
                else:
                    red_inside_inactive += 1
            if inside_red_gate:
                if period_state.red_active:
                    red_gate_active += 1
                else:
                    red_gate_inactive += 1
            blue_trigger = (inside_blue or inside_blue_gate) and not previous["blue"] and period_state.blue_active and self._can_trigger("blue", frame_index)
            red_trigger = (inside_red or inside_red_gate) and not previous["red"] and period_state.red_active and self._can_trigger("red", frame_index)
            if blue_trigger:
                events.append(IngressEvent(frame_index=frame_index, timestamp=timestamp, alliance="blue", period=period_state.period, ball_track_id=detection.track_id))
                self._hub_state["blue"].last_trigger_frame = frame_index
            if red_trigger:
                events.append(IngressEvent(frame_index=frame_index, timestamp=timestamp, alliance="red", period=period_state.period, ball_track_id=detection.track_id))
                self._hub_state["red"].last_trigger_frame = frame_index
            previous["blue"] = inside_blue or inside_blue_gate
            previous["red"] = inside_red or inside_red_gate
        self.last_stats = {
            "ingress_eligible_checked": eligible_checked,
            "ingress_recent_in_flight_used": recent_in_flight_used,
            "ingress_blue_inside": blue_inside_count,
            "ingress_blue_gate": blue_gate_count,
            "ingress_blue_inside_active": blue_inside_active,
            "ingress_blue_inside_inactive": blue_inside_inactive,
            "ingress_blue_gate_active": blue_gate_active,
            "ingress_blue_gate_inactive": blue_gate_inactive,
            "ingress_red_inside": red_inside_count,
            "ingress_red_gate": red_gate_count,
            "ingress_red_inside_active": red_inside_active,
            "ingress_red_inside_inactive": red_inside_inactive,
            "ingress_red_gate_active": red_gate_active,
            "ingress_red_gate_inactive": red_gate_inactive,
            "ingress_events": len(events),
        }
        return events

    def _can_trigger(self, alliance: str, frame_index: int) -> bool:
        return frame_index - self._hub_state[alliance].last_trigger_frame > INGRESS_DEBOUNCE_FRAMES
