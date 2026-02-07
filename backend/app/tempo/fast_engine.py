from __future__ import annotations
from dataclasses import dataclass, replace
from typing import List, Optional, Tuple
import math
import numpy as np
from scipy.signal import find_peaks

from .types import Anchor, TempoBuildResult, TempoBuildSettings, TempoMapJSON, ConfidenceReport
from .tempo_mapper_best import TempoMapperBestSettings, build_tempo_map_best


CUE_WEIGHT = {
    "kick": 1.00,
    "snare": 0.85,
    "drums": 0.50,
    "hh": 0.18,
}


@dataclass
class BeatSolveResult:
    beats: List[float]
    bar_phase: int
    bar0_index: int
    bpm: float


def _cue_weight(anchor: Anchor) -> float:
    base = 0.25 + 0.75 * float(np.clip(anchor.strength, 0.0, 1.0))
    return base * CUE_WEIGHT.get(anchor.source, 0.40)


def _robust_dt_from_window(window: List[float]) -> float:
    """Estimate seconds-per-beat via two-pass robust regression."""
    if len(window) < 2:
        return 0.5
    y = np.array(window, dtype=np.float64)
    x = np.arange(len(window), dtype=np.float64)
    x0 = x - np.mean(x)
    y0 = y - np.mean(y)
    denom = np.dot(x0, x0) + 1e-12
    slope = float(np.dot(x0, y0) / denom)

    fit = y[0] + slope * x
    resid = y - fit
    med = np.median(resid)
    mad = np.median(np.abs(resid - med)) + 1e-9
    weights = 1.0 / (1.0 + (resid / (3.0 * mad)) ** 2)

    wx0 = weights * x0
    wy0 = weights * y0
    denom2 = np.dot(wx0, wx0) + 1e-12
    slope2 = float(np.dot(wx0, wy0) / denom2)
    return max(1e-6, slope2)


def _fast_candidate_from_core(iois: np.ndarray, settings: TempoBuildSettings) -> Optional[float]:
    """Derive an upward-biased tempo candidate from mid-length IOIs."""
    core = iois[(iois > 0.28) & (iois < 0.75)]
    if core.size < 6:
        return None
    bpm = float(np.median(60.0 / core))
    return float(np.clip(bpm, settings.tempo_min_bpm, settings.tempo_max_bpm))


def _choose_tempo_octave(base_bpm: float, iois: np.ndarray, times: np.ndarray, settings: TempoBuildSettings) -> float:
    """Pick among tempo octaves using IOI multiples and phase fit."""
    candidates = [base_bpm / 2.0, base_bpm, base_bpm * 2.0, base_bpm * 4.0]
    candidates = [c for c in candidates if settings.tempo_min_bpm <= c <= settings.tempo_max_bpm]
    if not candidates:
        return float(np.clip(base_bpm, settings.tempo_min_bpm, settings.tempo_max_bpm))

    filtered_iois = iois[(iois > 0.25) & (iois < 2.0)]
    if filtered_iois.size < 6:
        return float(np.clip(base_bpm, settings.tempo_min_bpm, settings.tempo_max_bpm))

    def ioi_score(bpm: float) -> float:
        beat_sec = 60.0 / max(1e-9, bpm)
        counts = filtered_iois / beat_sec
        frac = np.abs(counts - np.round(counts))
        good = np.exp(-(frac / 0.08) ** 2)
        weights = np.clip(filtered_iois, 0.25, 1.2)
        return float(np.sum(good * weights) / (np.sum(weights) + 1e-9))

    def phase_score(bpm: float) -> float:
        beat_sec = 60.0 / max(1e-9, bpm)
        phase = (times / beat_sec) % 1.0
        ang = 2.0 * np.pi * phase
        r = np.sqrt(np.mean(np.cos(ang)) ** 2 + np.mean(np.sin(ang)) ** 2)
        return float(r)

    best = candidates[0]
    best_score = -1e9
    for cand in candidates:
        score = 0.65 * ioi_score(cand) + 0.35 * phase_score(cand)
        if cand < 70:
            score -= 0.05
        if 105 <= cand <= 155:
            score += 0.02
        if score > best_score:
            best_score = score
            best = cand

    return best


def _metrical_bpm_candidates(bpm: float, settings: TempoBuildSettings) -> List[float]:
    base = float(np.clip(bpm, settings.tempo_min_bpm, settings.tempo_max_bpm))
    multipliers = [0.5, 2.0 / 3.0, 1.0, 1.5, 2.0]
    if base * 4.0 <= settings.tempo_max_bpm:
        multipliers.append(4.0)
    candidates: List[float] = []
    for mul in multipliers:
        cand = base * mul
        if settings.tempo_min_bpm <= cand <= settings.tempo_max_bpm:
            if all(abs(cand - existing) > 0.5 for existing in candidates):
                candidates.append(float(cand))
    if not candidates:
        candidates.append(base)
    return candidates


def _guided_metrical_candidates(hint_source: str, hint_support: int, kicks_thinned: bool) -> List[float]:
    base = [0.5, 2.0 / 3.0, 1.0, 1.5, 2.0]
    return base


def _hint_weight_from_support(hint_source: str, hint_support: int, kicks_thinned: bool) -> float:
    if not hint_source:
        return 0.0
    clamped = float(max(0, min(80, hint_support)))
    if hint_source == "kick":
        weight = 12.0 + 0.85 * clamped
        if kicks_thinned:
            weight *= 1.25
        return weight
    return 4.0 + 0.35 * clamped


