from __future__ import annotations
from pathlib import Path
from typing import List, Optional, Tuple
import numpy as np
import soundfile as sf
from scipy.signal import medfilt2d, stft, istft

from .types import Anchor


def _load_mono(path: Path) -> Tuple[np.ndarray, int]:
    data, sr = sf.read(str(path), always_2d=True)
    mono = np.mean(data, axis=1).astype(np.float64)
    return mono, int(sr)


def _band_envelope(x: np.ndarray, sr: int, lo_hz: float, hi_hz: float) -> np.ndarray:
    n = len(x)
    if n == 0:
        return np.zeros(0, dtype=np.float64)
    X = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    mask = (freqs >= lo_hz) & (freqs <= hi_hz)
    X2 = X * mask
    y = np.fft.irfft(X2, n=n)
    env = np.abs(y)
    win = max(1, int(sr * 0.005))
    kern = np.ones(win) / win
    env_s = np.convolve(env, kern, mode="same")
    p = np.percentile(env_s, 99.5) if env_s.size else 1.0
    if p <= 1e-12:
        return env_s
    return env_s / p


def _percussive_enhance(x: np.ndarray, sr: int) -> np.ndarray:
    if x.size < 2048:
        return x
    nperseg = 2048
    noverlap = 1536
    _, _, Zxx = stft(x, fs=sr, nperseg=nperseg, noverlap=noverlap)
    magnitude = np.abs(Zxx)
    harm = medfilt2d(magnitude, kernel_size=(17, 1))
    perc = medfilt2d(magnitude, kernel_size=(1, 15))
    mask = perc > harm
    Zp = Zxx * mask
    _, x_p = istft(Zp, fs=sr, nperseg=nperseg, noverlap=noverlap)
    if x_p.size == 0:
        return x
    if x_p.size > x.size:
        x_p = x_p[: x.size]
    elif x_p.size < x.size:
        x_p = np.pad(x_p, (0, x.size - x_p.size))
    return x_p.astype(np.float64)


def _peak_pick(env: np.ndarray, sr: int, threshold: float, min_interval_ms: float) -> List[Tuple[int, float]]:
    hits: List[Tuple[int, float]] = []
    min_samp = int(sr * (min_interval_ms / 1000.0))
    last = -10**9
    for i in range(1, len(env)):
        if env[i - 1] < threshold <= env[i] and (i - last) >= min_samp:
            j2 = min(len(env), i + int(sr * 0.01))
            peak = float(np.max(env[i:j2])) if j2 > i else float(env[i])
            hits.append((i, peak))
            last = i
    return hits


def extract_anchors_from_stems(
    kick: Optional[Path],
    snare: Optional[Path],
    hh: Optional[Path],
    drums: Optional[Path],
    use_kick: bool = True,
    use_snare: bool = True,
    use_hh: bool = True,
    sensitivity: str = "balanced",
    tempo_max_bpm: float = 220.0,
) -> Tuple[List[Anchor], int]:
    if sensitivity == "conservative":
        thr_k, thr_s, thr_h = 0.22, 0.20, 0.16
    elif sensitivity == "aggressive":
        thr_k, thr_s, thr_h = 0.12, 0.12, 0.10
    else:
        thr_k, thr_s, thr_h = 0.18, 0.16, 0.12

    anchors: List[Anchor] = []
    ref_sr: Optional[int] = None

    def _append_from_wave(data: np.ndarray, sr: int, src: str, lo: float, hi: float, thr: float, min_ms: float) -> None:
        nonlocal ref_sr
        if ref_sr is None:
            ref_sr = sr
        env = _band_envelope(data, sr, lo, hi)
        for idx, pk in _peak_pick(env, sr, thr, min_ms):
            anchors.append(Anchor(t=idx / sr, strength=float(np.clip(pk, 0.0, 1.0)), source=src))

    def add_from(path: Path, src: str, lo: float, hi: float, thr: float, min_ms: float) -> None:
        data, sr = _load_mono(path)
        _append_from_wave(data, sr, src, lo, hi, thr, min_ms)

    if use_kick and kick and kick.exists():
        add_from(kick, "kick", 30, 140, thr_k, 95.0)
    if use_snare and snare and snare.exists():
        add_from(snare, "snare", 140, 2500, thr_s, 110.0)
    if use_hh and hh and hh.exists():
        add_from(hh, "hh", 4000, 12000, thr_h, 70.0)

    if not anchors and drums and drums.exists():
        fallback_thr = 0.02 if sensitivity == "aggressive" else 0.04
        beat_ms = 60000.0 / max(40.0, float(tempo_max_bpm))
        kick_min = max(140.0, 0.45 * beat_ms)
        snare_min = max(140.0, 0.45 * beat_ms)
        hat_min = max(80.0, 0.25 * beat_ms)
        kick_thr = min(0.35, max(0.08, thr_k + fallback_thr - 0.08))
        snare_thr = min(0.35, max(0.08, thr_s + fallback_thr - 0.05))
        hat_thr = min(0.35, max(0.06, thr_h + fallback_thr - 0.04))
        mix_data, mix_sr = _load_mono(drums)
        perc_data = _percussive_enhance(mix_data, mix_sr)
        if use_kick:
            _append_from_wave(perc_data, mix_sr, "kick", 30, 170, kick_thr, kick_min)
        if use_snare:
            _append_from_wave(perc_data, mix_sr, "snare", 170, 3000, snare_thr, snare_min)
        if use_hh:
            _append_from_wave(perc_data, mix_sr, "hh", 3500, 12000, hat_thr, hat_min)

    if ref_sr is None:
        ref_sr = 48000

    anchors.sort(key=lambda a: a.t)

    dense_gap = 0.0
    if len(anchors) >= 32:
        times = np.array([a.t for a in anchors], dtype=np.float64)
        iois = np.diff(times)
        if iois.size:
            short = np.count_nonzero(iois < 0.20)
            bursts = np.count_nonzero(iois < 0.12)
            ratio_short = short / iois.size
            ratio_bursts = bursts / iois.size
            if ratio_short > 0.85 or ratio_bursts > 0.55:
                dense_gap = 0.28
            elif ratio_short > 0.65 or ratio_bursts > 0.35:
                dense_gap = 0.22

    th = 0.010
    priorities = {"kick": 3, "snare": 2, "hh": 1, "drums": 0}
    thinned: List[Anchor] = []

    def prefer(new: Anchor, old: Anchor) -> bool:
        if priorities.get(new.source, 0) != priorities.get(old.source, 0):
            return priorities.get(new.source, 0) > priorities.get(old.source, 0)
        return new.strength > old.strength

    for anchor in anchors:
        if not thinned:
            thinned.append(anchor)
            continue

        gap = anchor.t - thinned[-1].t
        if gap <= th:
            if anchor.strength > thinned[-1].strength:
                thinned[-1] = anchor
            continue

        if dense_gap and gap <= dense_gap:
            if prefer(anchor, thinned[-1]):
                thinned[-1] = anchor
            continue

        thinned.append(anchor)

    return thinned, ref_sr
