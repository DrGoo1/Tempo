from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Optional

from ..util_pitch import pitch_to_midi

REQUIRED_KEYS = [
    "kick_hit",
    "snare_center",
    "hihat_closed_tip",
]


@dataclass
class CompileResult:
    compiled: dict
    warnings: List[str]
    collisions: List[dict]


def _resolve_inherits(map_obj: dict, builtins: Dict[str, dict]) -> dict:
    inherits = map_obj.get("inherits")
    if not inherits:
        return map_obj
    base = builtins.get(inherits)
    if not base:
        return map_obj
    merged = {**base, **map_obj}
    merged["notes"] = {**base.get("notes", {}), **map_obj.get("notes", {})}
    merged["cc"] = {**base.get("cc", {}), **map_obj.get("cc", {})}
    merged["fallbacks"] = {**base.get("fallbacks", {}), **map_obj.get("fallbacks", {})}
    merged["policies"] = {**base.get("policies", {}), **map_obj.get("policies", {})}
    return merged


def compile_map(map_obj: dict, builtins: Dict[str, dict]) -> CompileResult:
    warnings: List[str] = []
    collisions: List[dict] = []

    merged = _resolve_inherits(map_obj, builtins)
    notes_in = merged.get("notes", {})
    notes_out: Dict[str, int] = {}

    for key, value in notes_in.items():
        try:
            midi = int(value) if isinstance(value, int) else pitch_to_midi(str(value))
            if midi < 0 or midi > 127:
                warnings.append(f"Key '{key}' maps to out-of-range note {midi} ({value}). Skipping.")
                continue
            notes_out[key] = midi
        except Exception as exc:
            warnings.append(f"Key '{key}' has invalid pitch '{value}': {exc}. Skipping.")

    inverse: Dict[int, List[str]] = {}
    for key, midi in notes_out.items():
        inverse.setdefault(midi, []).append(key)
    for midi, keys in inverse.items():
        if len(keys) > 1:
            collisions.append({"note": midi, "keys": keys})

    for required in REQUIRED_KEYS:
        if required not in notes_out:
            warnings.append(f"Required articulation '{required}' is not mapped.")

    cc_spec = merged.get("cc", {})
    if "hihat_openness_cc" in cc_spec:
        cc_meta = cc_spec["hihat_openness_cc"]
        cc_num = int(cc_meta.get("cc", 4))
        if cc_num < 0 or cc_num > 127:
            warnings.append("hihat_openness_cc has invalid CC number; expected 0..127.")
    else:
        warnings.append("No hihat_openness_cc defined; HH continuous control will be disabled for this map.")

    compiled = {**merged, "notes": notes_out}
    return CompileResult(compiled=compiled, warnings=warnings, collisions=collisions)


def resolve_note_for_key(compiled: dict, key: str) -> Optional[int]:
    notes = compiled.get("notes", {})
    if key in notes:
        return int(notes[key])
    fallbacks = compiled.get("fallbacks", {}).get(key, [])
    for alt in fallbacks:
        if alt in notes:
            return int(notes[alt])
    return None