def _fold_within_bounds(bpm: float, settings: TempoBuildSettings) -> float:
    min_bpm = max(1.0, float(settings.tempo_min_bpm))
    max_bpm = max(min_bpm, float(settings.tempo_max_bpm))
    value = float(bpm)
    if value <= 0:
        value = min_bpm
    while value < min_bpm:
        value *= 2.0
    while value > max_bpm:
        value *= 0.5
    return float(np.clip(value, min_bpm, max_bpm))


def _slow_candidate_from_core(anchors: List[Anchor], settings: TempoBuildSettings) -> float:
    if len(anchors) < 8:
        return 0.0
    ordered = sorted(anchors, key=lambda a: a.t)
    times = np.array([a.t for a in ordered], dtype=np.float64)
    iois = np.diff(times)
    iois = iois[iois > 0.40]
    if iois.size < 4:
        return 0.0
    iois_long = iois[iois > 0.55]
    if iois_long.size >= max(4, int(iois.size * 0.3)):
        target = float(np.median(iois_long))
    else:
        target = float(np.median(iois))
    if target <= 1e-6:
        return 0.0
    bpm = float(60.0 / target)
    return _fold_within_bounds(bpm, settings)


def _pick_anchor_set(anchors: List[Anchor]) -> List[Anchor]:
    if not anchors:
        return []
    ordered = sorted(anchors, key=lambda a: a.t)
    selected: List[Anchor] = []
    min_gap = 0.010
    for anchor in ordered:
        if not selected:
            selected.append(anchor)
            continue
        prev = selected[-1]
        if abs(anchor.t - prev.t) < min_gap:
            if anchor.strength > prev.strength:
                selected[-1] = anchor
            continue
        selected.append(anchor)
    return selected


def _filter_anchors_for_tempo(anchors: List[Anchor]) -> List[Anchor]:
    if len(anchors) <= 256:
        return anchors
    bucket = 0.050
    buckets: dict[int, Anchor] = {}
    for anchor in anchors:
        key = int(anchor.t / bucket)
        existing = buckets.get(key)
        if existing is None or anchor.strength > existing.strength:
            buckets[key] = anchor
    result = sorted(buckets.values(), key=lambda a: a.t)
    return result


def _dominant_bpm_from_iois(iois: np.ndarray, settings: TempoBuildSettings) -> float:
    if iois.size < 6:
        return 0.0
    valid = iois[(iois > 0.32) & (iois < 1.80)]
    if valid.size < 6:
        return 0.0
    fold = valid.copy()
    short = fold[fold < 0.95]
    if short.size >= 6:
        ref = float(np.median(short))
        threshold = max(0.95, ref * 1.45)
        updated = True
        while updated:
            updated = False
            mask = fold > threshold
            if np.any(mask):
                fold[mask] *= 0.5
                updated = True
    bpms = 60.0 / np.maximum(fold, 1e-6)
    in_range = bpms[(bpms >= settings.tempo_min_bpm) & (bpms <= settings.tempo_max_bpm)]
    if in_range.size < 4:
        return float(np.median(bpms)) if bpms.size else 0.0
    bins = np.linspace(settings.tempo_min_bpm, settings.tempo_max_bpm, 240)
    hist, edges = np.histogram(in_range, bins=bins)
    if not np.any(hist):
        return float(np.median(in_range))
    idx = int(np.argmax(hist))
    center = 0.5 * (edges[idx] + edges[idx + 1])
    bandwidth = max(0.5, 0.02 * center)
    close = in_range[np.abs(in_range - center) <= bandwidth]
    if close.size:
        return float(np.median(close))
    return float(center)


def _strong_tempo_hint(anchors: List[Anchor], settings: TempoBuildSettings) -> Tuple[float, int, str]:
    def _hint_for_source(source: str, strengths: Tuple[float, ...]) -> Tuple[float, int]:
        times_full = [a.t for a in anchors if a.source == source]
        if len(times_full) < 12:
            return 0.0, 0
        for min_strength in strengths:
            times = sorted(a.t for a in anchors if a.source == source and a.strength >= min_strength)
            if len(times) < 12:
                continue
            iois = np.diff(times)
            bpm = _dominant_bpm_from_iois(iois, settings)
            if bpm:
                return _fold_within_bounds(bpm, settings), int(iois.size)
        return 0.0, 0

    kick_hint, kick_support = _hint_for_source("kick", (0.75, 0.65, 0.55))
    snare_hint, snare_support = _hint_for_source("snare", (0.70, 0.60))

    def _maybe_double_snare(bpm: float) -> float:
        if not bpm:
            return 0.0
        if not kick_hint or not snare_support:
            return bpm
        if not (60.0 <= bpm <= 110.0):
            return bpm
        ratio = bpm / max(1e-6, kick_hint)
        if 1.65 <= ratio <= 2.35 and snare_support >= max(20, int(1.2 * max(1, kick_support))):
            doubled = bpm * 2.0
            if doubled <= settings.tempo_max_bpm:
                return doubled
        return bpm

    snare_hint = _maybe_double_snare(snare_hint)

    if kick_hint and snare_hint:
        ratio = max(snare_hint, kick_hint) / max(1e-6, min(snare_hint, kick_hint))
        if snare_hint > kick_hint and ratio >= 1.6 and snare_support >= max(16, int(1.15 * max(1, kick_support))):
            return snare_hint, snare_support, "snare"
        return kick_hint, kick_support, "kick"
    if kick_hint:
        return kick_hint, kick_support, "kick"
    if snare_hint:
        return snare_hint, snare_support, "snare"
    return 0.0, 0, ""


