from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import copy
import math
import struct
import numpy as np

from .types import Anchor


@dataclass
class TempoMapperBestSettings:
    meter_num: int = 4
    meter_den: int = 4
    tempo_min_bpm: float = 40.0
    tempo_max_bpm: float = 220.0
    ticks_per_beat: int = 9600
    metrical_candidates: Tuple[float, ...] = (0.5, 2.0 / 3.0, 0.75, 1.0, 1.5, 2.0)
    phase_grid: int = 240
    top_phases: int = 6
    dp_sigma_sec: float = 0.020
    dp_k_neighborhood: int = 3
    dp_max_jump: int = 12
    dp_lambda_jump: float = 0.25
    dp_lambda_dev: float = 5.0
    dp_lambda_tempo_smooth: float = 2.0
    score_w_align: float = 1.00
    score_w_snare: float = 0.85
    score_w_kick: float = 0.60
    score_w_smooth: float = 0.40
    score_w_hint: float = 0.80
    score_w_high_bpm: float = 0.0
    high_bpm_threshold: float = 140.0
    prune_if_hint_strong: bool = True
    hint_strong_threshold: float = 0.62
    hint_force_multipliers: Tuple[float, ...] = (1.0,)
    enable_anchor_calibration: bool = True
    calibration_passes: int = 1
    max_offset_ms: float = 60.0
    per_source_offsets: bool = True
    global_offset_first: bool = True
    smooth_median_len: int = 5
    smooth_ema_alpha: float = 0.18
    seg_max_err_bpm: float = 0.8
    seg_min_bars: int = 2


@dataclass
class TempoBuildResult:
    bpm_median: float
    beats_sec: List[float]
    bar0_index: int
    tempo_events: List[Dict[str, int]]
    midi_bytes: bytes
    debug: Dict[str, float]


_CUE_WEIGHT = {"kick": 1.0, "snare": 0.85, "drums": 0.5, "hh": 0.18}


def cue_weight(anchor: Anchor) -> float:
    base = _CUE_WEIGHT.get(anchor.source, 0.4)
    strength = float(np.clip(anchor.strength, 0.0, 1.0))
    return base * (0.25 + 0.75 * strength)


def _vlq(value: int) -> bytes:
    if value < 0:
        value = 0
    out = bytearray([value & 0x7F])
    value >>= 7
    while value:
        out.append(0x80 | (value & 0x7F))
        value >>= 7
    out.reverse()
    return bytes(out)


def _midi_header(fmt: int, tracks: int, tpq: int) -> bytes:
    return b"MThd" + struct.pack(">IHHH", 6, fmt, tracks, tpq)


def _midi_track(body: bytes) -> bytes:
    return b"MTrk" + struct.pack(">I", len(body)) + body


def _meta(delta: int, meta_type: int, payload: bytes) -> bytes:
    return _vlq(delta) + bytes([0xFF, meta_type]) + _vlq(len(payload)) + payload


def _tempo_payload(us_per_beat: int) -> bytes:
    clamped = int(max(1, min(us_per_beat, 0xFFFFFF)))
    return bytes([(clamped >> 16) & 0xFF, (clamped >> 8) & 0xFF, clamped & 0xFF])


def _timesig_payload(numer: int, denom: int) -> bytes:
    denom_pow = int(round(math.log(denom, 2))) if denom > 0 else 2
    return bytes([numer & 0xFF, denom_pow & 0xFF, 24, 8])


