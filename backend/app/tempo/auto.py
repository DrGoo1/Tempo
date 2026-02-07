from __future__ import annotations
from typing import List

from .types import Anchor, TempoBuildResult, TempoBuildSettings
from .fast_engine import build_fast_tempo
from .best_engine import build_best_tempo
from .models import best_pack_installed


def _pick_better(a: TempoBuildResult, b: TempoBuildResult) -> TempoBuildResult:
    if a.confidence.confidence == "high" and b.confidence.confidence != "high":
        return a
    if b.confidence.confidence == "high" and a.confidence.confidence != "high":
        return b
    return a if a.confidence.median_residual_ms <= b.confidence.median_residual_ms else b


def build_auto_tempo(
    anchors: List[Anchor],
    ticks_per_beat: int,
    settings: TempoBuildSettings,
    t_end: float,
) -> TempoBuildResult:
    has_best = best_pack_installed()

    if settings.auto_strategy == "best_first" and has_best:
        best = build_best_tempo(anchors, ticks_per_beat, settings, t_end)
        if settings.auto_escalate and best.confidence.confidence == "low":
            fast = build_fast_tempo(anchors, ticks_per_beat, settings, t_end)
            return _pick_better(best, fast)
        return best

    fast = build_fast_tempo(anchors, ticks_per_beat, settings, t_end)
    if settings.auto_escalate and fast.confidence.confidence == "low" and has_best:
        best = build_best_tempo(anchors, ticks_per_beat, settings, t_end)
        return _pick_better(fast, best)
    return fast
