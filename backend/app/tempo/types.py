from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Literal

TempoMode = Literal["auto", "fast", "best", "uploaded", "hybrid", "manual"]
AutoStrategy = Literal["fast_first", "best_first"]
MeterMode = Literal["auto", "fixed"]
EventDensity = Literal["adaptive", "every_beat", "every_bar", "every_2_bars", "every_4_bars"]
Smoothing = Literal["low", "med", "high"]
Confidence = Literal["high", "med", "low"]


@dataclass
class TempoBuildSettings:
    tempo_mode: TempoMode = "auto"
    auto_strategy: AutoStrategy = "fast_first"
    auto_escalate: bool = True

    meter_mode: MeterMode = "auto"
    meter_num: int = 4
    meter_den: int = 4

    tempo_min_bpm: float = 40.0
    tempo_max_bpm: float = 220.0

    smoothing: Smoothing = "med"
    event_density: EventDensity = "every_4_bars"
    max_bpm_per_sec: float = 8.0
    split_bpm_threshold: float = 4.0
    split_resid_threshold_sec: float = 0.015
    min_event_step_beats: int = 8

    anchor_use_kick: bool = True
    anchor_use_snare: bool = True
    anchor_use_hh: bool = True

    good_median_ms: float = 18.0
    good_p95_ms: float = 45.0
    med_median_ms: float = 35.0
    med_p95_ms: float = 80.0

    dp_sigma_sec: float = 0.020
    dp_k_neighborhood: int = 3
    dp_max_jump_beats: int = 12
    dp_lambda_tempo: float = 2.0
    dp_lambda_dev: float = 6.0
    dp_lambda_jump: float = 0.3
    phase_candidates: int = 6
    phase_grid: int = 240


@dataclass
class Anchor:
    t: float
    strength: float
    source: str


@dataclass
class ConfidenceReport:
    confidence: Confidence
    median_residual_ms: float
    p95_residual_ms: float
    anchor_count: int
    bpm_min: float
    bpm_max: float
    notes: List[str]


@dataclass
class TempoMapJSON:
    ticks_per_beat: int
    meter_num: int
    meter_den: int
    beats_sec: List[float]
    downbeats_sec: List[float]
    tempo_events: List[Dict[str, int]]


@dataclass
class TempoBuildResult:
    engine_used: Literal["fast", "best", "uploaded", "hybrid", "manual"]
    tempo_map: TempoMapJSON
    confidence: ConfidenceReport