def write_conductor_midi(
    tempo_events: List[Dict[str, int]],
    settings: TempoMapperBestSettings,
    extra_timesig_ticks: Optional[List[int]] = None,
) -> bytes:
    events = sorted(tempo_events, key=lambda ev: ev["tick"])
    if not events or events[0]["tick"] != 0:
        lead = events[0]["us_per_beat"] if events else 500000
        events.insert(0, {"tick": 0, "us_per_beat": lead})

    track = bytearray()
    track += _meta(0, 0x03, b"Conductor")
    track += _meta(0, 0x58, _timesig_payload(settings.meter_num, settings.meter_den))

    ts_ticks = sorted(set(extra_timesig_ticks or []))
    ts_ptr = 0
    last_tick = 0

    for ev in events:
        tick = int(ev["tick"])
        while ts_ptr < len(ts_ticks) and ts_ticks[ts_ptr] <= tick:
            target = ts_ticks[ts_ptr]
            track += _meta(target - last_tick, 0x58, _timesig_payload(settings.meter_num, settings.meter_den))
            last_tick = target
            ts_ptr += 1
        track += _meta(tick - last_tick, 0x51, _tempo_payload(int(ev["us_per_beat"])))
        last_tick = tick

    while ts_ptr < len(ts_ticks):
        target = ts_ticks[ts_ptr]
        track += _meta(target - last_tick, 0x58, _timesig_payload(settings.meter_num, settings.meter_den))
        last_tick = target
        ts_ptr += 1

    track += _meta(0, 0x2F, b"")
    return _midi_header(1, 1, settings.ticks_per_beat) + _midi_track(bytes(track))


def _weighted_median(values: np.ndarray, weights: np.ndarray) -> float:
    if not len(values):
        return 0.0
    order = np.argsort(values)
    v_sorted = values[order]
    w_sorted = weights[order]
    cumsum = np.cumsum(w_sorted)
    cutoff = 0.5 * (cumsum[-1] + 1e-12)
    idx = int(np.searchsorted(cumsum, cutoff, side="left"))
    return float(v_sorted[min(idx, len(v_sorted) - 1)])


def _huber(val: float) -> float:
    aval = abs(val)
    if aval <= 1.0:
        return 0.5 * val * val
    return aval - 0.5


def top_phase_candidates(anchors: List[Anchor], bpm: float, settings: TempoMapperBestSettings) -> List[float]:
    if not anchors or bpm <= 0:
        return [0.0]
    spb = 60.0 / max(1e-9, bpm)
    phases = np.linspace(0.0, spb, max(1, int(settings.phase_grid)), endpoint=False)
    times = np.array([a.t for a in anchors], dtype=np.float64)
    weights = np.array([cue_weight(a) for a in anchors], dtype=np.float64)
    if not np.any(weights):
        weights[:] = 1.0

    for idx, anchor in enumerate(anchors):
        if anchor.source == "kick":
            weights[idx] *= 1.15
        elif anchor.source == "snare":
            weights[idx] *= 1.05
        elif anchor.source == "hh":
            weights[idx] *= 0.85

    sigma = 0.020
    scores = np.empty_like(phases)
    for i, phi in enumerate(phases):
        offset = (times - phi) % spb
        dist = np.minimum(offset, spb - offset)
        scores[i] = float(np.sum(weights * np.exp(-((dist / sigma) ** 2))))

    k = max(1, min(int(settings.top_phases), len(scores)))
    order = np.argsort(scores)[-k:][::-1]
    return [float(phases[i]) for i in order]


