from __future__ import annotations
from pathlib import Path
from typing import List, Optional


def _norm(s: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else " " for ch in s)


def pick_drums_stem_from_outputs(paths: List[Path]) -> Optional[Path]:
    for p in paths:
        n = _norm(p.name)
        if "drum" in n:
            return p
    if not paths:
        return None
    return max(paths, key=lambda x: x.stat().st_size)