def _refine_anchors_for_hint(
    anchors: List[Anchor], bpm_hint: float, hint_source: str
) -> Tuple[List[Anchor], bool]:
    if bpm_hint <= 0.0 or hint_source != "kick":
        return anchors, False
    beat_sec = 60.0 / max(1e-9, bpm_hint)
    kick_times = sorted(a.t for a in anchors if a.source == "kick")
    if len(kick_times) < 12:
        return anchors, False
    iois = np.diff(kick_times)
    dense = iois[iois < 0.80 * beat_sec]
    if dense.size < 6 or (dense.size / max(1, iois.size)) < 0.35:
        return anchors, False
    min_gap = 0.55 * beat_sec
    refined: List[Anchor] = []
    last_kick_time = -1e9
    for anchor in sorted(anchors, key=lambda a: a.t):
        if anchor.source == "kick":
            if anchor.t - last_kick_time < min_gap:
                continue
            last_kick_time = anchor.t
        refined.append(anchor)
    return refined, True


def _rebalance_anchors_for_hint(
    anchors: List[Anchor], hint_source: str, kicks_thinned: bool
) -> List[Anchor]:
    if hint_source != "kick" or not kicks_thinned or not anchors:
        return anchors
    adjusted: List[Anchor] = []
    for anchor in anchors:
        if anchor.source == "hh":
            factor = 0.35
        elif anchor.source == "drums":
            factor = 0.65
        else:
            factor = 1.0
        if abs(factor - 1.0) < 1e-6:
            adjusted.append(anchor)
            continue
        strength = float(np.clip(anchor.strength * factor, 0.0, 1.0))
        adjusted.append(Anchor(t=anchor.t, strength=strength, source=anchor.source))
    return adjusted


def _sparsify_anchors_for_hint(
    anchors: List[Anchor], bpm_hint: float, hint_source: str, kicks_thinned: bool
) -> List[Anchor]:
    if hint_source != "kick" or not kicks_thinned or bpm_hint <= 0.0:
        return anchors
    beat_sec = 60.0 / max(1e-9, bpm_hint)
    min_gap = 0.40 * beat_sec
    ordered = sorted(anchors, key=lambda a: a.t)
    selected: List[Anchor] = []
    for anchor in ordered:
        if not selected:
            selected.append(anchor)
            continue
        gap = anchor.t - selected[-1].t
        if gap < min_gap:
            prev = selected[-1]
            if _cue_weight(anchor) > _cue_weight(prev):
                selected[-1] = anchor
            continue
        selected.append(anchor)
    return selected


def _accept_locked_solution(
    base_conf: ConfidenceReport, locked_conf: ConfidenceReport, settings: TempoBuildSettings
) -> bool:
    if locked_conf.confidence == "low":
        return False
    med_cap = max(settings.med_median_ms * 1.15, 30.0)
    p95_cap = max(settings.med_p95_ms * 1.2, 110.0)
    if locked_conf.median_residual_ms <= med_cap and locked_conf.p95_residual_ms <= p95_cap:
        return True
    if locked_conf.median_residual_ms <= base_conf.median_residual_ms * 1.8 and locked_conf.p95_residual_ms <= max(base_conf.p95_residual_ms * 1.4, 140.0):
        return True
    return False


def _locked_solver_anchors(anchors: List[Anchor]) -> List[Anchor]:
    primary = [a for a in anchors if a.source in {"kick", "snare"}]
    if len(primary) >= 12:
        return sorted(primary, key=lambda a: a.t)
    return anchors


def _anchor_weight(anchor: Anchor) -> float:
    return max(0.05, 1.25 * _cue_weight(anchor))


def _weighted_iois(times: np.ndarray, weights: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    if times.size < 2:
        return np.array([], dtype=np.float64), np.array([], dtype=np.float64)
    iois = np.diff(times)
    if weights.size == times.size:
        pair_weights = 0.5 * (weights[1:] + weights[:-1])
    elif weights.size:
        pair_weights = np.interp(
            np.arange(len(iois), dtype=np.float64),
            np.linspace(0.0, len(iois) - 1.0, num=weights.size),
            weights,
        )
    else:
        pair_weights = np.ones_like(iois)
    return iois, pair_weights


def _project_anchors_to_beats(beats: List[float], anchors: List[Anchor]) -> Optional[Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]]:
    if not beats or not anchors:
        return None
    b = np.array(beats, dtype=np.float64)
    times = np.array([a.t for a in anchors], dtype=np.float64)
    idx = np.searchsorted(b, times)
    idx0 = np.clip(idx - 1, 0, len(b) - 1)
    idx1 = np.clip(idx, 0, len(b) - 1)
    d0 = np.abs(times - b[idx0])
    d1 = np.abs(times - b[idx1])
    mask = d0 <= d1
    best_idx = np.where(mask, idx0, idx1)
    best_dist = np.where(mask, d0, d1)
    weights = np.array([_cue_weight(a) for a in anchors], dtype=np.float64)
    sources = np.array([a.source for a in anchors], dtype=object)
    return best_idx, best_dist, weights, sources


def _huber_loss(x: np.ndarray) -> np.ndarray:
    abs_x = np.abs(x)
    quad = 0.5 * np.square(x)
    lin = abs_x - 0.5
    return np.where(abs_x <= 1.0, quad, lin)