def viterbi_assign_indices(
    anchors: List[Anchor],
    bpm: float,
    phi: float,
    settings: TempoMapperBestSettings,
) -> Optional[List[int]]:
    if len(anchors) < 2 or bpm <= 0:
        return None
    spb = 60.0 / max(1e-9, bpm)
    times = np.array([a.t for a in anchors], dtype=np.float64)
    if times.size >= 2:
        min_step = 1e-5
        for idx in range(1, times.size):
            if times[idx] <= times[idx - 1]:
                times[idx] = times[idx - 1] + min_step
    weights = np.array([max(1e-6, cue_weight(a)) for a in anchors], dtype=np.float64)
    k_neigh = max(1, int(settings.dp_k_neighborhood))
    max_jump = max(1, int(settings.dp_max_jump))
    sigma = max(0.005, float(settings.dp_sigma_sec))

    candidates: List[List[int]] = []
    for t in times:
        k_hat = int(round((t - phi) / spb))
        ks = list(range(k_hat - k_neigh, k_hat + k_neigh + 1))
        ks = [k for k in ks if k >= 0]
        candidates.append(ks or [0])

    dp = [np.full(len(cset), np.inf, dtype=np.float64) for cset in candidates]
    back = [np.full(len(cset), -1, dtype=int) for cset in candidates]
    prev_spb = [np.full(len(cset), spb, dtype=np.float64) for cset in candidates]

    for idx, k in enumerate(candidates[0]):
        d = times[0] - (phi + k * spb)
        dp[0][idx] = _huber(d / sigma) / weights[0]

    lj = float(settings.dp_lambda_jump)
    ld = float(settings.dp_lambda_dev)
    ls = float(settings.dp_lambda_tempo_smooth)

    for j in range(1, len(anchors)):
        tj = times[j]
        for m, k in enumerate(candidates[j]):
            best_cost = np.inf
            best_prev = -1
            best_local_spb = spb
            best_jump = 1
            for mp, kp in enumerate(candidates[j - 1]):
                dk = k - kp
                if dk < 0 or dk > max_jump:
                    continue
                cost = dp[j - 1][mp]
                prev_local = prev_spb[j - 1][mp]
                if dk == 0:
                    local_spb = prev_local
                else:
                    dt = tj - times[j - 1]
                    if dt <= 1e-9:
                        continue
                    local_spb = dt / dk
                    dev = (local_spb - spb) / spb
                    smooth = (local_spb - prev_local) / spb
                    cost += lj * float(dk - 1)
                    cost += ld * float(dev * dev)
                    cost += ls * float(smooth * smooth)
                if cost < best_cost:
                    best_cost = cost
                    best_prev = mp
                    best_local_spb = local_spb
                    best_jump = dk
            if best_prev >= 0:
                d = tj - (phi + k * spb)
                if best_jump == 0:
                    sigma_rep = max(4.0 * sigma, 0.08)
                    emit = _huber(d / sigma_rep) / weights[j]
                else:
                    emit = _huber(d / sigma) / weights[j]
                dp[j][m] = best_cost + emit
                back[j][m] = best_prev
                prev_spb[j][m] = best_local_spb

    if not np.isfinite(dp[-1]).any():
        return None
    idx = int(np.nanargmin(dp[-1]))
    assignment = [0] * len(anchors)
    for j in range(len(anchors) - 1, -1, -1):
        assignment[j] = candidates[j][idx]
        if j == 0:
            break
        idx = back[j][idx]
        if idx < 0:
            return None
    return assignment


def build_beats_from_assignments(
    anchors: List[Anchor],
    assignments: List[int],
    t_end: float,
    bpm: float,
    phi: float,
    settings: TempoMapperBestSettings,
) -> np.ndarray:
    if not anchors or not assignments:
        return np.array([], dtype=np.float64)
    spb = 60.0 / max(1e-9, bpm)
    indices = np.array(assignments, dtype=int)
    max_k = int(np.max(indices)) if indices.size else 0
    approx_beats = int(math.ceil((t_end - phi) / spb)) + 6
    n_beats = max(max_k + 1, approx_beats, 8)
    buckets: List[List[Tuple[float, float]]] = [[] for _ in range(n_beats)]
    for anchor, idx in zip(anchors, indices):
        if 0 <= idx < n_beats:
            buckets[idx].append((anchor.t, cue_weight(anchor)))

    beats = np.full(n_beats, np.nan, dtype=np.float64)

    def weighted_median(values: List[Tuple[float, float]]) -> float:
        ordered = sorted(values, key=lambda pair: pair[0])
        total = sum(w for _, w in ordered) + 1e-12
        acc = 0.0
        for value, weight in ordered:
            acc += weight
            if acc >= 0.5 * total:
                return float(value)
        return float(ordered[-1][0])

    for idx, pairs in enumerate(buckets):
        if pairs:
            beats[idx] = weighted_median(pairs)

    grid = phi + np.arange(n_beats, dtype=np.float64) * spb
    missing = np.isnan(beats)
    beats[missing] = grid[missing]

    dt = np.diff(beats)
    dt = np.clip(dt, 60.0 / settings.tempo_max_bpm, 60.0 / settings.tempo_min_bpm)
    beats_smoothed = beats.copy()
    for i in range(1, beats_smoothed.size):
        beats_smoothed[i] = beats_smoothed[i - 1] + dt[i - 1]
    return beats_smoothed


