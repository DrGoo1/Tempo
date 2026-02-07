from __future__ import annotations
from dataclasses import dataclass
from typing import List
import numpy as np


@dataclass
class HHCCPoint:
    time_sec: float
    value: int  # 0..127


def estimate_hh_cc4_stub(hh_hits_times: List[float]) -> List[HHCCPoint]:
    """
    Stub openness estimator:
    - Produces a simple contour that stays mostly closed and opens slightly on sparse areas.

    Replace with DrumTracKAI hat openness regression + state machine:
    - Use HH stem spectral features and decay envelope
    - Smooth openness over time
    - Anchor on pedal chicks / closes
    """
    if not hh_hits_times:
        return []

    pts: List[HHCCPoint] = []
    for t in hh_hits_times:
        pts.append(HHCCPoint(time_sec=t, value=20))
    return pts


def smooth_cc(points: List[HHCCPoint], max_step: int = 12) -> List[HHCCPoint]:
    if not points:
        return []
    out = [points[0]]
    for p in points[1:]:
        prev = out[-1].value
        v = p.value
        if abs(v - prev) > max_step:
            v = prev + max_step if v > prev else prev - max_step
        out.append(HHCCPoint(time_sec=p.time_sec, value=int(np.clip(v, 0, 127))))
    return out
