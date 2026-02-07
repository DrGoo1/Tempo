from __future__ import annotations
from pathlib import Path
from typing import List
import numpy as np
import soundfile as sf

from .events import DrumHit


def simple_onset_hits(
    wav_path: Path,
    kind: str,
    threshold: float = 0.15,
    min_interval_ms: float = 35.0,
    velocity_scale: float = 1.0,
) -> List[DrumHit]:
    """
    Baseline onset detector:
    - envelope on mono mix
    - threshold crossings
    - min interval suppression

    Replace this with DrumTracKAI model inference hooks.
    """
    x, sr = sf.read(str(wav_path), always_2d=True)
    mono = np.mean(x, axis=1).astype(np.float64)
    env = np.abs(mono)
    win = max(1, int(sr * 0.003))
    kern = np.ones(win) / win
    env_s = np.convolve(env, kern, mode="same")

    hits: List[DrumHit] = []
    min_samp = int(sr * (min_interval_ms / 1000.0))
    last = -10**9

    for i in range(1, len(env_s)):
        if env_s[i - 1] < threshold <= env_s[i] and (i - last) >= min_samp:
            j2 = min(len(env_s), i + int(sr * 0.01))
            pk = float(np.max(env_s[i:j2])) if j2 > i else float(env_s[i])
            vel = int(np.clip(pk * 127 * velocity_scale, 1, 127))
            hits.append(DrumHit(time_sec=i / sr, velocity=vel, kind=kind))
            last = i

    return hits
