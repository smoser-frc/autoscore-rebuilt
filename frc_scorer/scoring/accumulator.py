from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from frc_scorer.config import PERIOD_SEQUENCE
from frc_scorer.models import (
    AllianceSummary,
    AnalysisResult,
    AttributedScore,
    PeriodSummary,
    RobotPeriodStat,
)
from frc_scorer.scoring.period import get_period_state
from frc_scorer.scoring.reconciler import reconcile_robot_periods


class ScoreAccumulator:
    def __init__(self, blue_teams: list[int], red_teams: list[int], match_start: float, auto_winner: str, shift_totals: dict[str, Any] | None = None) -> None:
        self.blue_teams = blue_teams
        self.red_teams = red_teams
        self.match_start = match_start
        self.auto_winner = auto_winner
        self.shift_totals = shift_totals or {}
        self.events: list[AttributedScore] = []

    def add(self, attributed_score: AttributedScore) -> None:
        self.events.append(attributed_score)

    def build_result(self, meta: dict[str, Any]) -> AnalysisResult:
        robot_period_counts: dict[str, dict[str, Counter[int]]] = {
            "blue": defaultdict(Counter),
            "red": defaultdict(Counter),
        }
        human_counts: dict[str, Counter[str]] = {"blue": Counter(), "red": Counter()}
        unattributed_counts: dict[str, Counter[str]] = {"blue": Counter(), "red": Counter()}
        fit_quality = Counter()

        for event in self.events:
            alliance = event.ingress_event.alliance
            period = event.ingress_event.period
            fit_quality[event.confidence] += 1
            if event.source == "robot" and event.team_number is not None:
                robot_period_counts[alliance][period][event.team_number] += 1
            elif event.source == "human_player":
                human_counts[alliance][period] += 1
            else:
                unattributed_counts[alliance][period] += 1

        alliances = {
            "blue": self._build_alliance_summary("blue", robot_period_counts["blue"], human_counts["blue"], unattributed_counts["blue"]),
            "red": self._build_alliance_summary("red", robot_period_counts["red"], human_counts["red"], unattributed_counts["red"]),
        }
        periods = self._build_period_summaries(robot_period_counts, human_counts, unattributed_counts)
        return AnalysisResult(
            meta=meta,
            alliances=alliances,
            periods=periods,
            attribution_stats={
                "method": "parabolic_arc_traceback_with_reconciliation",
                "total_scoring_events": len(self.events),
                "fit_quality": dict(fit_quality),
                "unattributed": sum(summary.unattributed_fuel for summary in alliances.values()),
                "periods_with_detection_failure": self._periods_with_detection_failure(robot_period_counts, human_counts, unattributed_counts),
            },
            events=list(self.events),
        )

    def _build_alliance_summary(self, alliance: str, robot_period_counts: dict[str, Counter[int]], human_counts: Counter[str], unattributed_counts: Counter[str]) -> AllianceSummary:
        teams = self.blue_teams if alliance == "blue" else self.red_teams
        team_totals = {team: 0.0 for team in teams}
        team_raw = {team: 0.0 for team in teams}
        reconciled_flag = {team: False for team in teams}

        for period in PERIOD_SEQUENCE:
            period_counts = robot_period_counts.get(period, Counter())
            cv_total = float(sum(period_counts.values()) + human_counts.get(period, 0) + unattributed_counts.get(period, 0))
            official = self._known_total(alliance, period)
            reconciled, meta = reconcile_robot_periods(dict(period_counts), cv_total, official)
            for team in teams:
                team_raw[team] += float(period_counts.get(team, 0))
                team_totals[team] += float(reconciled.get(team, 0))
                reconciled_flag[team] = reconciled_flag[team] or meta.get("applied", False)

        robot_stats = []
        for team in teams:
            confidence = "high" if team_raw[team] >= 5 else "medium" if team_raw[team] >= 1 else "low"
            robot_stats.append(
                RobotPeriodStat(
                    team=team,
                    raw_cv=team_raw[team],
                    scored=team_totals[team],
                    uncertainty=max(0, int(round(abs(team_totals[team] - team_raw[team])))),
                    confidence=confidence,
                    reconciled=reconciled_flag[team],
                )
            )

        total_fuel = int(round(sum(stat.scored for stat in robot_stats) + sum(human_counts.values()) + sum(unattributed_counts.values())))
        official_total = self._known_total(alliance, "auto")
        teleop_total = self._known_total(alliance, "teleop")
        if official_total is not None or teleop_total is not None:
            known_overall = (official_total or 0) + (teleop_total or 0)
        else:
            known_overall = None

        return AllianceSummary(
            alliance=alliance,
            total_fuel=total_fuel,
            total_fuel_official=known_overall,
            robots=robot_stats,
            human_player_fuel=int(sum(human_counts.values())),
            unattributed_fuel=int(sum(unattributed_counts.values())),
        )

    def _build_period_summaries(self, robot_period_counts: dict[str, dict[str, Counter[int]]], human_counts: dict[str, Counter[str]], unattributed_counts: dict[str, Counter[str]]) -> list[PeriodSummary]:
        summaries: list[PeriodSummary] = []
        for period in PERIOD_SEQUENCE:
            state = get_period_state(self.match_start + self._period_midpoint(period), self.match_start, self.auto_winner)
            blue_cv = int(sum(robot_period_counts["blue"].get(period, Counter()).values()) + human_counts["blue"].get(period, 0) + unattributed_counts["blue"].get(period, 0))
            red_cv = int(sum(robot_period_counts["red"].get(period, Counter()).values()) + human_counts["red"].get(period, 0) + unattributed_counts["red"].get(period, 0))
            blue_official = self._known_total("blue", period)
            red_official = self._known_total("red", period)
            blue_accuracy = (blue_cv / blue_official) if blue_official else (None if blue_official is None else 1.0)
            red_accuracy = (red_cv / red_official) if red_official else (None if red_official is None else 1.0)
            active = "both" if state.blue_active and state.red_active else "blue" if state.blue_active else "red" if state.red_active else "none"
            summaries.append(
                PeriodSummary(
                    period=period,
                    active=active,
                    blue_fuel=blue_cv,
                    blue_fuel_official=blue_official,
                    blue_cv_accuracy=blue_accuracy,
                    red_fuel=red_cv,
                    red_fuel_official=red_official,
                    red_cv_accuracy=red_accuracy,
                )
            )
        return summaries

    def _known_total(self, alliance: str, period: str) -> int | None:
        data = self.shift_totals.get(alliance, {})
        if period == "teleop":
            return data.get("teleop")
        if period != "auto" and data.get("teleop") is not None and period in {"transition", "shift_1", "shift_2", "shift_3", "shift_4", "endgame"}:
            return None
        return data.get(period)

    def _period_midpoint(self, period: str) -> float:
        mapping = {
            "auto": 10.0,
            "transition": 30.0,
            "shift_1": 47.5,
            "shift_2": 72.5,
            "shift_3": 97.5,
            "shift_4": 122.5,
            "endgame": 150.0,
        }
        return mapping[period]

    def _periods_with_detection_failure(self, robot_period_counts: dict[str, dict[str, Counter[int]]], human_counts: dict[str, Counter[str]], unattributed_counts: dict[str, Counter[str]]) -> list[str]:
        failures: list[str] = []
        for alliance in ("blue", "red"):
            for period in PERIOD_SEQUENCE:
                official = self._known_total(alliance, period)
                cv_total = int(sum(robot_period_counts[alliance].get(period, Counter()).values()) + human_counts[alliance].get(period, 0) + unattributed_counts[alliance].get(period, 0))
                if official and cv_total == 0:
                    failures.append(f"{alliance}:{period}")
        return failures
