from __future__ import annotations
from pathlib import Path
from typing import Optional
import soundfile as sf

from .types import TempoBuildSettings, TempoBuildResult
from .anchors import extract_anchors_from_stems
from .auto import build_auto_tempo
from .fast_engine import build_fast_tempo
from .best_engine import build_best_tempo


def _audio_duration_sec(path: Path) -> float:
    info = sf.info(str(path))
    return float(info.frames / info.samplerate) if info.samplerate else 0.0


def build_tempo_from_drums(
    settings: TempoBuildSettings,
    ticks_per_beat: int,
    kick: Optional[Path],
    snare: Optional[Path],
    hh: Optional[Path],
    drums: Optional[Path],
    mix: Optional[Path],
) -> TempoBuildResult:
    anchors, _ = extract_anchors_from_stems(
        kick=kick,
        snare=snare,
        hh=hh,
        drums=drums or mix,
        use_kick=settings.anchor_use_kick,
        use_snare=settings.anchor_use_snare,
        use_hh=settings.anchor_use_hh,
        sensitivity="balanced",
        tempo_max_bpm=settings.tempo_max_bpm,
    )

    t_end = 0.0
    for cand in (drums, mix):
        if cand and cand.exists():
            t_end = _audio_duration_sec(cand)
            break
    if not t_end and anchors:
        t_end = anchors[-1].t

    if settings.tempo_mode == "fast":
        return build_fast_tempo(anchors, ticks_per_beat, settings, t_end)
    if settings.tempo_mode == "best":
        return build_best_tempo(anchors, ticks_per_beat, settings, t_end)
    return build_auto_tempo(anchors, ticks_per_beat, settings, t_end)
