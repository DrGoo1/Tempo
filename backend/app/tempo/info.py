from __future__ import annotations
from pathlib import Path
from typing import Any, Dict
import mido


def midi_conductor_summary(midi_path: Path) -> Dict[str, Any]:
    mid = mido.MidiFile(str(midi_path))
    summary = {
        "ticks_per_beat": int(mid.ticks_per_beat),
        "tracks": int(len(mid.tracks)),
        "tempo_events": 0,
        "time_signatures": 0,
        "type": int(mid.type),
        "length_sec": float(mid.length),
    }

    for track in mid.tracks:
        abs_tick = 0
        for msg in track:
            abs_tick += msg.time
            if msg.type == "set_tempo":
                summary["tempo_events"] += 1
            elif msg.type == "time_signature":
                summary["time_signatures"] += 1

    return summary
