from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Callable, List

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.tempo.types import Anchor, TempoBuildSettings
from app.tempo.fast_engine import _estimate_tempo_bpm_from_anchors

FIXTURE_DIR = Path(__file__).parent / "data"


def _load_anchor_fixture(track: str) -> List[Anchor]:
    payload = json.loads((FIXTURE_DIR / f"{track}_anchors.json").read_text())
    return [
        Anchor(t=float(entry["t"]), strength=float(entry["strength"]), source=str(entry["source"]))
        for entry in payload
    ]


@pytest.fixture
def load_anchor_fixture() -> Callable[[str], List[Anchor]]:
    def _loader(track: str) -> List[Anchor]:
        return _load_anchor_fixture(track)

    return _loader


@pytest.fixture
def load_t_end(load_anchor_fixture: Callable[[str], List[Anchor]]) -> Callable[[str], float]:
    def _loader(track: str) -> float:
        anchors = load_anchor_fixture(track)
        if not anchors:
            return 0.0
        return float(anchors[-1].t + 4.0)

    return _loader


@pytest.fixture
def load_bpm_hint() -> Callable[[str], float]:
    def _loader(track: str) -> float:
        anchors = _load_anchor_fixture(track)
        settings = TempoBuildSettings(tempo_mode="fast")
        bpm, _source, _support = _estimate_tempo_bpm_from_anchors(anchors, settings)
        return float(bpm)

    return _loader