def _signed_residuals_to_nearest_beat(
    beats: np.ndarray,
    anchors: List[Anchor],
    sources: Optional[Tuple[str, ...]] = None,
) -> Tuple[np.ndarray, np.ndarray]:
    selected = anchors if sources is None else [a for a in anchors if a.source in sources]
    if not selected or beats.size == 0:
        return np.array([], dtype=np.float64), np.array([], dtype=np.float64)
    times = np.array([a.t for a in selected], dtype=np.float64)
    weights = np.array([cue_weight(a) for a in selected], dtype=np.float64)
    idx = np.searchsorted(beats, times)
    idx0 = np.clip(idx - 1, 0, len(beats) - 1)
    idx1 = np.clip(idx, 0, len(beats) - 1)
    d0 = np.abs(times - beats[idx0])
    d1 = np.abs(times - beats[idx1])
    nearest = np.where(d0 <= d1, beats[idx0], beats[idx1])
    return times - nearest, weights


def residual_report_ms(
    beats: np.ndarray,
    anchors: List[Anchor],
    sources: Tuple[str, ...],
) -> Tuple[float, float]:
    resid, _ = _signed_residuals_to_nearest_beat(beats, anchors, sources)
    if resid.size == 0:
        return float("inf"), float("inf")
    abs_ms = np.abs(resid) * 1000.0
    return float(np.median(abs_ms)), float(np.percentile(abs_ms, 95))


def calibrate_anchor_offsets(
    anchors: List[Anchor],
    beats: np.ndarray,
    settings: TempoMapperBestSettings,
) -> Tuple[List[Anchor], Dict[str, float]]:
    adjusted = [Anchor(a.t, a.strength, a.source) for a in anchors]
    offsets: Dict[str, float] = {}
    if beats.size == 0 or not adjusted:
        return adjusted, offsets
    max_offset = float(settings.max_offset_ms) / 1000.0

    def apply_delta(delta: float, sources: Optional[Tuple[str, ...]]) -> None:
        for anchor in adjusted:
            if sources is None or anchor.source in sources:
                anchor.t -= delta

    if settings.global_offset_first:
        resid, weights = _signed_residuals_to_nearest_beat(beats, adjusted, ("kick", "snare"))
        if resid.size < 12:
            resid, weights = _signed_residuals_to_nearest_beat(beats, adjusted, ("kick", "snare", "drums"))
        if resid.size:
            delta = float(np.clip(_weighted_median(resid, weights), -max_offset, max_offset))
            apply_delta(delta, None)
            offsets["global"] = 1000.0 * delta

    if settings.per_source_offsets:
        for source in ("kick", "snare", "drums", "hh"):
            resid, weights = _signed_residuals_to_nearest_beat(beats, adjusted, (source,))
            if resid.size < 8:
                continue
            delta = float(np.clip(_weighted_median(resid, weights), -max_offset, max_offset))
            apply_delta(delta, (source,))
            offsets[source] = 1000.0 * delta

    adjusted.sort(key=lambda a: a.t)
    return adjusted, offsets


