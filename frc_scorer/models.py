from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal


@dataclass
class CalibrationData:
    video: str
    crop_rect: tuple[int, int, int, int] | None
    blue_hub_center: tuple[int, int]
    red_hub_center: tuple[int, int]
    blue_outpost: tuple[int, int]
    red_outpost: tuple[int, int]
    hub_ingress_radius_px: int
    hub_approach_radius_px: int
    outpost_radius_px: int
    frame_width: int
    frame_height: int
    created_at: str

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ZoneSet:
    blue_hub_center: tuple[int, int]
    red_hub_center: tuple[int, int]
    blue_hub_ingress_polygon: list[tuple[int, int]]
    red_hub_ingress_polygon: list[tuple[int, int]]
    blue_hub_approach_center: tuple[int, int]
    red_hub_approach_center: tuple[int, int]
    hub_approach_radius_px: int
    blue_outpost_center: tuple[int, int]
    red_outpost_center: tuple[int, int]
    outpost_radius_px: int


@dataclass
class FuelBallDetection:
    centroid: tuple[int, int]
    radius_px: int
    state: Literal["free", "in_flight", "unknown"]
    velocity: tuple[float, float]
    track_id: int


@dataclass
class IngressEvent:
    frame_index: int
    timestamp: float
    alliance: Literal["blue", "red"]
    period: str
    ball_track_id: int


@dataclass
class RobotDetection:
    bbox: tuple[int, int, int, int]
    centroid: tuple[int, int]
    alliance: Literal["blue", "red"]
    ocr_text: str | None = None
    ocr_confidence: float = 0.0


@dataclass
class RobotTrack:
    track_id: int
    centroid: tuple[int, int]
    bbox: tuple[int, int, int, int]
    alliance: Literal["blue", "red"]
    team_number: int | None
    ocr_confidence: float


@dataclass
class BallTrajectory:
    track_id: int
    ingress_event: IngressEvent
    positions: list[tuple[int, int]]
    launch_point: tuple[int, int] | None
    fit_quality: Literal["high", "medium", "low", "failed"]


@dataclass
class AttributedScore:
    ingress_event: IngressEvent
    team_number: int | None
    source: Literal["robot", "human_player", "unattributed"]
    confidence: Literal["high", "medium", "low"]
    uncertainty_balls: int


@dataclass
class PeriodState:
    period: str
    blue_active: bool
    red_active: bool
    match_seconds: float


@dataclass
class RobotPeriodStat:
    team: int
    raw_cv: float = 0.0
    scored: float = 0.0
    uncertainty: int = 0
    confidence: str = "low"
    ocr_confidence: float = 0.0
    reconciled: bool = False


@dataclass
class AllianceSummary:
    alliance: Literal["blue", "red"]
    total_fuel: int
    total_fuel_official: int | None
    robots: list[RobotPeriodStat]
    human_player_fuel: int
    unattributed_fuel: int


@dataclass
class PeriodSummary:
    period: str
    active: str
    blue_fuel: int
    blue_fuel_official: int | None
    blue_cv_accuracy: float | None
    red_fuel: int
    red_fuel_official: int | None
    red_cv_accuracy: float | None


@dataclass
class AnalysisResult:
    meta: dict[str, Any]
    alliances: dict[str, AllianceSummary]
    periods: list[PeriodSummary]
    attribution_stats: dict[str, Any]
    events: list[AttributedScore] = field(default_factory=list)


@dataclass(frozen=True)
class CropRect:
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class FieldPolygon:
    points: tuple[tuple[int, int], tuple[int, int], tuple[int, int], tuple[int, int]]


@dataclass
class FieldPolygonData:
    video: str
    crop_rect: tuple[int, int, int, int] | None
    points: tuple[tuple[int, int], tuple[int, int], tuple[int, int], tuple[int, int]]
    frame_width: int
    frame_height: int
    calibration_frame_seconds: float
    created_at: str

    def to_json(self) -> dict[str, Any]:
        return asdict(self)
