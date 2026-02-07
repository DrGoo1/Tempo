from __future__ import annotations
import re

NOTE_INDEX = {
    "C": 0,
    "C#": 1,
    "DB": 1,
    "D": 2,
    "D#": 3,
    "EB": 3,
    "E": 4,
    "F": 5,
    "F#": 6,
    "GB": 6,
    "G": 7,
    "G#": 8,
    "AB": 8,
    "A": 9,
    "A#": 10,
    "BB": 10,
    "B": 11,
}

_PITCH_RE = re.compile(r"^([A-Ga-g])([#bB]?)(-?\d+)$")


def pitch_to_midi(pitch: str) -> int:
    """Convert pitch labels (e.g., C4, D#3, Eb2, A-1) into MIDI numbers."""
    s = pitch.strip().replace(" ", "")
    m = _PITCH_RE.match(s)
    if not m:
        raise ValueError(f"Invalid pitch: {pitch}")
    note = (m.group(1) + (m.group(2) or "")).upper()
    if len(note) == 2 and note[1] == "B":
        note = note[0] + "B"
    octave = int(m.group(3))
    if note not in NOTE_INDEX:
        raise ValueError(f"Invalid pitch class: {pitch}")
    midi = 12 * (octave + 1) + NOTE_INDEX[note]
    return int(midi)


def midi_to_pitch(midi: int) -> str:
    """Convert MIDI note number back into a pitch label."""
    if midi < 0 or midi > 127:
        raise ValueError("midi out of range")
    names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    octave = (midi // 12) - 1
    pc = names[midi % 12]
    return f"{pc}{octave}"