def choose_bar_phase_and_origin(beats: np.ndarray, anchors: List[Anchor], meter_num: int) -> Tuple[int, int]:
    ks = [a for a in anchors if a.source in ("kick", "snare")]
    if not ks or beats.size == 0:
        return 0, 0
    times = np.array([a.t for a in ks], dtype=np.float64)
    idx = np.searchsorted(beats, times)
    idx0 = np.clip(idx - 1, 0, len(beats) - 1)
    idx1 = np.clip(idx, 0, len(beats) - 1)
    nearer = np.where(np.abs(times - beats[idx0]) <= np.abs(times - beats[idx1]), idx0, idx1)

    def weight(anchor: Anchor) -> float:
        base = 1.0 if anchor.source == "kick" else 0.85
        return base * (0.25 + 0.75 * float(np.clip(anchor.strength, 0.0, 1.0)))

    best_phase = 0
    best_cost = float("inf")
    meter = max(1, meter_num)
    for phase in range(meter):
        cost = 0.0
        for anchor, idx_anchor in zip(ks, nearer):
            pos = (int(idx_anchor) - phase) % meter
            if anchor.source == "kick":
                if pos == 0:
                    pen = 0.0
                elif pos == (2 % meter):
                    pen = 0.4
                else:
                    pen = 1.0
            else:
                pen = 0.0 if pos in (1 % meter, 3 % meter) else 1.0
            cost += weight(anchor) * pen
        if cost < best_cost:
            best_cost = cost
            best_phase = phase

    ref_time = float(np.min(times))
    j = int(np.searchsorted(beats, ref_time))
    j = max(0, min(len(beats) - 1, j))
    candidates = []
    for delta in range(-8, 9):
        idx_cand = j + delta
        if 0 <= idx_cand < len(beats) and (idx_cand % meter) == best_phase:
            candidates.append(idx_cand)
    if not candidates:
        return best_phase, 0
    bar0 = min(candidates, key=lambda idx_cand: abs(float(beats[idx_cand]) - ref_time))
    return best_phase, int(bar0)


def smooth_bpm_series(bpm: np.ndarray, settings: TempoMapperBestSettings) -> np.ndarray:
    if bpm.size == 0:
        return bpm
    out = bpm.copy()
    window = max(1, int(settings.smooth_median_len))
    if window >= 3 and out.size >= window:
        radius = window // 2
        buf = out.copy()
        for i in range(radius, out.size - radius):
            buf[i] = float(np.median(out[i - radius : i + radius + 1]))
        out = buf
    alpha = float(settings.smooth_ema_alpha)
    if 0.0 < alpha < 1.0:
        for i in range(1, out.size):
            out[i] = (1.0 - alpha) * out[i - 1] + alpha * out[i]
    return out


def segment_bars_to_events(bar_bpms: np.ndarray, settings: TempoMapperBestSettings) -> List[Tuple[int, int, float]]:
    segments: List[Tuple[int, int, float]] = []
    n = bar_bpms.size
    if n == 0:
        return segments
    i = 0
    max_err = float(settings.seg_max_err_bpm)
    min_bars = max(1, int(settings.seg_min_bars))
    while i < n:
        j = min(n, i + min_bars)
        while j < n:
            window = bar_bpms[i : j + 1]
            val = float(np.median(window))
            err = float(np.max(np.abs(window - val)))
            if err <= max_err:
                j += 1
            else:
                break
        window = bar_bpms[i:j]
        val = float(np.median(window)) if window.size else float(bar_bpms[i])
        segments.append((i, j, val))
        i = j
    return segments


