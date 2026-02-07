from __future__ import annotations
from typing import List

from .types import Anchor, TempoBuildResult, TempoBuildSettings
from .fast_engine import build_fast_tempo


def build_best_tempo(
    anchors: List[Anchor],
    ticks_per_beat: int,
    settings: TempoBuildSettings,
    t_end: float,
) -> TempoBuildResult:
    tuned = TempoBuildSettings(**{**settings.__dict__})
    tuned.smoothing = "high"
    tuned.event_density = "adaptive" if settings.event_density == "adaptive" else settings.event_density
    result = build_fast_tempo(anchors, ticks_per_beat, tuned, t_end)
    result.engine_used = "best"
    return result
