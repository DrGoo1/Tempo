from __future__ import annotations
from pathlib import Path
from typing import List, Optional

from ..util_midi_tempo import TempoMap
from ..util_midi_write import NoteEvent, CCEvent, write_midi_file
from ..maps.compile import resolve_note_for_key
from .onset_simple import simple_onset_hits
from .hihat_cc4 import estimate_hh_cc4_stub, smooth_cc


def _norm(s: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else " " for ch in s)


def _pick_component(paths: List[Path], key: str) -> Optional[Path]:
    for path in paths:
        normalized = _norm(path.name)
        if key in normalized:
            return path
    return None


def _resolve_note(compiled_map: dict, key: str) -> Optional[int]:
    return resolve_note_for_key(compiled_map, key)


def drum_components_to_mapped_midi(
    drumsep_outputs: List[Path],
    tempo_map: TempoMap,
    out_mid_path: Path,
    compiled_map: dict,
    hh_cc4_enabled: bool = True,
    midi_type: int = 1,
) -> dict:
    kick = _pick_component(drumsep_outputs, "kick")
    snare = _pick_component(drumsep_outputs, "snare")
    toms = _pick_component(drumsep_outputs, "tom")
    hh = _pick_component(drumsep_outputs, "hh") or _pick_component(drumsep_outputs, "hihat") or _pick_component(drumsep_outputs, "hi hat")
    ride = _pick_component(drumsep_outputs, "ride")
    crash = _pick_component(drumsep_outputs, "crash")
    cymb = _pick_component(drumsep_outputs, "cymbal") or _pick_component(drumsep_outputs, "cynbal")

    drum_ch = int(compiled_map.get("drum_channel", 9))
    policies = compiled_map.get("policies", {}) or {}
    default_len = float(policies.get("default_note_len_ms", 20)) / 1000.0
    cymbal_len = float(policies.get("cymbal_note_len_ms", 70)) / 1000.0

    notes: List[NoteEvent] = []
    ccs: List[CCEvent] = []

    def emit(kind_key: str, timestamp: float, velocity: int, duration: float) -> None:
        midi_note = _resolve_note(compiled_map, kind_key)
        if midi_note is None:
            return
        vel = max(1, min(127, int(velocity)))
        notes.append(NoteEvent(timestamp, duration, midi_note, vel, drum_ch, "Drums"))

    if kick:
        for hit in simple_onset_hits(kick, "kick", threshold=0.18, min_interval_ms=45):
            emit("kick_hit", hit.time_sec, hit.velocity, default_len)

    if snare:
        for hit in simple_onset_hits(snare, "snare", threshold=0.16, min_interval_ms=35):
            emit("snare_center", hit.time_sec, hit.velocity, default_len)

    if toms:
        for hit in simple_onset_hits(toms, "toms", threshold=0.14, min_interval_ms=55):
            emit("racktom_2_center", hit.time_sec, hit.velocity, default_len)

    if ride:
        for hit in simple_onset_hits(ride, "ride", threshold=0.12, min_interval_ms=60, velocity_scale=1.2):
            emit("ride_bow_tip_1", hit.time_sec, hit.velocity, cymbal_len)

    if crash or cymb:
        src = crash or cymb
        for hit in simple_onset_hits(src, "crash", threshold=0.10, min_interval_ms=90, velocity_scale=1.1):
            emit("crash_1_crash", hit.time_sec, hit.velocity, cymbal_len)

    hh_hits_times: List[float] = []
    if hh:
        hh_hits = simple_onset_hits(hh, "hh", threshold=0.10, min_interval_ms=35, velocity_scale=1.0)
        for hit in hh_hits:
            emit("hihat_closed_edge", hit.time_sec, hit.velocity, default_len)
            hh_hits_times.append(hit.time_sec)

        if hh_cc4_enabled:
            cc_spec = (compiled_map.get("cc", {}) or {}).get("hihat_openness_cc", {})
            cc_num = int(cc_spec.get("cc", 4))
            invert = bool(cc_spec.get("invert", False))
            points = smooth_cc(estimate_hh_cc4_stub(hh_hits_times))
            for point in points:
                value = int(max(0, min(127, point.value)))
                if invert:
                    value = 127 - value
                ccs.append(CCEvent(point.time_sec, cc_num, value, drum_ch, "Drums"))

    write_midi_file(out_mid_path, tempo_map, notes, ccs, add_conductor_track=True, midi_type=midi_type)

    return {
        "kick": str(kick) if kick else None,
        "snare": str(snare) if snare else None,
        "toms": str(toms) if toms else None,
        "hh": str(hh) if hh else None,
        "ride": str(ride) if ride else None,
        "crash": str(crash) if crash else None,
        "cymbals": str(cymb) if cymb else None,
        "notes": len(notes),
        "ccs": len(ccs),
        "out_mid": str(out_mid_path),
    }