def build_tempo_events_from_beats(
    beats: np.ndarray,
    bar0_index: int,
    settings: TempoMapperBestSettings,
) -> List[Dict[str, int]]:
    if beats.size < 2:
        return [{"tick": 0, "us_per_beat": 500000}]
    meter = max(1, settings.meter_num)
    dt = np.maximum(np.diff(beats), 1e-6)
    bpm = smooth_bpm_series(60.0 / dt, settings)
    bar_bpms = []
    idx = max(0, bar0_index)
    while idx + meter <= bpm.size:
        bar_bpms.append(float(np.median(bpm[idx : idx + meter])))
        idx += meter
    if not bar_bpms:
        median_bpm = float(np.median(bpm)) if bpm.size else 120.0
        uspb = int(round(60_000_000.0 / max(1e-9, median_bpm)))
        return [{"tick": 0, "us_per_beat": uspb}]
    bar_bpms_arr = np.array(bar_bpms, dtype=np.float64)
    segments = segment_bars_to_events(bar_bpms_arr, settings)
    events: List[Dict[str, int]] = []
    tpq = int(settings.ticks_per_beat)
    for start_bar, _, bpm_val in segments:
        beat_idx = bar0_index + start_bar * meter
        tick = int(max(0, beat_idx) * tpq)
        uspb = int(round(60_000_000.0 / max(1e-9, bpm_val)))
        if events and events[-1]["tick"] == tick:
            events[-1]["us_per_beat"] = uspb
        else:
            events.append({"tick": tick, "us_per_beat": uspb})
    if events and events[0]["tick"] > 0:
        events.insert(0, {"tick": 0, "us_per_beat": events[0]["us_per_beat"]})
    return events or [{"tick": 0, "us_per_beat": 500000}]


def score_solution(
    beats: np.ndarray,
    anchors: List[Anchor],
    bpm: float,
    settings: TempoMapperBestSettings,
) -> float:
    if beats.size == 0 or not anchors:
        return float("inf")
    sigma = float(settings.dp_sigma_sec)
    use = [a for a in anchors if a.source in {"kick", "snare", "drums"}] or anchors
    e_align = 0.0
    e_snare = 0.0
    e_kick = 0.0
    beats_arr = beats

    def nearest_idx(t: float) -> int:
        j = int(np.searchsorted(beats_arr, t))
        j0 = max(0, min(len(beats_arr) - 1, j - 1))
        j1 = max(0, min(len(beats_arr) - 1, j))
        if abs(t - beats_arr[j0]) <= abs(t - beats_arr[j1]):
            return j0
        return j1

    for anchor in use:
        idx = nearest_idx(anchor.t)
        resid = anchor.t - beats_arr[idx]
        weight = cue_weight(anchor)
        e_align += weight * _huber(resid / max(1e-9, sigma))
        pos = idx % max(1, settings.meter_num)
        if anchor.source == "snare":
            e_snare += weight * (0.0 if pos in (1 % settings.meter_num, 3 % settings.meter_num) else 1.0)
        elif anchor.source == "kick":
            if pos == 0:
                pen = 0.0
            elif pos == (2 % max(1, settings.meter_num)):
                pen = 0.4
            else:
                pen = 1.0
            e_kick += weight * pen

    if beats_arr.size >= 3:
        bpm_series = 60.0 / np.maximum(np.diff(beats_arr), 1e-6)
        diffs = np.diff(bpm_series)
        denom = max(1e-9, bpm)
        e_smooth = float(np.sum((diffs / denom) ** 2))
    else:
        e_smooth = 0.0

    total = (
        settings.score_w_align * e_align
        + settings.score_w_snare * e_snare
        + settings.score_w_kick * e_kick
        + settings.score_w_smooth * e_smooth
    )
    return float(total)


def hint_strength_kick(anchors: List[Anchor], bpm_hint: float) -> float:
    if bpm_hint <= 0 or len(anchors) < 12:
        return 0.0
    spb = 60.0 / bpm_hint
    ks = [a for a in anchors if a.source in {"kick", "snare"}]
    if len(ks) < 10:
        ks = anchors
    times = np.array([a.t for a in ks], dtype=np.float64)
    if times.size < 12:
        return 0.0
    iois = np.diff(np.sort(times))
    iois = iois[(iois > 0.08) & (iois < 2.0)]
    if iois.size < 8:
        return 0.0
    counts = iois / spb
    frac = np.abs(counts - np.round(counts))
    good = np.exp(-((frac / 0.10) ** 2))
    weights = np.clip(iois, 0.25, 1.2)
    score = float(np.sum(good * weights) / (np.sum(weights) + 1e-9))
    return float(np.clip(score, 0.0, 1.0))


