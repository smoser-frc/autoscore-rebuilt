from __future__ import annotations

from frc_scorer.models import CalibrationData, ZoneSet


def _circle_polygon(center: tuple[int, int], radius: int, sides: int = 16) -> list[tuple[int, int]]:
    import math

    cx, cy = center
    return [
        (
            int(round(cx + radius * math.cos((2.0 * math.pi * i) / sides))),
            int(round(cy + radius * math.sin((2.0 * math.pi * i) / sides))),
        )
        for i in range(sides)
    ]


def compute_zones(calibration: CalibrationData) -> ZoneSet:
    return ZoneSet(
        blue_hub_center=calibration.blue_hub_center,
        red_hub_center=calibration.red_hub_center,
        blue_hub_ingress_polygon=_circle_polygon(calibration.blue_hub_center, calibration.hub_ingress_radius_px),
        red_hub_ingress_polygon=_circle_polygon(calibration.red_hub_center, calibration.hub_ingress_radius_px),
        blue_hub_approach_center=calibration.blue_hub_center,
        red_hub_approach_center=calibration.red_hub_center,
        hub_approach_radius_px=calibration.hub_approach_radius_px,
        blue_outpost_center=calibration.blue_outpost,
        red_outpost_center=calibration.red_outpost,
        outpost_radius_px=calibration.outpost_radius_px,
    )

