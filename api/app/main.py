"""FastAPI application for CarbonTrace AI."""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, Dict, List

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse, Response

from .config_loader import load_equipment_config
from .db import get_conn, get_latest_config
from .schemas import ControlRunRequest, CreateRunRequest, UpdateFactorsRequest, WhatIfRequest
from .service import (
    bootstrap_system,
    build_evidence_csv,
    control_run,
    create_simulated_run,
    generate_sample_csv,
    get_model_metrics,
    get_run_snapshot,
    import_canonical_csv_run,
    list_runs,
    run_what_if,
    update_factors_version,
    verify_fixed_fixture,
)
from .validation import ValidationError


@asynccontextmanager
async def lifespan(_app: FastAPI):
    bootstrap_system()
    yield


app = FastAPI(
    title="CarbonTrace AI API",
    description="Multi-vector industrial energy and process-level carbon intelligence prototype (Thermax InnoMax 2.0).",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok", "service": "carbontrace-ai", "data_status": "SIMULATED_ADVISORY_ONLY"}


@app.get("/runs")
def api_list_runs() -> Dict[str, Any]:
    return {"runs": list_runs()}


@app.post("/runs")
def api_create_run(req: CreateRunRequest) -> Dict[str, Any]:
    res = create_simulated_run(
        scenario=req.scenario,
        seed=req.seed,
        replay_speed=req.replay_speed,
        auto_play=req.auto_play,
        start_at_end=req.start_at_end,
        batch_id=req.batch_id,
    )
    snap = get_run_snapshot(res["run_id"])
    return {**res, "snapshot": snap}


@app.post("/runs/{run_id}/control")
def api_control_run(run_id: str, req: ControlRunRequest) -> Dict[str, Any]:
    try:
        return control_run(
            run_id=run_id,
            action=req.action,
            step_seconds=req.step_seconds,
            cursor_idx=req.cursor_idx,
            replay_speed=req.replay_speed,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.get("/runs/{run_id}/snapshot")
def api_get_snapshot(run_id: str) -> Dict[str, Any]:
    try:
        return get_run_snapshot(run_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/import")
async def api_import_csv(file: UploadFile = File(...)) -> Dict[str, Any]:
    raw_bytes = await file.read()
    try:
        csv_text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="CSV file must be UTF-8 encoded.")
    try:
        res = import_canonical_csv_run(csv_text, filename=file.filename or "upload.csv")
    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={"message": str(exc), "errors": exc.errors},
        )
    return res


@app.post("/runs/{run_id}/what-if")
def api_what_if(run_id: str, req: WhatIfRequest) -> Dict[str, Any]:
    try:
        return run_what_if(
            run_id=run_id,
            recovery_pct=req.recovery_pct,
            idle_reduction_pct=req.idle_reduction_pct,
            reference_pasteurizer_steam_kg=req.reference_pasteurizer_steam_kg,
            mode=req.mode,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.get("/runs/{run_id}/evidence.csv")
def api_evidence_csv(run_id: str) -> Response:
    try:
        content = build_evidence_csv(run_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="carbontrace_evidence_{run_id}.csv"'},
    )


@app.get("/sample-csv")
def api_sample_csv(scenario: str = Query(default="excess_pasteurizer_steam"), seed: int = Query(default=77)) -> Response:
    content = generate_sample_csv(scenario=scenario, seed=seed)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="sample_{scenario}_{seed}.csv"'},
    )


@app.get("/model-metrics")
def api_model_metrics() -> Dict[str, Any]:
    return get_model_metrics()


@app.get("/fixture/verify")
def api_fixture_verify() -> Dict[str, Any]:
    return verify_fixed_fixture()


@app.get("/config")
def api_get_config() -> Dict[str, Any]:
    with get_conn() as conn:
        factors = get_latest_config(conn)
        versions = [
            dict(r)
            for r in conn.execute(
                "SELECT version_id, applicable_date, status, notes, created_at FROM config_versions ORDER BY rowid DESC LIMIT 10"
            ).fetchall()
        ]
    return {"equipment": load_equipment_config(), "factors": factors, "versions": versions}


@app.put("/config/factors")
def api_update_factors(req: UpdateFactorsRequest) -> Dict[str, Any]:
    cfg = update_factors_version(req.model_dump())
    return {"status": "updated", "factors": cfg}