def _musical_score(
    beats: List[float],
    bpm: float,
    anchors: List[Anchor],
    meter_num: int,
) -> float:
    if not beats or not anchors:
        return float("inf")
    projection = _project_anchors_to_beats(beats, anchors)
    if projection is None:
        return float("inf")
    idx, dist, weights, sources = projection
    meter = max(1, meter_num)

    sigma = 0.020
    huber = _huber_loss(dist / max(1e-9, sigma))
    primary_mask = np.isin(sources, np.array(["kick", "snare", "drums"]))
    e_align = float(np.sum(weights[primary_mask] * huber[primary_mask]))

    pos = idx % meter
    snare_mask = sources == "snare"
    snare_pen = np.where(np.isin(pos, [1 % meter, 3 % meter]), 0.0, 1.0)
    e_snare = float(np.sum(weights[snare_mask] * snare_pen[snare_mask]))

    kick_mask = sources == "kick"
    kick_pen = np.where(
        pos == 0,
        0.0,
        np.where(pos == (2 % meter), 0.4, 1.0),
    )
    e_kick = float(np.sum(weights[kick_mask] * kick_pen[kick_mask]))

    if len(beats) < 3:
        e_smooth = 0.0
    else:
        dt = np.diff(np.array(beats, dtype=np.float64))
        if dt.size < 2:
            e_smooth = 0.0
        else:
            bpm_series = 60.0 / np.maximum(dt, 1e-6)
            diffs = np.diff(bpm_series)
            denom = max(1e-6, bpm)
            e_smooth = float(np.sum((diffs / denom) ** 2))

    total = (
        1.00 * e_align
        + 0.80 * e_snare
        + 0.55 * e_kick
        + 0.35 * e_smooth
    )
    return total


def _choose_bar_phase(beats: List[float], anchors: List[Anchor], meter_num: int) -> int:
    meter = max(1, meter_num)
    if not beats or not anchors:
        return 0
    beat_arr = np.array(beats, dtype=np.float64)

    def _nearest_idx(t: float) -> int:
        j = int(np.searchsorted(beat_arr, t))
        j = max(0, min(len(beat_arr) - 1, j))
        j0 = max(0, j - 1)
        if abs(t - beat_arr[j0]) <= abs(t - beat_arr[j]):
            return j0
        return j

    pairs = [(a, _nearest_idx(a.t)) for a in anchors if a.source in ("kick", "snare")]
    if not pairs:
        return 0

    def _weight(anchor: Anchor) -> float:
        return _cue_weight(anchor)

    best_phase = 0
    best_cost = float("inf")
    for phase in range(meter):
        cost = 0.0
        for anchor, idx in pairs:
            pos_rel = (idx - phase) % meter
            w = _weight(anchor)
            if anchor.source == "kick":
                if pos_rel == 0:
                    pen = 0.0
                elif pos_rel == (2 % meter):
                    pen = 0.4
                else:
                    pen = 1.0
            else:
                pen = 0.0 if pos_rel in ((1 % meter), (3 % meter)) else 1.0
            cost += w * pen
        if cost < best_cost:
            best_cost = cost
            best_phase = phase
    return best_phase


def _choose_bar0_index(beats: List[float], anchors: List[Anchor], bar_phase: int, meter_num: int) -> int:
    if not beats:
        return 0
    meter = max(1, meter_num)
    beat_arr = np.array(beats, dtype=np.float64)
    ks = [a.t for a in anchors if a.source in ("kick", "snare")]
    t_ref = float(min(ks)) if ks else float(beat_arr[0])
    j = int(np.searchsorted(beat_arr, t_ref))
    j = max(0, min(len(beat_arr) - 1, j))

    candidates: List[int] = []
    search_span = max(6, meter * 3)
    for delta in range(-search_span, search_span + 1):
        idx = j + delta
        if 0 <= idx < len(beats) and ((idx - bar_phase) % meter) == 0:
            candidates.append(idx)
    if not candidates:
        return max(0, bar_phase)
    return min(candidates, key=lambda k: abs(beat_arr[k] - t_ref))


def _downbeats_from_bar_index(beats: List[float], meter_num: int, bar0_index: int) -> List[float]:
    meter = max(1, meter_num)
    if not beats:
        return []
    start = max(0, bar0_index)
    downbeats: List[float] = []
    for idx in range(start, len(beats), meter):
        downbeats.append(float(beats[idx]))
    return downbeats


def _smooth_bpm_series(bpm: np.ndarray) -> np.ndarray:
    if bpm.size < 3:
        return bpm
    out = bpm.copy()
    if bpm.size >= 5:
        for i in range(2, bpm.size - 2):
            out[i] = float(np.median(bpm[i - 2 : i + 3]))
    alpha = 0.18
    for i in range(1, out.size):
        out[i] = (1.0 - alpha) * out[i - 1] + alpha * out[i]
    return out


def _segment_bars_to_events(bar_bpms: np.ndarray, max_err_bpm: float, min_bars: int) -> List[Tuple[int, int, float]]:
    segments: List[Tuple[int, int, float]] = []
    if bar_bpms.size == 0:
        return segments
    n = bar_bpms.size
    i = 0
    while i < n:
        j = min(n, i + max(1, min_bars))
        while j < n:
            window = bar_bpms[i : j + 1]
            val = float(np.median(window))
            err = float(np.max(np.abs(window - val)))
            if err <= max_err_bpm:
                j += 1
            else:
                break
        window = bar_bpms[i:j]
        val = float(np.median(window)) if window.size else float(bar_bpms[i])
        segments.append((i, j, val))
        i = j
    return segments


