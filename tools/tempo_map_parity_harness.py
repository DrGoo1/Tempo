from __future__ import annotations

import argparse
import struct
from pathlib import Path
from typing import List, Sequence, Tuple

import numpy as np


def _read_vlq(buf: bytes, idx: int) -> Tuple[int, int]:
    value = 0
    while True:
        byte = buf[idx]
        idx += 1
        value = (value << 7) | (byte & 0x7F)
        if (byte & 0x80) == 0:
            break
    return value, idx


def _parse_tracks(buf: bytes) -> Tuple[int, List[Tuple[bytes, int]]]:
    idx = 0
    if buf[idx : idx + 4] != b"MThd":
        raise ValueError("Missing MIDI header chunk")
    idx += 4
    header_len = struct.unpack(">I", buf[idx : idx + 4])[0]
    idx += 4
    fmt, n_tracks, division = struct.unpack(">HHH", buf[idx : idx + 6])
    idx += header_len
    tracks: List[Tuple[bytes, int]] = []
    for _ in range(n_tracks):
        if buf[idx : idx + 4] != b"MTrk":
            raise ValueError("Missing track chunk header")
        idx += 4
        trk_len = struct.unpack(">I", buf[idx : idx + 4])[0]
        idx += 4
        tracks.append((buf[idx : idx + trk_len], 0))
        idx += trk_len
    return division, tracks


def _parse_track_events(track: bytes) -> Tuple[List[Tuple[str, int, object]], int]:
    events: List[Tuple[str, int, object]] = []
    idx = 0
    tick = 0
    running = None
    last_tick = 0
    while idx < len(track):
        delta, idx = _read_vlq(track, idx)
        tick += delta
        status = track[idx]
        if status < 0x80:
            status = running
        else:
            idx += 1
            running = status
        if status == 0xFF:
            meta_type = track[idx]
            idx += 1
            length, idx = _read_vlq(track, idx)
            data = track[idx : idx + length]
            idx += length
            if meta_type == 0x51 and length == 3:
                us = data[0] << 16 | data[1] << 8 | data[2]
                events.append(("tempo", tick, us))
            elif meta_type == 0x58 and length == 4:
                nn = data[0]
                dd = 2 ** data[1]
                events.append(("timesig", tick, (nn, dd)))
            elif meta_type == 0x2F:
                last_tick = tick
                break
        elif status in (0xF0, 0xF7):
            length, idx = _read_vlq(track, idx)
            idx += length
        else:
            msg_type = status & 0xF0
            idx += 1 if msg_type in (0xC0, 0xD0) else 2
        last_tick = tick
    return events, last_tick


def _collect_tempo_events(buf: bytes) -> Tuple[int, List[Tuple[str, int, object]], int]:
    tpq, tracks = _parse_tracks(buf)
    events: List[Tuple[str, int, object]] = []
    max_tick = 0
    for track_bytes, _ in tracks:
        ev, last_tick = _parse_track_events(track_bytes)
        events.extend(ev)
        max_tick = max(max_tick, last_tick)
    return tpq, events, max_tick


def _build_segments(
    tempo_events: Sequence[Tuple[str, int, int]],
    tpq: int,
    max_tick: int,
) -> List[Tuple[int, int, float, int]]:
    events = [("tempo", 0, 500000)] if not tempo_events else sorted(tempo_events, key=lambda e: e[1])
    if events and events[0][1] != 0:
        events.insert(0, ("tempo", 0, events[0][2]))
    segments: List[Tuple[int, int, float, int]] = []
    seconds = 0.0
    for i, (_, tick, us) in enumerate(events):
        next_tick = events[i + 1][1] if i + 1 < len(events) else max_tick
        segments.append((tick, next_tick, seconds, int(us)))
        seconds += ((next_tick - tick) / tpq) * (us / 1_000_000.0)
    return segments


def _tick_to_seconds(tick: int, segments: Sequence[Tuple[int, int, float, int]], tpq: int) -> float:
    for start_tick, end_tick, start_sec, us in segments:
        if tick <= end_tick:
            delta = max(0, tick - start_tick)
            return start_sec + (delta / tpq) * (us / 1_000_000.0)
    start_tick, _, start_sec, us = segments[-1]
    delta = max(0, tick - start_tick)
    return start_sec + (delta / tpq) * (us / 1_000_000.0)


def _expand_beats(buf: bytes) -> Tuple[int, np.ndarray, np.ndarray]:
    tpq, events, max_tick = _collect_tempo_events(buf)
    tempo_events = [(typ, tick, payload) for typ, tick, payload in events if typ == "tempo"]
    segments = _build_segments(tempo_events, tpq, max_tick or tpq * 4)
    beat_ticks = np.arange(0, max_tick + tpq, tpq, dtype=np.int64)
    beat_secs = np.array([_tick_to_seconds(int(tick), segments, tpq) for tick in beat_ticks], dtype=np.float64)
    return tpq, beat_ticks, beat_secs


def _best_offset(a: np.ndarray, b: np.ndarray) -> float:
    count = min(len(a), len(b))
    if count < 8:
        return 0.0
    diff = a[:count] - b[:count]
    return float(np.median(diff))


def _compare(ratio: float, ref: np.ndarray, cand: np.ndarray) -> Tuple[float, float, float, int]:
    idx = (np.arange(len(ref)) * ratio).astype(np.int64)
    idx = idx[idx < len(cand)]
    if idx.size == 0:
        return float("inf"), float("inf"), float("inf"), 0
    r = ref[: idx.size]
    c = cand[idx]
    offset = _best_offset(r, c)
    errors = (r - (c + offset)) * 1000.0
    med = float(np.median(np.abs(errors)))
    p95 = float(np.percentile(np.abs(errors), 95))
    rmse = float(np.sqrt(np.mean(errors**2)))
    return med, p95, rmse, int(idx.size)


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare tempo maps against a LUNA reference")
    parser.add_argument("--luna", required=True, type=Path, help="Path to the reference LUNA tempo MIDI")
    parser.add_argument("--engine", required=True, type=Path, help="Path to the engine tempo MIDI to evaluate")
    args = parser.parse_args()

    luna_buf = args.luna.read_bytes()
    engine_buf = args.engine.read_bytes()
    _, _, luna_beats = _expand_beats(luna_buf)
    _, _, engine_beats = _expand_beats(engine_buf)

    ratios = [0.5, 1.0, 2.0]
    rows = []
    for ratio in ratios:
        med, p95, rmse, n = _compare(ratio, luna_beats, engine_beats)
        rows.append((ratio, med, p95, rmse, n))

    header = " ratio  | median(ms) |  p95(ms)  |  rmse(ms) | beats"
    print(header)
    print("-" * len(header))
    for ratio, med, p95, rmse, n in rows:
        print(f" {ratio:5.2f} | {med:10.2f} | {p95:9.2f} | {rmse:9.2f} | {n:5d}")


if __name__ == "__main__":
    main()
