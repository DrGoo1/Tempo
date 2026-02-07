from __future__ import annotations
import asyncio
import json
import tempfile
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .settings import settings, persist_mvsep_api_token
from .log import get_logger
from .util_audio import audio_stats
from .util_midi_tempo import parse_tempo_map
from .mvsep.pipeline import (
    mvsep_get_algorithms,
    mvsep_create_job,
    mvsep_get_status,
    mvsep_download_outputs,
    mvsep_pick_ensemble_id,
    mvsep_pick_drumsep_id,
    MVSEPQualityPreset,
)
from .mvsep.routing import pick_drums_stem_from_outputs
from .drums.component_to_midi import drum_components_to_mapped_midi
from .maps.store import list_maps, load_map, save_user_map, delete_user_map
from .maps.compile import compile_map
from .tempo.types import TempoBuildSettings
from .tempo.service import build_tempo_from_drums
from .tempo.export import write_conductor_midi
from .tempo.models import best_pack_status, install_best_pack_dummy, remove_best_pack
from .tempo.info import midi_conductor_summary

log = get_logger("app")


def resolve_mvsep_token(raw_token: Optional[str]) -> str:
    token = (raw_token or "").strip() or (settings.mvsep_api_token or "")
    if not token:
        raise HTTPException(400, "MVSEP API token missing. Add it via scripts/set_mvsep_token.py or provide it in the request.")
    return token


async def wait_for_mvsep_completion(api_token: str, job_hash: str, label: str, poll_interval: float = 5.0, timeout: float = 900.0) -> dict:
    deadline = time.monotonic() + timeout
    while True:
        status = await mvsep_get_status(api_token, job_hash)
        state = str(status.get("status") or "").lower()
        if state in {"done", "failed"}:
            return status
        if time.monotonic() >= deadline:
            raise HTTPException(504, f"MVSEP {label} timed out after {int(timeout)} seconds")
        log.debug("Waiting for %s job %s (status=%s)", label, job_hash, state)
        await asyncio.sleep(poll_interval)


app = FastAPI(title="Umbo Gumbo Track Scribe API", version="0.7.1")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"ok": True, "version": "0.7.1"}


@app.get("/settings/bootstrap")
def settings_bootstrap():
    return {"mvsep_api_token": settings.mvsep_api_token}


@app.post("/settings/token")
def settings_save_token(api_token: str = Form(...)):
    token = (api_token or "").strip()
    if not token:
        raise HTTPException(400, "MVSEP API token missing")
    persist_mvsep_api_token(token)
    settings.mvsep_api_token = token
    return {"mvsep_api_token": token}


@app.post("/analyze")
async def analyze(audio: UploadFile = File(...)):
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / audio.filename
        p.write_bytes(await audio.read())
        return {"filename": audio.filename, "stats": audio_stats(p)}


@app.post("/mvsep/algorithms")
async def mvsep_algorithms(api_token: Optional[str] = Form(None)):
    token = resolve_mvsep_token(api_token)
    algos = await mvsep_get_algorithms(token)
    return {"algorithms": algos}


@app.post("/mvsep/create")
async def mvsep_create(
    api_token: Optional[str] = Form(None),
    sep_type: int = Form(...),
    output_format: str = Form("wav"),
    add_opt1: Optional[int] = Form(None),
    add_opt2: Optional[int] = Form(None),
    add_opt3: Optional[int] = Form(None),
    audio: UploadFile = File(...),
):
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / audio.filename
        p.write_bytes(await audio.read())
        token = resolve_mvsep_token(api_token)
        h = await mvsep_create_job(
            api_token=token,
            sep_type=sep_type,
            audio_path=p,
            output_format=output_format,
            add_opt1=add_opt1,
            add_opt2=add_opt2,
            add_opt3=add_opt3,
        )
        return {"hash": h}


@app.get("/mvsep/status")
async def mvsep_status(api_token: Optional[str] = None, hash: str = ""):
    token = resolve_mvsep_token(api_token)
    if not hash:
        raise HTTPException(400, "hash is required")
    return await mvsep_get_status(token, hash)


@app.post("/mvsep/download")
async def mvsep_download(api_token: Optional[str] = Form(None), hash: str = Form(...)):
    token = resolve_mvsep_token(api_token)
    out = await mvsep_download_outputs(token, hash)
    return {"hash": hash, "outputs": out}


@app.get("/models/status")
def models_status():
    return best_pack_status()


@app.post("/models/install_tempo_best")
def models_install_tempo_best():
    return install_best_pack_dummy()


@app.post("/models/remove_tempo_best")
def models_remove_tempo_best():
    return remove_best_pack()