def _best_phases(anchors: List[Anchor], bpm: float, settings: TempoBuildSettings) -> List[float]:
    if not anchors or bpm <= 1e-6:
        return [0.0]
    spb = 60.0 / max(1e-6, bpm)
    grid = max(60, int(settings.phase_grid))
    phase_values = np.linspace(0.0, spb, grid, endpoint=False)
    times = np.array([a.t for a in anchors], dtype=np.float64)
    weights = np.array([_cue_weight(a) for a in anchors], dtype=np.float64)
    if not np.any(weights):
        weights = np.ones_like(times)

    scores = []
    for phi in phase_values:
        phase = (times - phi) % spb
        dist = np.minimum(phase, spb - phase)
        score = float(np.sum(weights * np.exp(-((dist / 0.020) ** 2))))
        scores.append(score)

    k = max(1, int(settings.phase_candidates))
    order = np.argsort(scores)[-k:][::-1]
    return [float(phase_values[i]) for i in order]


def _tempo_hypotheses(anchors: List[Anchor], bpm0: float, settings: TempoBuildSettings) -> List[Tuple[float, float]]:
    if bpm0 <= 0:
        bpm0 = 120.0
    bpm_candidates = _metrical_bpm_candidates(bpm0, settings)
    hypotheses: List[Tuple[float, float]] = []
    for bpm in bpm_candidates:
        for phase in _best_phases(anchors, bpm, settings):
            hypotheses.append((bpm, phase))
    return hypotheses


def _viterbi_assign_indices(
    anchors: List[Anchor],
    bpm: float,
    phase: float,
    settings: TempoBuildSettings,
) -> Optional[List[int]]:
    if len(anchors) < 2 or bpm <= 1e-6:
        return None
    spb = 60.0 / max(1e-6, bpm)
    times = np.array([a.t for a in anchors], dtype=np.float64)
    weights = np.array([max(1e-6, _cue_weight(a)) for a in anchors], dtype=np.float64)

    k_neigh = max(1, int(settings.dp_k_neighborhood))
    max_jump = max(1, int(settings.dp_max_jump_beats))

    candidates: List[List[int]] = []
    for t in times:
        k_hat = int(np.round((t - phase) / spb))
        ks = list(range(k_hat - k_neigh, k_hat + k_neigh + 1))
        ks = [k for k in ks if k >= 0]
        if not ks:
            ks = [0]
        candidates.append(ks)

    dp: List[np.ndarray] = [np.full(len(c), np.inf, dtype=np.float64) for c in candidates]
    back: List[np.ndarray] = [np.full(len(c), -1, dtype=int) for c in candidates]
    prev_spb: List[np.ndarray] = [np.full(len(c), spb, dtype=np.float64) for c in candidates]

    sigma = max(0.005, float(settings.dp_sigma_sec))
    lambda_tempo = float(settings.dp_lambda_tempo)
    lambda_dev = float(settings.dp_lambda_dev)
    lambda_jump = float(settings.dp_lambda_jump)

    for m, k in enumerate(candidates[0]):
        d = times[0] - (phase + k * spb)
        dp[0][m] = (d / sigma) ** 2 / weights[0]

    for j in range(1, len(anchors)):
        tj = times[j]
        for m, k in enumerate(candidates[j]):
            best_cost = np.inf
            best_prev = -1
            best_local_spb = spb
            for mp, kp in enumerate(candidates[j - 1]):
                dk = k - kp
                if dk <= 0 or dk > max_jump:
                    continue
                dt = tj - times[j - 1]
                if dt <= 1e-6:
                    continue
                local_spb = dt / dk
                dev = (local_spb - spb) / spb
                smooth = (local_spb - prev_spb[j - 1][mp]) / spb
                cost = dp[j - 1][mp]
                cost += lambda_jump * (dk - 1) ** 2
                cost += lambda_dev * (dev ** 2)
                cost += lambda_tempo * (smooth ** 2)
                if cost < best_cost:
                    best_cost = cost
                    best_prev = mp
                    best_local_spb = local_spb
            if best_prev >= 0:
                d = tj - (phase + k * spb)
                emit = (d / sigma) ** 2 / weights[j]
                dp[j][m] = best_cost + emit
                back[j][m] = best_prev
                prev_spb[j][m] = best_local_spb

    if not np.isfinite(dp[-1]).any():
        return None
    last_idx = int(np.nanargmin(dp[-1]))
    assignments = [0] * len(anchors)
    idx = last_idx
    for j in range(len(anchors) - 1, -1, -1):
        assignments[j] = candidates[j][idx]
        if j > 0:
            idx = back[j][idx]
            if idx < 0:
                return None

    return assignments


def _beats_from_assignments(
    anchors: List[Anchor],
    assignments: List[int],
    bpm: float,
    phase: float,
    t_end: float,
    settings: TempoBuildSettings,
) -> List[float]:
    if not anchors or not assignments:
        return []
    spb_nom = 60.0 / max(1e-6, bpm)
    weights = np.array([max(1e-6, _cue_weight(a)) for a in anchors], dtype=np.float64)
    indices = np.array(assignments, dtype=int)
    k_min = int(np.min(indices))
    k_max = int(np.max(indices))
    count = k_max - k_min + 1
    beat_times = [0.0] * count
    beat_weights = [0.0] * count
    for anchor, weight, k in zip(anchors, weights, indices):
        idx = k - k_min
        beat_times[idx] += anchor.t * weight
        beat_weights[idx] += weight
    for i in range(count):
        if beat_weights[i] > 0:
            beat_times[i] /= beat_weights[i]
        else:
            beat_times[i] = float("nan")

    # Fill gaps via interpolation/extrapolation.
    for i in range(count):
        if not np.isfinite(beat_times[i]):
            left = i - 1
            while left >= 0 and not np.isfinite(beat_times[left]):
                left -= 1
            right = i + 1
            while right < count and not np.isfinite(beat_times[right]):
                right += 1
            if left >= 0 and right < count:
                span = right - left
                step = (beat_times[right] - beat_times[left]) / span
                beat_times[i] = beat_times[left] + step * (i - left)
            elif left >= 0:
                beat_times[i] = beat_times[left] + spb_nom * (i - left)
            elif right < count:
                beat_times[i] = beat_times[right] - spb_nom * (right - i)
            else:
                beat_times[i] = phase + (k_min + i) * spb_nom

    min_dt = 60.0 / max(settings.tempo_max_bpm, 1e-6)
    for i in range(1, len(beat_times)):
        if beat_times[i] <= beat_times[i - 1] + 1e-6:
            beat_times[i] = beat_times[i - 1] + min_dt

    beats = beat_times

    # Extend backwards to cover early offsets.
    while beats and beats[0] > min_dt:
        beats.insert(0, beats[0] - min_dt)

    return _extend_beats_to_t_end(beats, spb_nom, t_end)


