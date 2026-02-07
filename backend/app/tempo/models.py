from __future__ import annotations
from pathlib import Path

from ..settings import settings

MODEL_DIR = settings.cache_dir / "models" / "tempo_best"
MODEL_DIR.mkdir(parents=True, exist_ok=True)


def best_pack_installed() -> bool:
    return (MODEL_DIR / "manifest.json").exists()


def best_pack_status() -> dict:
    return {
        "best_pack_installed": best_pack_installed(),
        "model_dir": str(MODEL_DIR),
    }


def install_best_pack_dummy() -> dict:
    (MODEL_DIR / "manifest.json").write_text(
        '{"pack":"tempo_best","version":"0.1","note":"dummy"}',
        encoding="utf-8",
    )
    return best_pack_status()


def remove_best_pack() -> dict:
    mf = MODEL_DIR / "manifest.json"
    if mf.exists():
        mf.unlink()
    return best_pack_status()
