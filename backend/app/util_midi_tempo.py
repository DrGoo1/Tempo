from __future__ import annotations
from dataclasses import dataclass
from typing import List, Tuple, Optional
import mido


@dataclass
class TempoPoint:
    tick: int
    us_per_beat: int


@dataclass
class TimeSigPoint:
    tick: int
    numerator: int
    denominator: int


@dataclass
class TempoMap:
    ticks_per_beat: int
    tempos: List[TempoPoint]
    timesigs: List[TimeSigPoint]


def parse_tempo_map(mid_path: str) -> TempoMap:
    mid = mido.MidiFile(mid_path)
    tpb = mid.ticks_per_beat
    tempos: List[TempoPoint] = []
    timesigs: List[TimeSigPoint] = []

    abs_tick = 0
    # Find tempo/time sig in all tracks (often track 0)
    for track in mid.tracks:
        abs_tick = 0
        for msg in track:
            abs_tick += msg.time
            if msg.type == "set_tempo":
                tempos.append(TempoPoint(tick=abs_tick, us_per_beat=msg.tempo))
            elif msg.type == "time_signature":
                timesigs.append(TimeSigPoint(tick=abs_tick, numerator=msg.numerator, denominator=msg.denominator))

    # Defaults if missing
    if not tempos:
        tempos = [TempoPoint(tick=0, us_per_beat=mido.bpm2tempo(120))]
    if not timesigs:
        timesigs = [TimeSigPoint(tick=0, numerator=4, denominator=4)]

    # Sort and de-dup by tick (keep last at same tick)
    def dedup(points, key=lambda p: p.tick):
        out = {}
        for p in points:
            out[key(p)] = p
        return [out[k] for k in sorted(out.keys())]

    tempos = dedup(tempos)
    timesigs = dedup(timesigs)

    return TempoMap(ticks_per_beat=tpb, tempos=tempos, timesigs=timesigs)


def tick_to_seconds(tick: int, tempo_map: TempoMap) -> float:
    # Integrate piecewise tempo segments
    tempos = tempo_map.tempos
    tpb = tempo_map.ticks_per_beat
    sec = 0.0
    for i, tp in enumerate(tempos):
        start_tick = tp.tick
        end_tick = tempos[i + 1].tick if i + 1 < len(tempos) else tick
        if tick <= start_tick:
            break
        seg_end = min(tick, end_tick)
        dticks = max(0, seg_end - start_tick)
        sec += (dticks / tpb) * (tp.us_per_beat / 1_000_000.0)
        if tick < end_tick:
            break
    return sec


def seconds_to_tick(t: float, tempo_map: TempoMap) -> int:
    # Invert by walking segments in seconds
    tempos = tempo_map.tempos
    tpb = tempo_map.ticks_per_beat
    remaining = float(t)

    for i, tp in enumerate(tempos):
        start_tick = tp.tick
        uspb = tp.us_per_beat

        next_tick = tempos[i + 1].tick if i + 1 < len(tempos) else None
        if next_tick is None:
            # All remaining time in this segment
            dticks = int(round((remaining * 1_000_000.0 / uspb) * tpb))
            return start_tick + dticks

        seg_ticks = next_tick - start_tick
        seg_sec = (seg_ticks / tpb) * (uspb / 1_000_000.0)

        if remaining <= seg_sec:
            dticks = int(round((remaining / seg_sec) * seg_ticks)) if seg_sec > 0 else 0
            return start_tick + dticks

        remaining -= seg_sec

    # Fallback
    return int(round(t * 120.0 * tempo_map.ticks_per_beat / 60.0))