def metrical_candidates_guided(
    bpm_hint: float,
    anchors: List[Anchor],
    settings: TempoMapperBestSettings,
) -> Tuple[float, ...]:
    if not settings.prune_if_hint_strong:
        return settings.metrical_candidates
    strength = hint_strength_kick(anchors, bpm_hint)
    if strength >= settings.hint_strong_threshold:
        return settings.hint_force_multipliers
    return settings.metrical_candidates


def solve_for_bpm_phi(
    anchors_sorted: List[Anchor],
    bpm: float,
    phi: float,
    t_end: float,
    settings: TempoMapperBestSettings,
) -> Optional[np.ndarray]:
    assignments = viterbi_assign_indices(anchors_sorted, bpm, phi, settings)
    if assignments is None:
        return None
    beats = build_beats_from_assignments(anchors_sorted, assignments, t_end, bpm, phi, settings)
    return beats


def choose_best_solution(
    anchors: List[Anchor],
    bpm_hint: float,
    t_end: float,
    settings: TempoMapperBestSettings,
) -> Tuple[float, float, np.ndarray, Dict[str, float]]:
    anchors_sorted = sorted(anchors, key=lambda a: a.t)
    multipliers = settings.metrical_candidates or (1.0,)
    candidates = []
    for mul in multipliers:
        bpm = bpm_hint * float(mul)
        if settings.tempo_min_bpm <= bpm <= settings.tempo_max_bpm:
            candidates.append(float(bpm))
    if not candidates:
        candidates = [float(np.clip(bpm_hint, settings.tempo_min_bpm, settings.tempo_max_bpm))]

    best_score = float("inf")
    best_state: Optional[Tuple[float, float, np.ndarray]] = None
    debug_scores: Dict[str, float] = {}
    hint_strength = hint_strength_kick(anchors_sorted, bpm_hint)
    hint_weight = settings.score_w_hint * hint_strength

    for bpm in candidates:
        for phi in top_phase_candidates(anchors_sorted, bpm, settings):
            beats = solve_for_bpm_phi(anchors_sorted, bpm, phi, t_end, settings)
            if beats is None:
                continue
            score = score_solution(beats, anchors_sorted, bpm, settings)
            ratio = max(bpm, bpm_hint) / max(1e-9, min(bpm, bpm_hint))
            scaled = score * (1.0 + hint_weight * (ratio - 1.0))
            if settings.score_w_high_bpm > 0.0:
                over = max(0.0, bpm - settings.high_bpm_threshold)
                if over > 0.0:
                    scaled += settings.score_w_high_bpm * (over * over)
            debug_scores[f"bpm={bpm:.3f},phi={phi:.4f}"] = scaled
            if scaled < best_score:
                best_score = scaled
                best_state = (bpm, phi, beats)

    if best_state is None:
        bpm = float(np.clip(bpm_hint, settings.tempo_min_bpm, settings.tempo_max_bpm))
        spb = 60.0 / max(1e-9, bpm)
        count = int(math.ceil(t_end / spb)) + 4
        beats = np.arange(count, dtype=np.float64) * spb
        return bpm, 0.0, beats, {"fallback": 1.0}
    return best_state[0], best_state[1], best_state[2], debug_scores


