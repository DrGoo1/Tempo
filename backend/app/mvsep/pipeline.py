from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Dict, Any
import re
import time
import httpx

from ..settings import settings
from ..log import get_logger
from .client import get_algorithms, create_separation, get_status

log = get_logger("mvsep.pipeline")


@dataclass
class MVSEPQualityPreset:
    name: str
    add_opt1: int

    @staticmethod
    def from_string(s: str) -> "MVSEPQualityPreset":
        s = (s or "").strip().lower()
        if s == "fast":
            return MVSEPQualityPreset("fast", 0)
        if s == "balanced":
            return MVSEPQualityPreset("balanced", 3)
        if s == "max":
            return MVSEPQualityPreset("max", 5)
        return MVSEPQualityPreset("best", 7)


def _extract_algorithms(raw: Any) -> List[dict]:
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        return raw.get("data", raw.get("algorithms", [])) or []
    return []


def _to_sep_type(candidate: dict) -> Optional[int]:
    for key in ("sep_type", "id", "algorithm_id", "order_id"):
        if key not in candidate:
            continue
        value = candidate.get(key)
        if value is None:
            continue
        try:
            return int(value)
        except (TypeError, ValueError):
            continue
    return None


def mvsep_pick_ensemble_id(algos: List[dict]) -> Optional[int]:
    for a in algos:
        sep_type = _to_sep_type(a)
        if sep_type == 30:
            return 30
    for a in algos:
        sep_type = _to_sep_type(a)
        name = str(a.get("name") or "").lower()
        if sep_type is not None and "ensem" in name:
            return sep_type
    return None


def mvsep_pick_drumsep_id(algos: List[dict]) -> Optional[int]:
    for a in algos:
        sep_type = _to_sep_type(a)
        name = str(a.get("name") or "").lower()
        if sep_type is not None and (name.startswith("drumsep") or "drumsep" in name):
            return sep_type
    return None


async def mvsep_get_algorithms(api_token: str) -> List[dict]:
    raw = await get_algorithms(api_token)
    return _extract_algorithms(raw)


async def mvsep_create_job(
    api_token: str,
    sep_type: int,
    audio_path: Path,
    output_format: str = "wav",
    add_opt1: Optional[int] = None,
    add_opt2: Optional[int] = None,
    add_opt3: Optional[int] = None,
) -> str:
    log.info(
        "mvsep_create_job sep_type=%s format=%s add_opt1=%s add_opt2=%s add_opt3=%s file=%s",
        sep_type,
        output_format,
        add_opt1,
        add_opt2,
        add_opt3,
        audio_path.name,
    )
    return await create_separation(
        api_token=api_token,
        sep_type=sep_type,
        audio_path=audio_path,
        output_format=output_format,
        add_opt1=add_opt1,
        add_opt2=add_opt2,
        add_opt3=add_opt3,
    )


async def mvsep_get_status(api_token: str, hash: str) -> dict:
    return await get_status(api_token, hash)


async def mvsep_download_outputs(api_token: str, hash: str) -> List[Path]:
    """
    Downloads output files referenced in MVSEP /get response into local cache:
        ~/.cache/umbo-gumbo-track-scribe/mvsep/<hash>/
    Returns list of Paths.
    """

    js = await mvsep_get_status(api_token, hash)
    status = (js.get("status") or "").lower()
    if status != "done":
        raise RuntimeError(f"Cannot download outputs; status={status}")

    outputs = []
    cand = (
        js.get("outputs")
        or js.get("data", {}).get("outputs")
        or js.get("files")
        or js.get("data", {}).get("files")
        or []
    )
    if isinstance(cand, dict):
        cand = [{"name": k, "url": v} for k, v in cand.items()]
    if not isinstance(cand, list):
        cand = []

    cache_dir = settings.cache_dir / "mvsep" / hash
    cache_dir.mkdir(parents=True, exist_ok=True)

    async with httpx.AsyncClient(timeout=300) as client:
        for item in cand:
            url = item.get("url") or item.get("download_url") or item.get("link")
            name = item.get("name") or (Path(url).name if url else None)
            if not url or not name:
                continue
            out_path = cache_dir / name
            if out_path.exists() and out_path.stat().st_size > 0:
                outputs.append(out_path)
                continue
            r = await client.get(url)
            r.raise_for_status()
            out_path.write_bytes(r.content)
            outputs.append(out_path)

    return outputs
