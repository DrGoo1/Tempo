from __future__ import annotations
from pathlib import Path
from typing import Any, Dict, List, Optional
import httpx

from ..settings import settings
from ..log import get_logger

log = get_logger("mvsep.client")


def _raise_with_context(resp: httpx.Response) -> None:
	try:
		resp.raise_for_status()
	except httpx.HTTPStatusError as exc:
		body_preview = (resp.text or "").strip()
		if len(body_preview) > 400:
			body_preview = body_preview[:400] + "…"
		log.error(
			"MVSEP API %s %s failed (%s): %s",
			resp.request.method if resp.request else "?",
			resp.request.url if resp.request else "?",
			resp.status_code,
			body_preview or "<empty response>",
		)
		raise


async def get_algorithms(api_token: str) -> List[dict]:
	url = settings.mvsep_base_url + settings.mvsep_algorithms_path
	async with httpx.AsyncClient(timeout=60) as client:
		r = await client.get(url, params={"api_token": api_token})
		_raise_with_context(r)
		data = r.json()
		return data if isinstance(data, list) else data.get("data", data)


async def create_separation(
	api_token: str,
	sep_type: int,
	audio_path: Path,
	output_format: str = "wav",
	add_opt1: Optional[int] = None,
	add_opt2: Optional[int] = None,
	add_opt3: Optional[int] = None,
) -> str:
	url = settings.mvsep_base_url + settings.mvsep_create_path
	files = {"audiofile": (audio_path.name, audio_path.read_bytes(), "application/octet-stream")}
	data: Dict[str, str] = {
		"api_token": api_token,
		"sep_type": str(sep_type),
	}

	fmt_clean = (output_format or "").strip().lower()
	if fmt_clean:
		if fmt_clean.isdigit():
			data["output_format"] = fmt_clean
		else:
			mapped = {"wav": "0"}.get(fmt_clean)
			if mapped is not None:
				data["output_format"] = mapped
			else:
				log.warning("Unknown MVSEP output format '%s'; falling back to default", fmt_clean)
	if add_opt1 is not None:
		data["add_opt1"] = str(add_opt1)
	if add_opt2 is not None:
		data["add_opt2"] = str(add_opt2)
	if add_opt3 is not None:
		data["add_opt3"] = str(add_opt3)

	log.debug(
		"create_separation payload sep_type=%s format=%s opts=%s",
		data.get("sep_type"),
		data.get("output_format", "default"),
		{k: v for k, v in data.items() if k.startswith("add_")},
	)

	async with httpx.AsyncClient(timeout=300) as client:
		r = await client.post(url, data=data, files=files)
		_raise_with_context(r)
		js = r.json()
		h = js.get("hash") or js.get("data", {}).get("hash")
		if not h:
			raise RuntimeError(f"Unexpected MVSEP create response: {js}")
		return h


async def get_status(api_token: str, hash: str) -> dict:
	url = settings.mvsep_base_url + settings.mvsep_get_path
	async with httpx.AsyncClient(timeout=60) as client:
		r = await client.get(url, params={"api_token": api_token, "hash": hash})
		_raise_with_context(r)
		return r.json()