def _extend_beats_to_t_end(beats: List[float], spb: float, t_end: float) -> List[float]:
    if not beats:
        return beats
    min_dt = 0.25 * spb
    if beats[0] > min_dt:
        while beats[0] - spb > 0.0:
            beats.insert(0, beats[0] - spb)
    if t_end <= 0:
        return beats
    while beats[-1] + spb < t_end + spb:
        next_dt = max(min_dt, beats[-1] - beats[-2]) if len(beats) > 1 else spb
        beats.append(beats[-1] + max(min_dt, next_dt))
    return beats


def _solve_beats_global(
    anchors: List[Anchor],
    bpm_prior: float,
    settings: TempoBuildSettings,
    t_end: float,
) -> BeatSolveResult:
    hypotheses = _tempo_hypotheses(anchors, bpm_prior, settings)
    best_result: Optional[BeatSolveResult] = None
    best_score = float("inf")
    meter_num = max(1, settings.meter_num)
    for bpm, phase in hypotheses:
        assignments = _viterbi_assign_indices(anchors, bpm, phase, settings)
        if assignments is None:
            continue
        beats = _beats_from_assignments(anchors, assignments, bpm, phase, t_end, settings)
        if not beats:
            continue
        total_score = _musical_score(beats, bpm, anchors, meter_num)
        if not np.isfinite(total_score):
            continue
        if total_score < best_score:
            best_score = total_score
            bar_phase = _choose_bar_phase(beats, anchors, meter_num)
            bar0_index = _choose_bar0_index(beats, anchors, bar_phase, meter_num)
            best_result = BeatSolveResult(
                beats=list(beats),
                bar_phase=bar_phase,
                bar0_index=bar0_index,
                bpm=bpm,
            )
    if best_result is not None:
        return best_result
    t0 = _best_phase_t0(anchors, bpm_prior, settings)
    beats = _make_initial_beats(anchors, bpm_prior, t0, t_end)
    return BeatSolveResult(beats=beats, bar_phase=0, bar0_index=0, bpm=bpm_prior)


def _estimate_tempo_bpm_from_anchors(
    anchors: List[Anchor], settings: TempoBuildSettings
) -> Tuple[float, str, int]:
    hint_bpm, hint_support, hint_source = _strong_tempo_hint(anchors, settings)

    usable = _pick_anchor_set(anchors)
    usable = _filter_anchors_for_tempo(usable)
    derived_bpm = 0.0
    ioi_count = 0

    if len(usable) >= 8:
        usable = sorted(usable, key=lambda a: a.t)
        times = np.array([a.t for a in usable], dtype=np.float64)
        weights = np.array([_anchor_weight(a) for a in usable], dtype=np.float64)
        iois, pair_weights = _weighted_iois(times, weights)
        mask = (iois > 0.08) & (iois < 2.0)
        iois = iois[mask]
        pair_weights = pair_weights[mask]
        if iois.size >= 8:
            ioi_count = int(iois.size)
            bpms = 60.0 / iois
            folded = np.empty_like(bpms)
            fold_dir = np.zeros_like(bpms)
            for i, bpm in enumerate(bpms):
                b = float(bpm)
                dir_hint = 0
                while b < settings.tempo_min_bpm:
                    b *= 2.0
                    dir_hint -= 1
                while b > settings.tempo_max_bpm:
                    b *= 0.5
                    dir_hint += 1
                folded[i] = b
                fold_dir[i] = dir_hint

            bins = np.linspace(settings.tempo_min_bpm, settings.tempo_max_bpm, 300)
            hist, edges = np.histogram(folded, bins=bins, weights=pair_weights if pair_weights.size else None)
            if hist.size:
                peaks, _ = find_peaks(hist, distance=5)
                if peaks.size:
                    idx = int(peaks[np.argmax(hist[peaks])])
                else:
                    idx = int(np.argmax(hist))
                bpm = float((edges[idx] + edges[idx + 1]) / 2.0)

                down_fold_ratio = float(np.mean(fold_dir > 0)) if fold_dir.size else 0.0
                if down_fold_ratio > 0.35:
                    bpm = min(settings.tempo_max_bpm, bpm * 2.0)

                bpm = _choose_tempo_octave(bpm, iois, times, settings)

                fast = _fast_candidate_from_core(iois, settings)
                if fast is not None and fast > bpm * 1.20:
                    bpm = _choose_tempo_octave(fast, iois, times, settings)

                slow = _slow_candidate_from_core(anchors, settings)
                if slow:
                    slow = float(np.clip(slow, settings.tempo_min_bpm, settings.tempo_max_bpm))
                    if slow < bpm and (bpm / max(slow, 1e-6)) < 1.25:
                        bpm = slow

                derived_bpm = float(np.clip(bpm, settings.tempo_min_bpm, settings.tempo_max_bpm))

    if derived_bpm <= 0.0:
        if hint_bpm:
            return (
                float(np.clip(hint_bpm, settings.tempo_min_bpm, settings.tempo_max_bpm)),
                hint_source if hint_source == "kick" else "",
                int(hint_support if hint_source == "kick" else 0),
            )
        return 120.0, "", 0

    if not hint_bpm:
        return derived_bpm, "", 0

    if hint_source == "kick":
        return (
            float(np.clip(hint_bpm, settings.tempo_min_bpm, settings.tempo_max_bpm)),
            "kick",
            int(hint_support),
        )

    ratio = max(hint_bpm, derived_bpm) / max(1e-6, min(hint_bpm, derived_bpm))
    if ratio <= 1.35:
        blended = 0.5 * (hint_bpm + derived_bpm)
        return float(np.clip(blended, settings.tempo_min_bpm, settings.tempo_max_bpm)), "", 0
    return derived_bpm, "", 0


