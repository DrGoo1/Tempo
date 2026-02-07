from __future__ import annotations
from dataclasses import dataclass


@dataclass
class DrumHit:
    time_sec: float
    velocity: int
    kind: str  # semantic label e.g. "kick", "snare", "hihat", "ride", "crash"
