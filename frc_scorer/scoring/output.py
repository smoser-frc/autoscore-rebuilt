from __future__ import annotations

import json
from pathlib import Path

from frc_scorer.models import AnalysisResult


def render_human_readable(result: AnalysisResult) -> str:
    lines = [
        "FRC REBUILT 2026 - Match Analysis",
        f"Video: {result.meta['video']}",
        "",
    ]
    for alliance_name in ("blue", "red"):
        alliance = result.alliances[alliance_name]
        official = f" (official: {alliance.total_fuel_official})" if alliance.total_fuel_official is not None else ""
        lines.append(f"{alliance_name.upper()} ALLIANCE - {alliance.total_fuel} fuel scored{official}")
        for robot in alliance.robots:
            reconcile_tag = " [reconciled]" if robot.reconciled else ""
            lines.append(
                f"  Team {robot.team}: {int(round(robot.scored)):>3} balls (raw {int(round(robot.raw_cv))}, +/-{robot.uncertainty}) confidence: {robot.confidence}{reconcile_tag}"
            )
        lines.append(f"  Human player: {alliance.human_player_fuel}")
        lines.append(f"  Unattributed: {alliance.unattributed_fuel}")
        lines.append("")

    lines.append("Per-period breakdown:")
    for period in result.periods:
        lines.append(
            f"  {period.period:10s} blue={period.blue_fuel:>3}"
            f" red={period.red_fuel:>3} active={period.active}"
            f" off_blue={period.blue_fuel_official if period.blue_fuel_official is not None else '-'}"
            f" off_red={period.red_fuel_official if period.red_fuel_official is not None else '-'}"
        )
    diagnostics = result.meta.get("diagnostics")
    if diagnostics:
        lines.append("")
        lines.append("Diagnostics:")
        for key in sorted(diagnostics):
            lines.append(f"  {key}: {diagnostics[key]}")
    return "\n".join(lines)


def write_json_output(result: AnalysisResult, output_path: str | Path) -> None:
    data = {
        "meta": result.meta,
        "alliances": {
            name: {
                "total_fuel": alliance.total_fuel,
                "total_fuel_official": alliance.total_fuel_official,
                "robots": [
                    {
                        "team": robot.team,
                        "fuel_scored": int(round(robot.scored)),
                        "fuel_scored_raw_cv": int(round(robot.raw_cv)),
                        "uncertainty": robot.uncertainty,
                        "confidence": robot.confidence,
                        "reconciled": robot.reconciled,
                        "bumper_ocr_confidence": robot.ocr_confidence,
                    }
                    for robot in alliance.robots
                ],
                "human_player_fuel": alliance.human_player_fuel,
                "unattributed_fuel": alliance.unattributed_fuel,
            }
            for name, alliance in result.alliances.items()
        },
        "periods": [
            {
                "period": period.period,
                "blue_fuel": period.blue_fuel,
                "blue_fuel_official": period.blue_fuel_official,
                "blue_cv_accuracy": period.blue_cv_accuracy,
                "red_fuel": period.red_fuel,
                "red_fuel_official": period.red_fuel_official,
                "red_cv_accuracy": period.red_cv_accuracy,
                "active": period.active,
            }
            for period in result.periods
        ],
        "attribution_stats": result.attribution_stats,
    }
    if result.meta.get("diagnostics") is not None:
        data["diagnostics"] = result.meta["diagnostics"]
    Path(output_path).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
