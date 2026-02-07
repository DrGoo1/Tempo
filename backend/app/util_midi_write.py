from __future__ import annotations
from dataclasses import dataclass
from typing import List, Tuple
from pathlib import Path
import mido

from .util_midi_tempo import TempoMap, seconds_to_tick


@dataclass
class NoteEvent:
    time_sec: float
    duration_sec: float
    note: int
    velocity: int
    channel: int
    track_name: str


@dataclass
class CCEvent:
    time_sec: float
    cc: int
    value: int
    channel: int
    track_name: str


def _build_conductor_events(tempo_map: TempoMap) -> List[Tuple[int, mido.MetaMessage]]:
    events: List[Tuple[int, mido.MetaMessage]] = []
    for tp in tempo_map.tempos:
        events.append((tp.tick, mido.MetaMessage("set_tempo", tempo=tp.us_per_beat, time=0)))
    for ts in tempo_map.timesigs:
        events.append(
            (
                ts.tick,
                mido.MetaMessage(
                    "time_signature",
                    numerator=ts.numerator,
                    denominator=ts.denominator,
                    clocks_per_click=24,
                    notated_32nd_notes_per_beat=8,
                    time=0,
                ),
            )
        )
    events.sort(key=lambda x: x[0])
    return events


def _collect_track_events(
    track_name: str,
    notes: List[NoteEvent],
    ccs: List[CCEvent],
    tempo_map: TempoMap,
) -> List[Tuple[int, int, mido.Message]]:
    events: List[Tuple[int, int, mido.Message]] = []
    for note in notes:
        if note.track_name != track_name:
            continue
        on_tick = seconds_to_tick(note.time_sec, tempo_map)
        off_tick = seconds_to_tick(note.time_sec + max(0.0, note.duration_sec), tempo_map)
        velocity = int(max(1, min(127, note.velocity)))
        events.append((on_tick, 0, mido.Message("note_on", note=note.note, velocity=velocity, channel=note.channel, time=0)))
        events.append((off_tick, 2, mido.Message("note_off", note=note.note, velocity=0, channel=note.channel, time=0)))
    for cc in ccs:
        if cc.track_name != track_name:
            continue
        tick = seconds_to_tick(cc.time_sec, tempo_map)
        value = int(max(0, min(127, cc.value)))
        events.append((tick, 1, mido.Message("control_change", control=cc.cc, value=value, channel=cc.channel, time=0)))
    events.sort(key=lambda x: (x[0], x[1]))
    return events


def write_midi_file(
    out_path: Path,
    tempo_map: TempoMap,
    notes: List[NoteEvent],
    ccs: List[CCEvent],
    add_conductor_track: bool = True,
    midi_type: int = 1,
) -> None:
    if midi_type not in (0, 1):
        raise ValueError("midi_type must be 0 or 1")

    mid = mido.MidiFile(type=midi_type, ticks_per_beat=tempo_map.ticks_per_beat)
    conductor_events = _build_conductor_events(tempo_map) if add_conductor_track else []
    track_names = sorted({n.track_name for n in notes} | {c.track_name for c in ccs})

    if midi_type == 1:
        if add_conductor_track:
            t0 = mido.MidiTrack()
            t0.append(mido.MetaMessage("track_name", name="Conductor", time=0))
            last_tick = 0
            for tick, msg in conductor_events:
                t0.append(msg.copy(time=max(0, tick - last_tick)))
                last_tick = tick
            mid.tracks.append(t0)

        for name in track_names:
            tr = mido.MidiTrack()
            tr.append(mido.MetaMessage("track_name", name=name, time=0))
            events = _collect_track_events(name, notes, ccs, tempo_map)
            last_tick = 0
            for tick, _, msg in events:
                tr.append(msg.copy(time=max(0, tick - last_tick)))
                last_tick = tick
            mid.tracks.append(tr)
    else:
        merged = mido.MidiTrack()
        merged.append(mido.MetaMessage("track_name", name="Merged", time=0))

        combined: List[Tuple[int, int, mido.Message]] = []
        if add_conductor_track:
            for tick, msg in conductor_events:
                combined.append((tick, -5, msg.copy(time=0)))

        for name in track_names:
            events = _collect_track_events(name, notes, ccs, tempo_map)
            if events:
                first_tick = events[0][0]
                combined.append((first_tick, -2, mido.MetaMessage("text", text=f"Track: {name}", time=0)))
            combined.extend(events)

        combined.sort(key=lambda x: (x[0], x[1]))
        last_tick = 0
        for tick, _, msg in combined:
            merged.append(msg.copy(time=max(0, tick - last_tick)))
            last_tick = tick
        mid.tracks.append(merged)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    mid.save(str(out_path))