@app.post("/tempo/build")
async def tempo_build(
    tempo_mode: str = Form("auto"),
    auto_strategy: str = Form("fast_first"),
    auto_escalate: int = Form(1),
    meter_mode: str = Form("auto"),
    meter_num: int = Form(4),
    meter_den: int = Form(4),
    tempo_min_bpm: float = Form(40.0),
    tempo_max_bpm: float = Form(220.0),
    smoothing: str = Form("med"),
    event_density: str = Form("every_4_bars"),
    max_bpm_per_sec: float = Form(8.0),
    audio: UploadFile = File(...),
):
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / audio.filename
        p.write_bytes(await audio.read())

        settings_t = TempoBuildSettings(
            tempo_mode=tempo_mode,
            auto_strategy=auto_strategy,
            auto_escalate=bool(auto_escalate),
            meter_mode=meter_mode,
            meter_num=int(meter_num),
            meter_den=int(meter_den),
            tempo_min_bpm=float(tempo_min_bpm),
            tempo_max_bpm=float(tempo_max_bpm),
            smoothing=smoothing,
            event_density=event_density,
            max_bpm_per_sec=float(max_bpm_per_sec),
        )

        res = build_tempo_from_drums(
            settings=settings_t,
            ticks_per_beat=9600,
            kick=None,
            snare=None,
            hh=None,
            drums=None,
            mix=p,
        )

        out_mid = settings.cache_dir / "exports" / f"{p.stem}-tempo.mid"
        write_conductor_midi(out_mid, res.tempo_map)

        return {
            "engine_used": res.engine_used,
            "tempo_map": res.tempo_map.__dict__,
            "confidence": res.confidence.__dict__,
            "tempo_midi_path": str(out_mid),
            "tempo_info": midi_conductor_summary(out_mid),
        }


@app.get("/tempo/info")
def tempo_info(path: str):
    p = Path(path).expanduser()
    if not p.exists():
        raise HTTPException(404, "tempo midi not found")
    return {"info": midi_conductor_summary(p)}


