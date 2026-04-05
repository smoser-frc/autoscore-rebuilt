from __future__ import annotations

from frc_scorer.config import SHIFT_GRACE_SECONDS
from frc_scorer.models import PeriodState

_TIMELINE_PERIODS: list[tuple[str, float, float]] = [
    ("auto", 0.0, 20.0),
    ("freeze", 20.0, 25.0),
    ("transition", 25.0, 35.0),
    ("shift_1", 35.0, 60.0),
    ("shift_2", 60.0, 85.0),
    ("shift_3", 85.0, 110.0),
    ("shift_4", 110.0, 135.0),
    ("endgame", 135.0, 165.0),
]

_SCORING_PERIODS: list[tuple[str, float, float]] = [
    ("auto", 0.0, 20.0),
    ("transition", 25.0, 35.0),
    ("shift_1", 35.0, 60.0),
    ("shift_2", 60.0, 85.0),
    ("shift_3", 85.0, 110.0),
    ("shift_4", 110.0, 135.0),
    ("endgame", 135.0, 165.0),
]

_GRACE_ELIGIBLE_PERIODS = {"auto", "transition", "shift_1", "shift_2", "shift_3", "shift_4"}


def _active_for_period(period: str, auto_winner: str) -> tuple[bool, bool]:
    if period in {"auto", "transition", "endgame"}:
        return True, True
    if period == "freeze":
        return False, False
    winner = auto_winner.lower()
    winner_inactive = period in {"shift_1", "shift_3"}
    if winner == "blue":
        return (not winner_inactive), winner_inactive
    return winner_inactive, (not winner_inactive)


def get_hub_state(video_ts: float, match_start: float, auto_winner: str) -> dict[str, bool | str | float]:
    state = get_period_state(video_ts, match_start, auto_winner)
    return {
        "period": state.period,
        "blue_active": state.blue_active,
        "red_active": state.red_active,
        "match_seconds": state.match_seconds,
    }


def get_period_state(video_ts: float, match_start: float, auto_winner: str) -> PeriodState:
    match_seconds = video_ts - match_start
    if match_seconds < 0:
        return PeriodState(period="pre_match", blue_active=False, red_active=False, match_seconds=match_seconds)

    for index, (period, start, end) in enumerate(_TIMELINE_PERIODS):
        extended_end = end
        if period in _GRACE_ELIGIBLE_PERIODS and index < len(_TIMELINE_PERIODS) - 1:
            extended_end += SHIFT_GRACE_SECONDS
        if start <= match_seconds < extended_end:
            blue_active, red_active = _active_for_period(period, auto_winner)
            return PeriodState(period=period, blue_active=blue_active, red_active=red_active, match_seconds=match_seconds)

    return PeriodState(period="post_match", blue_active=False, red_active=False, match_seconds=match_seconds)


def analysis_window_for_period(match_start: float, period_number: int) -> tuple[float, float]:
    if period_number < 1 or period_number > len(_SCORING_PERIODS):
        raise ValueError(f"Period must be between 1 and {len(_SCORING_PERIODS)}")
    _, start, end = _SCORING_PERIODS[period_number - 1]
    grace = SHIFT_GRACE_SECONDS if period_number <= len(_SCORING_PERIODS) else 0.0
    return match_start + start, match_start + end + grace


_PERIOD_ALIASES = {
    "1": 1,
    "auto": 1,
    "2": 2,
    "transition": 2,
    "3": 3,
    "shift1": 3,
    "4": 4,
    "shift2": 4,
    "5": 5,
    "shift3": 5,
    "6": 6,
    "shift4": 6,
    "7": 7,
    "endgame": 7,
}


def parse_period_selector(value: str) -> int:
    normalized = value.strip().lower()
    if normalized not in _PERIOD_ALIASES:
        raise ValueError(
            "Period must be one of 1-7, auto, transition, shift1, shift2, shift3, shift4, endgame"
        )
    return _PERIOD_ALIASES[normalized]
