from __future__ import annotations
from pathlib import Path
import json
from typing import Dict, List

from ..settings import settings

BUILTIN_DIR = Path(__file__).resolve().parent / "builtin"
USER_DIR = settings.cache_dir / "maps"
USER_DIR.mkdir(parents=True, exist_ok=True)


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def list_maps() -> List[dict]:
    out: List[dict] = []
    for path in sorted(BUILTIN_DIR.glob("*.json")):
        js = _read_json(path)
        out.append(
            {
                "id": f"builtin:{path.stem}",
                "name": js.get("name", path.stem),
                "vendor": js.get("vendor", "builtin"),
                "version": js.get("version", 1),
                "scope": "builtin",
            }
        )
    for path in sorted(USER_DIR.glob("*.json")):
        js = _read_json(path)
        out.append(
            {
                "id": f"user:{path.stem}",
                "name": js.get("name", path.stem),
                "vendor": js.get("vendor", "user"),
                "version": js.get("version", 1),
                "scope": "user",
            }
        )
    return out


def load_map(map_id: str) -> dict:
    scope, name = map_id.split(":", 1) if ":" in map_id else ("builtin", map_id)
    if scope == "builtin":
        path = BUILTIN_DIR / f"{name}.json"
    elif scope == "user":
        path = USER_DIR / f"{name}.json"
    else:
        raise FileNotFoundError("unknown scope")
    if not path.exists():
        raise FileNotFoundError(f"map not found: {map_id}")
    return _read_json(path)


def _sanitize_name(name: str) -> str:
    safe = "".join(ch.lower() if ch.isalnum() else "_" for ch in name).strip("_")
    return safe or "custom_map"


def save_user_map(name: str, data: dict) -> str:
    filename = _sanitize_name(name)
    path = USER_DIR / f"{filename}.json"
    _write_json(path, data)
    return f"user:{filename}"


def delete_user_map(map_id: str) -> None:
    scope, name = map_id.split(":", 1) if ":" in map_id else ("user", map_id)
    if scope != "user":
        raise ValueError("can only delete user maps")
    path = USER_DIR / f"{name}.json"
    if path.exists():
        path.unlink()