@app.post("/pipeline/stereo_to_sd3")
async def pipeline_stereo_to_sd3(
    api_token: Optional[str] = Form(None),
    tempo_midi: Optional[UploadFile] = File(None),
    audio: UploadFile = File(...),
    tempo_mode: str = Form("auto"),
    auto_strategy: str = Form("fast_first"),
    auto_escalate: int = Form(1),
    drumsep_quality: str = Form("best"),  # fast|balanced|best|max
    target_map_id: str = Form("builtin:sd3_default"),
    midi_type: str = Form("type1"),
):
    token = resolve_mvsep_token(api_token)
    log.info(
        "pipeline_stereo_to_sd3 start (tempo_mode=%s, target_map_id=%s, midi_type=%s)",
        tempo_mode,
        target_map_id,
        midi_type,
    )

    try:
        algos = await mvsep_get_algorithms(token)
        ensemble_id = mvsep_pick_ensemble_id(algos)
        drumsep_id = mvsep_pick_drumsep_id(algos)

        if ensemble_id is None:
            raise HTTPException(400, "Could not find Ensemble algorithm in MVSEP list.")
        if drumsep_id is None:
            raise HTTPException(400, "Could not find DrumSep algorithm in MVSEP list.")

        preset = MVSEPQualityPreset.from_string(drumsep_quality)

        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            audio_path = td / audio.filename
            audio_path.write_bytes(await audio.read())

            tempo_path = None
            if tempo_midi is not None:
                tempo_path = td / tempo_midi.filename
                tempo_path.write_bytes(await tempo_midi.read())

            ensemble_hash = await mvsep_create_job(
                api_token=token,
                sep_type=ensemble_id,
                audio_path=audio_path,
                output_format="wav",
            )

            status = await wait_for_mvsep_completion(token, ensemble_hash, "Ensemble")
            if status.get("status") == "failed":
                raise HTTPException(500, f"MVSEP Ensemble failed: {status}")

            ensemble_outputs = await mvsep_download_outputs(token, ensemble_hash)

            drums_path = pick_drums_stem_from_outputs(ensemble_outputs)
            if drums_path is None:
                raise HTTPException(400, "Could not identify drums stem from MVSEP Ensemble outputs.")

            drumsep_hash = await mvsep_create_job(
                api_token=token,
                sep_type=drumsep_id,
                audio_path=drums_path,
                output_format="wav",
                add_opt1=preset.add_opt1,
                add_opt2=1,
            )

            status = await wait_for_mvsep_completion(token, drumsep_hash, "DrumSep")
            if status.get("status") == "failed":
                raise HTTPException(500, f"MVSEP DrumSep failed: {status}")

            drumsep_outputs = await mvsep_download_outputs(token, drumsep_hash)

            def _to_bool(val: Optional[object]) -> bool:
                if isinstance(val, bool):
                    return val
                if isinstance(val, int):
                    return val != 0
                text = str(val).strip().lower() if val is not None else ""
                return text not in {"0", "false", "no", "off", ""}

            tempo_mid_path: Optional[Path] = None
            tempo_res = None
            if tempo_path is None:
                def pick(keywords: list[str]) -> Optional[Path]:
                    for pp in drumsep_outputs:
                        name = pp.name.lower()
                        if any(k in name for k in keywords):
                            return pp
                    return None

                kick_p = pick(["kick"])
                snare_p = pick(["snare"])
                hh_p = pick(["hh", "hihat", "hi_hat", "hi hat"])
                drums_p = drums_path

                settings_t = TempoBuildSettings(
                    tempo_mode=tempo_mode,
                    auto_strategy=auto_strategy,
                    auto_escalate=_to_bool(auto_escalate),
                    meter_mode="auto",
                    meter_num=4,
                    meter_den=4,
                    tempo_min_bpm=40.0,
                    tempo_max_bpm=220.0,
                    smoothing="med",
                    event_density="every_4_bars",
                )
                tempo_res = build_tempo_from_drums(
                    settings=settings_t,
                    ticks_per_beat=9600,
                    kick=kick_p,
                    snare=snare_p,
                    hh=hh_p,
                    drums=drums_p,
                    mix=audio_path,
                )
                tempo_mid_path = settings.cache_dir / "exports" / f"{audio_path.stem}-tempo.mid"
                write_conductor_midi(tempo_mid_path, tempo_res.tempo_map)
                tempo_map = parse_tempo_map(str(tempo_mid_path))
            else:
                tempo_map = parse_tempo_map(str(tempo_path))
                tempo_mid_path = settings.cache_dir / "exports" / f"{tempo_path.stem}-tempo-uploaded.mid"
                tempo_mid_path.parent.mkdir(parents=True, exist_ok=True)
                tempo_mid_path.write_bytes(tempo_path.read_bytes())

            midi_type_clean = (midi_type or "type1").strip().lower()
            if midi_type_clean in {"type0", "0", "single", "merged"}:
                midi_type_val = 0
            elif midi_type_clean in {"type1", "1", "multi"}:
                midi_type_val = 1
            else:
                raise HTTPException(400, "midi_type must be type0 or type1")

            raw_map = load_map(target_map_id)
            builtin_maps = {m["id"].split(":", 1)[1]: load_map(m["id"]) for m in list_maps() if m["scope"] == "builtin"}
            compiled = compile_map(raw_map, builtin_maps)

            out_mid = settings.cache_dir / "exports" / f"{audio_path.stem}-sd3.mid"
            out_mid.parent.mkdir(parents=True, exist_ok=True)

            result = drum_components_to_mapped_midi(
                drumsep_outputs=drumsep_outputs,
                tempo_map=tempo_map,
                out_mid_path=out_mid,
                compiled_map=compiled.compiled,
                hh_cc4_enabled=True,
                midi_type=midi_type_val,
            )

            return {
                "ensemble_hash": ensemble_hash,
                "drumsep_hash": drumsep_hash,
                "ensemble_outputs": [str(p) for p in ensemble_outputs],
                "drumsep_outputs": [str(p) for p in drumsep_outputs],
                "midi_path": str(out_mid),
                "midi_type": midi_type_val,
                "drum_result": result,
                "map_warnings": compiled.warnings,
                "map_collisions": compiled.collisions,
                "tempo_midi_path": str(tempo_mid_path) if tempo_mid_path else None,
                "tempo_engine_used": tempo_res.engine_used if tempo_res else "uploaded",
                "tempo_confidence": tempo_res.confidence.__dict__ if tempo_res else None,
                "tempo_info": midi_conductor_summary(tempo_mid_path) if tempo_mid_path else None,
            }
    except HTTPException:
        raise
    except Exception as exc:
        log.exception("pipeline_stereo_to_sd3 failed")
        raise HTTPException(500, "Pipeline failed. See backend logs for details.") from exc


@app.get("/download")
def download(path: str):
    p = Path(path).expanduser()
    if not p.exists():
        raise HTTPException(404, "file not found")
    return {"path": str(p), "size": p.stat().st_size}


@app.get("/maps")
def maps_list():
    return {"maps": list_maps()}


@app.get("/maps/{map_id}")
def maps_get(map_id: str):
    try:
        return {"map": load_map(map_id)}
    except Exception as exc:
        raise HTTPException(404, str(exc))


@app.post("/maps/save")
async def maps_save(name: str = Form(...), map_json: UploadFile = File(...)):
    try:
        payload = json.loads((await map_json.read()).decode("utf-8"))
        map_id = save_user_map(name, payload)
        return {"id": map_id}
    except Exception as exc:
        raise HTTPException(400, str(exc))


@app.post("/maps/delete")
def maps_delete(map_id: str = Form(...)):
    try:
        delete_user_map(map_id)
        return {"ok": True}
    except Exception as exc:
        raise HTTPException(400, str(exc))


@app.post("/maps/compile")
async def maps_compile(map_json: UploadFile = File(...)):
    try:
        payload = json.loads((await map_json.read()).decode("utf-8"))
        builtin_maps = {m["id"].split(":", 1)[1]: load_map(m["id"]) for m in list_maps() if m["scope"] == "builtin"}
        compiled = compile_map(payload, builtin_maps)
        return {
            "compiled": compiled.compiled,
            "warnings": compiled.warnings,
            "collisions": compiled.collisions,
        }
    except Exception as exc:
        raise HTTPException(400, str(exc))