def _make_initial_beats(anchors: List[Anchor], bpm: float, t0: float, t1: float) -> List[float]:
    spb = 60.0 / max(1e-9, bpm)
    n = int(np.ceil((t1 - t0) / spb)) + 2
    return [t0 + i * spb for i in range(n)]


def _best_phase_t0(anchors: List[Anchor], bpm: float, settings: TempoBuildSettings) -> float:
    if not anchors or bpm <= 1e-6:
        return 0.0
    spb = 60.0 / max(1e-9, bpm)
    strong = [a for a in anchors if a.source in {"kick", "snare"}]
    use = strong if len(strong) >= 12 else anchors
    if not use:
        return 0.0
    use = sorted(use, key=lambda a: a.t)
    times = np.array([a.t for a in use], dtype=np.float64)
    weights = np.array([0.2 + 0.8 * np.clip(a.strength, 0.0, 1.0) for a in use], dtype=np.float64)

    phases = np.linspace(0.0, spb, 240, endpoint=False)
    best_phi = 0.0
    best_score = -1e18
    for phi in phases:
        phase = (times - phi) % spb
        dist = np.minimum(phase, spb - phase)
        score = float(np.sum(weights * np.exp(-((dist / 0.020) ** 2))))
        if score > best_score:
            best_score = score
            best_phi = float(phi)

    first = float(times[0])
    k = np.floor((first - best_phi) / spb)
    t0 = float(k * spb + best_phi)
    return max(0.0, t0)


def _confidence(beats: List[float], anchors: List[Anchor], settings: TempoBuildSettings) -> ConfidenceReport:
    notes: List[str] = []
    if not beats or not anchors:
        return ConfidenceReport(
            confidence="low",
            median_residual_ms=999.0,
            p95_residual_ms=999.0,
            anchor_count=len(anchors),
            bpm_min=0.0,
            bpm_max=0.0,
            notes=["Missing beats or anchors."],
        )

    b = np.array(beats, dtype=np.float64)

    def _residual_stats(sources: Optional[set]) -> Optional[Tuple[float, float]]:
        subset = anchors if sources is None else [a for a in anchors if a.source in sources]
        if not subset:
            return None
        times = np.array([a.t for a in subset], dtype=np.float64)
        idx = np.searchsorted(b, times)
        idx0 = np.clip(idx - 1, 0, len(b) - 1)
        idx1 = np.clip(idx, 0, len(b) - 1)
        d0 = np.abs(times - b[idx0])
        d1 = np.abs(times - b[idx1])
        d = np.minimum(d0, d1) * 1000.0
        return float(np.median(d)), float(np.percentile(d, 95))

    ks_stats = _residual_stats({"kick", "snare"})
    all_stats = _residual_stats(None)
    med = (ks_stats or all_stats or (999.0, 999.0))[0]
    p95 = (ks_stats or all_stats or (999.0, 999.0))[1]

    if ks_stats:
        notes.append(f"Kick/snare residuals median {ks_stats[0]:.1f} ms, p95 {ks_stats[1]:.1f} ms")
    if all_stats and (not ks_stats or any(all_stats[i] > ks_stats[i] + 5.0 for i in range(2))):
        notes.append(f"All anchors median {all_stats[0]:.1f} ms, p95 {all_stats[1]:.1f} ms")
    if len(anchors) < 12:
        notes.append("Low anchor count; sparse sections may be uncertain.")

    dt = np.diff(b)
    if dt.size:
        bpms = 60.0 / np.maximum(dt, 1e-9)
        bpm_min = float(np.percentile(bpms, 5))
        bpm_max = float(np.percentile(bpms, 95))
    else:
        bpm_min = bpm_max = 0.0

    if med <= settings.good_median_ms and p95 <= settings.good_p95_ms:
        conf = "high"
    elif med <= settings.med_median_ms and p95 <= settings.med_p95_ms:
        conf = "med"
    else:
        conf = "low"

    return ConfidenceReport(
        confidence=conf,
        median_residual_ms=med,
        p95_residual_ms=p95,
        anchor_count=len(anchors),
        bpm_min=bpm_min,
        bpm_max=bpm_max,
        notes=notes,
    )


