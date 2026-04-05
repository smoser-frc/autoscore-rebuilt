from __future__ import annotations

from typing import Any


def reconcile_robot_periods(robot_totals: dict[int, float], cv_total: float, known_total: int | None) -> tuple[dict[int, float], dict[str, Any]]:
    if known_total is None:
        return robot_totals, {"applied": False, "reason": "no_known_total"}
    if cv_total == known_total:
        return robot_totals, {"applied": False, "reason": "exact_match"}
    if cv_total <= 0 and known_total > 0:
        return robot_totals, {"applied": False, "reason": "detection_failure"}
    if cv_total <= 0:
        return robot_totals, {"applied": False, "reason": "empty_period"}

    scale = known_total / cv_total
    scaled = {team: value * scale for team, value in robot_totals.items()}
    rounded = {team: int(round(value)) for team, value in scaled.items()}
    delta = known_total - sum(rounded.values())
    if delta != 0 and rounded:
        ordered = sorted(scaled.items(), key=lambda item: item[1] - int(item[1]), reverse=(delta > 0))
        for team, _ in ordered[: abs(delta)]:
            rounded[team] += 1 if delta > 0 else -1
    return {team: float(max(0, value)) for team, value in rounded.items()}, {"applied": True, "scale": scale}