def sparsify_hh_only(anchors: List[Anchor], bpm_hint: float) -> List[Anchor]:
    if bpm_hint <= 0:
        return anchors
    beat_sec = 60.0 / max(1e-9, bpm_hint)
    hh_gap = min(0.35 * beat_sec, 0.120)
    out: List[Anchor] = []
    last_hh = -1e9
    for anchor in sorted(anchors, key=lambda a: a.t):
        if anchor.source != "hh":
            out.append(anchor)
            continue
        if anchor.t - last_hh >= hh_gap:
            out.append(anchor)
            last_hh = anchor.t
        else:
            if out and out[-1].source == "hh" and anchor.strength > out[-1].strength:
                out[-1] = anchor
    return out


def build_tempo_map_best(
    anchors: List[Anchor],
    t_end: float,
    bpm_hint: float,
    settings: TempoMapperBestSettings,
) -> TempoBuildResult:
    if t_end <= 0.0:
        t_end = max((a.t for a in anchors), default=0.0)

    anchors_initial = sparsify_hh_only(anchors, bpm_hint)
    guided_multipliers = metrical_candidates_guided(bpm_hint, anchors_initial, settings)
    guided_settings = copy.copy(settings)
    guided_settings.metrical_candidates = guided_multipliers

    bpm_best, phi_best, beats, debug_scores = choose_best_solution(anchors_initial, bpm_hint, t_end, guided_settings)
    anchors_used = anchors_initial
    calib_info: Dict[str, float] = {}

    if settings.enable_anchor_calibration and anchors_initial and beats.size:
        for _ in range(max(1, int(settings.calibration_passes))):
            anchors_used, offsets = calibrate_anchor_offsets(anchors_used, beats, settings)
            bpm2, phi2, beats2, debug2 = choose_best_solution(anchors_used, bpm_hint, t_end, guided_settings)
            score_current = score_solution(beats, anchors_used, bpm_best, settings)
            score_candidate = score_solution(beats2, anchors_used, bpm2, settings)
            if score_candidate <= score_current:
                bpm_best, phi_best, beats, debug_scores = bpm2, phi2, beats2, debug2
            for key, value in offsets.items():
                calib_info[f"offset_ms_{key}"] = float(value)

    bar_phase, bar0_index = choose_bar_phase_and_origin(beats, anchors_used, settings.meter_num)
    tempo_events = build_tempo_events_from_beats(beats, bar0_index, settings)

    extra_ts: List[int] = []
    bar0_tick = int(bar0_index * settings.ticks_per_beat)
    if bar0_tick not in (0,):
        extra_ts.append(bar0_tick)
    midi_bytes = write_conductor_midi(tempo_events, settings, extra_timesig_ticks=extra_ts)

    ks_med, ks_p95 = residual_report_ms(beats, anchors_used, ("kick", "snare"))
    all_med, all_p95 = residual_report_ms(beats, anchors_used, ("kick", "snare", "drums", "hh"))

    bpm_values = [60_000_000.0 / ev["us_per_beat"] for ev in tempo_events] if tempo_events else [bpm_best]
    bpm_median = float(np.median(bpm_values))

    debug = {
        "bpm_hint": float(bpm_hint),
        "bpm_best": float(bpm_best),
        "phi_best": float(phi_best),
        "bar_phase": float(bar_phase),
        "bar0_index": float(bar0_index),
        "kick_snare_median_ms": float(ks_med),
        "kick_snare_p95_ms": float(ks_p95),
        "all_median_ms": float(all_med),
        "all_p95_ms": float(all_p95),
        "hint_strength": float(hint_strength_kick(anchors_used, bpm_hint)),
        "guided_multipliers_count": float(len(guided_multipliers)),
    }
    debug.update(calib_info)
    debug.update({f"score_{k}": v for k, v in list(debug_scores.items())[:6]})

    return TempoBuildResult(
        bpm_median=bpm_median,
        beats_sec=[float(x) for x in beats.tolist()],
        bar0_index=int(bar0_index),
        tempo_events=tempo_events,
        midi_bytes=midi_bytes,
        debug=debug,
    )