def _tempo_curve_from_beats(beats: List[float]) -> np.ndarray:
    if len(beats) < 2:
        return np.array([], dtype=np.float64)
    dt = np.diff(np.array(beats, dtype=np.float64))
    bpm = 60.0 / np.maximum(dt, 1e-6)
    if bpm.size >= 3:
        smooth = bpm.copy()
        for i in range(1, bpm.size - 1):
            smooth[i] = float(np.median(bpm[i - 1 : i + 2]))
        bpm = smooth
    return bpm


def _tempo_events_from_beats(
    beats: List[float],
    ticks_per_beat: int,
    settings: TempoBuildSettings,
    bar0_index: int = 0,
) -> List[dict]:
    if len(beats) < 2:
        return [{"tick": 0, "us_per_beat": 500000}]

    meter = max(1, settings.meter_num)
    density_target = {
        "every_beat": 1,
        "every_bar": 1,
        "every_2_bars": 2,
        "every_4_bars": 4,
        "adaptive": 2,
    }.get(settings.event_density, 2)

    spb = np.diff(np.array(beats, dtype=np.float64))
    bpm_series = 60.0 / np.maximum(spb, 1e-6)
    bpm_series = _smooth_bpm_series(bpm_series)

    start_idx = max(0, bar0_index)
    bar_starts: List[int] = []
    idx = start_idx
    while idx + meter <= bpm_series.size:
        bar_starts.append(idx)
        idx += meter

    if not bar_starts:
        mean_bpm = float(np.median(bpm_series)) if bpm_series.size else 120.0
        uspb = int(round(60_000_000.0 / max(1e-6, mean_bpm)))
        return [{"tick": 0, "us_per_beat": uspb}]

    bar_bpms = np.array([float(np.median(bpm_series[i : i + meter])) for i in bar_starts], dtype=np.float64)
    min_bars = max(2, int(np.ceil(settings.min_event_step_beats / meter)))
    min_bars = max(min_bars, density_target)
    segments = _segment_bars_to_events(bar_bpms, max_err_bpm=0.8, min_bars=min_bars)

    events: List[dict] = []
    for start_bar, _, bpm in segments:
        if start_bar >= len(bar_starts):
            continue
        beat_idx = bar_starts[start_bar]
        tick = int(beat_idx * ticks_per_beat)
        uspb = int(round(60_000_000.0 / max(1e-6, bpm)))
        if events and events[-1]["tick"] == tick:
            events[-1]["us_per_beat"] = uspb
        else:
            events.append({"tick": tick, "us_per_beat": uspb})

    if not events:
        bpm = float(np.median(bar_bpms))
        events = [{"tick": 0, "us_per_beat": int(round(60_000_000.0 / max(1e-6, bpm)))}]
    if events[0]["tick"] > 0:
        lead = {"tick": 0, "us_per_beat": events[0]["us_per_beat"]}
        events.insert(0, lead)

    events.sort(key=lambda ev: ev["tick"])
    return events


def build_fast_tempo(
    anchors: List[Anchor],
    ticks_per_beat: int,
    settings: TempoBuildSettings,
    t_end: float,
) -> TempoBuildResult:
    if t_end <= 0:
        t_end = anchors[-1].t if anchors else 0.0

    bpm, hint_source, hint_support = _estimate_tempo_bpm_from_anchors(anchors, settings)

    can_lock_metrical_level = hint_source == "kick" and hint_support >= 24
    hint_weight = 0.80 if can_lock_metrical_level else 0.15
    min_bars = max(2, int(max(1, math.ceil(settings.min_event_step_beats / max(1, settings.meter_num)))))
    dev_lambda = settings.dp_lambda_dev * (2.5 if not can_lock_metrical_level else 1.0)
    tempo_smooth_lambda = settings.dp_lambda_tempo * (2.0 if not can_lock_metrical_level else 1.0)
    mapper_settings = TempoMapperBestSettings(
        meter_num=settings.meter_num,
        meter_den=settings.meter_den,
        tempo_min_bpm=settings.tempo_min_bpm,
        tempo_max_bpm=settings.tempo_max_bpm,
        ticks_per_beat=ticks_per_beat,
        phase_grid=settings.phase_grid,
        top_phases=settings.phase_candidates,
        dp_sigma_sec=settings.dp_sigma_sec,
        dp_k_neighborhood=settings.dp_k_neighborhood,
        dp_max_jump=settings.dp_max_jump_beats,
        dp_lambda_jump=settings.dp_lambda_jump,
        dp_lambda_dev=dev_lambda,
        dp_lambda_tempo_smooth=tempo_smooth_lambda,
        score_w_hint=hint_weight,
        score_w_high_bpm=0.0 if can_lock_metrical_level else 20.0,
        high_bpm_threshold=140.0,
        prune_if_hint_strong=can_lock_metrical_level,
        seg_min_bars=min_bars,
    )

    mapper_result = build_tempo_map_best(anchors, t_end, bpm, mapper_settings)
    beats = mapper_result.beats_sec or []
    confidence = _confidence(beats, anchors, settings)
    downbeats = _downbeats_from_bar_index(beats, settings.meter_num, mapper_result.bar0_index) if settings.meter_num > 0 else []
    tempo_events = [
        {"tick": int(ev["tick"]), "us_per_beat": int(ev["us_per_beat"])} for ev in mapper_result.tempo_events
    ]

    tempo_map = TempoMapJSON(
        ticks_per_beat=ticks_per_beat,
        meter_num=settings.meter_num,
        meter_den=settings.meter_den,
        beats_sec=[float(x) for x in beats],
        downbeats_sec=[float(x) for x in downbeats],
        tempo_events=tempo_events,
    )
    return TempoBuildResult(engine_used="fast", tempo_map=tempo_map, confidence=confidence)
