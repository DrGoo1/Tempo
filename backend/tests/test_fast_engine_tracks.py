from __future__ import annotations

from statistics import median
from pathlib import Path
import sys

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.tempo.fast_engine import build_fast_tempo
from app.tempo.types import TempoBuildSettings

TPB = 9600


def _median_bpm_from_tempo_events(tempo_events: list[dict]) -> float:
    if not tempo_events:
        return 0.0
    bpms = [60_000_000.0 / max(1, ev["us_per_beat"]) for ev in tempo_events]
    return float(median(bpms))


@pytest.mark.parametrize(
    ("track", "expected_range"),
    (
        ("delta_dawn", (75.0, 85.0)),
        ("superstar", (110.0, 140.0)),
    ),
)
def test_fast_engine_prefers_correct_metrical_level(
    track: str,
    expected_range: tuple[float, float],
    load_anchor_fixture,
    load_t_end,
) -> None:
    anchors = load_anchor_fixture(track)
    assert anchors, f"{track} fixture must not be empty"
    settings = TempoBuildSettings(tempo_mode="fast", meter_num=4, meter_den=4)
    result = build_fast_tempo(anchors, TPB, settings, load_t_end(track))
    bpm = _median_bpm_from_tempo_events(result.tempo_map.tempo_events)
    lo, hi = expected_range
    assert lo <= bpm <= hi, f"{track}: expected BPM in {lo}-{hi}, got {bpm:.2f}"
