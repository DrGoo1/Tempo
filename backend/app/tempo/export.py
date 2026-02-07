from __future__ import annotations
from pathlib import Path
from typing import List, Optional
import mido

from .types import TempoMapJSON


def _first_downbeat_tick(tempo: TempoMapJSON) -> Optional[int]:
    if not tempo.downbeats_sec:
        return None
    target = float(tempo.downbeats_sec[0])
    for idx, beat_time in enumerate(tempo.beats_sec):
        if abs(float(beat_time) - target) < 1e-6:
            return int(idx * tempo.ticks_per_beat)
    return None


def write_conductor_midi(out_path: Path, tempo: TempoMapJSON) -> Path:
    mid = mido.MidiFile(type=1, ticks_per_beat=tempo.ticks_per_beat)
    track = mido.MidiTrack()
    track.append(mido.MetaMessage("track_name", name="Conductor", time=0))

    events: List[tuple[int, int, mido.MetaMessage]] = []
    for ev in tempo.tempo_events:
        events.append(
            (
                int(ev["tick"]),
                -10,
                mido.MetaMessage("set_tempo", tempo=int(ev["us_per_beat"]), time=0),
            )
        )
    ts_ticks = {0}
    downbeat_tick = _first_downbeat_tick(tempo)
    if downbeat_tick is not None:
        ts_ticks.add(downbeat_tick)
    for tick in sorted(ts_ticks):
        events.append(
            (
                tick,
                -9,
                mido.MetaMessage(
                    "time_signature",
                    numerator=int(tempo.meter_num),
                    denominator=int(tempo.meter_den),
                    clocks_per_click=24,
                    notated_32nd_notes_per_beat=8,
                    time=0,
                ),
            )
        )
    events.sort(key=lambda x: (x[0], x[1]))

    last_tick = 0
    for tick, _, msg in events:
        msg.time = max(0, tick - last_tick)
        track.append(msg)
        last_tick = tick

    mid.tracks.append(track)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    mid.save(str(out_path))
    return out_path
