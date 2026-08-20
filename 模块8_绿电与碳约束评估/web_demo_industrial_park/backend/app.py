from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from data_dictionary import dictionary
from database import Database
from engine import MODEL_VERSION, input_hash, load_config, run_optimization, source_manifest

ROOT = Path(__file__).resolve().parent
CONFIG = load_config()
DATABASE = Database(ROOT / "data" / f"{CONFIG['scenario_id']}.sqlite3")
DATABASE.ensure_default_policy(CONFIG)
SECTION_NAMES = frozenset({"intervals", "scenarios", "pareto", "sensitivity"})

app = FastAPI(title=f"{CONFIG['title']} API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def _policy_config(policy: dict[str, Any]) -> dict[str, Any]:
    """Overlay the active policy on the immutable scenario configuration."""
    return {
        **CONFIG,
        "green_target_ratio_pct": policy["green_target"],
        "carbon_budget_tco2e": policy["carbon_budget"],
        "energy_cost_budget": policy["cost_budget"],
        "cfe_target_pct": policy["cfe_target"],
    }


def _require_run(run_id: str) -> dict[str, Any]:
    run = DATABASE.run(run_id)
    if not run:
        raise HTTPException(404, "run not found")
    return run


def ensure_run() -> dict[str, Any]:
    """Return the latest run, creating one only for a first page load."""
    current = DATABASE.run()
    if current:
        return current
    policy = DATABASE.ensure_default_policy(CONFIG)
    params: dict[str, Any] = {}
    result = run_optimization(_policy_config(policy), params)
    run_id = DATABASE.save_run(
        MODEL_VERSION,
        input_hash({"config": CONFIG, "policy": policy, "params": params}),
        policy,
        params,
        result,
    )
    return DATABASE.run(run_id)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "scenario": CONFIG["scenario_id"], "model_version": MODEL_VERSION}


@app.get("/api/scenario")
def scenario() -> dict[str, Any]:
    return {**CONFIG, "source_manifest": source_manifest()}


@app.get("/api/target-policies")
def policies() -> list[dict[str, Any]]:
    return DATABASE.policies()


@app.post("/api/target-policies")
def create_policy(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return DATABASE.create_policy(payload, CONFIG)
    except (KeyError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/optimization-runs")
def create_run(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    params = payload or {}
    policy = DATABASE.policies()[0]
    effective = _policy_config(policy)
    result = run_optimization(effective, params)
    run_hash = input_hash(
        {"config": effective, "policy": policy, "params": params, "source": source_manifest()["sha256"]}
    )
    run_id = DATABASE.save_run(MODEL_VERSION, run_hash, policy, params, result)
    return DATABASE.run(run_id)


@app.get("/api/optimization-runs/latest")
def latest() -> dict[str, Any]:
    return ensure_run()


@app.get("/api/optimization-runs/{run_id}")
def get_run(run_id: str) -> dict[str, Any]:
    return _require_run(run_id)


@app.get("/api/optimization-runs/{run_id}/export.csv")
def export_csv(run_id: str) -> StreamingResponse:
    run = _require_run(run_id)
    intervals = run["result"]["intervals"]
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(intervals[0].keys()))
    writer.writeheader()
    writer.writerows(intervals)
    return StreamingResponse(
        iter([output.getvalue().encode("utf-8-sig")]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={run_id}.csv"},
    )


@app.get("/api/optimization-runs/{run_id}/export.json")
def export_json(run_id: str) -> StreamingResponse:
    payload = json.dumps(_require_run(run_id), ensure_ascii=False, indent=2).encode("utf-8")
    return StreamingResponse(
        iter([payload]),
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename={run_id}.json"},
    )


@app.get("/api/optimization-runs/{run_id}/{section}")
def get_section(run_id: str, section: str) -> Any:
    if section not in SECTION_NAMES:
        raise HTTPException(404, "section not found")
    return _require_run(run_id)["result"][section]


@app.get("/api/recommendations")
def recommendations() -> list[dict[str, Any]]:
    return DATABASE.recommendations()


@app.post("/api/recommendations/{rec_id}/transition")
def transition(rec_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return DATABASE.transition(
            rec_id, payload["to_status"], payload.get("actor", "demo-user"), payload.get("comment", "演示审批")
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/recommendations/{rec_id}/execution-evaluations")
def evaluate(rec_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return DATABASE.evaluate(rec_id, payload)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/data-dictionary")
def data_dictionary() -> list[dict[str, Any]]:
    return dictionary()


@app.get("/api/source-manifest")
def manifest() -> dict[str, Any]:
    return source_manifest()
