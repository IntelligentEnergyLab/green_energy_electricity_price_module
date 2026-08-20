from __future__ import annotations

import csv
import io
import json
import math
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator


ROOT = Path(__file__).resolve().parents[2]
DB_PATH = Path(__file__).resolve().parents[1] / "data" / "module4_demo.sqlite3"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="模块4 偏差监测与电费 M&V API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class RunRequest(BaseModel):
    load_scale: float = Field(1.0, gt=0, le=3)
    demand_limit_kw: float = Field(1280, gt=0)
    demand_rate_yuan_per_kw: float = Field(38, ge=0)
    peak_price: float = Field(1.12, ge=0)
    flat_price: float = Field(0.76, ge=0)
    valley_price: float = Field(0.38, ge=0)
    power_factor: float = Field(0.92, gt=0, le=1)
    baseline_adjustment: float = Field(1.03, gt=0, le=2)
    inject_spike: bool = False

    @field_validator("peak_price", "flat_price", "valley_price")
    @classmethod
    def price_reasonable(cls, value: float) -> float:
        if value > 10:
            raise ValueError("电价不能大于 10 元/kWh")
        return value


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with closing(connect()) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS run (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              created_at TEXT NOT NULL,
              parameters_json TEXT NOT NULL,
              summary_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS interval_fact (
              run_id INTEGER NOT NULL,
              seq INTEGER NOT NULL,
              time_label TEXT NOT NULL,
              tariff TEXT NOT NULL,
              planned_kw REAL NOT NULL,
              actual_kw REAL NOT NULL,
              deviation_kw REAL NOT NULL,
              it_kw REAL NOT NULL,
              cooling_kw REAL NOT NULL,
              pv_kw REAL NOT NULL,
              wind_kw REAL NOT NULL,
              storage_kw REAL NOT NULL,
              residual_kw REAL NOT NULL,
              PRIMARY KEY (run_id, seq),
              FOREIGN KEY (run_id) REFERENCES run(id)
            );
            CREATE TABLE IF NOT EXISTS anomaly_event (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              run_id INTEGER NOT NULL,
              seq INTEGER NOT NULL,
              event_time TEXT NOT NULL,
              code TEXT NOT NULL,
              score REAL NOT NULL,
              message TEXT NOT NULL,
              FOREIGN KEY (run_id) REFERENCES run(id)
            );
            """
        )
        conn.commit()


def tariff(hour: float) -> Literal["peak", "flat", "valley"]:
    if 9 <= hour < 12 or 17 <= hour < 22:
        return "peak"
    if 7 <= hour < 9 or 12 <= hour < 17 or 22 <= hour < 23:
        return "flat"
    return "valley"


def label(hour: float) -> str:
    return f"{int(hour):02d}:{int(round((hour % 1) * 60)):02d}"


def modified_z(value: float, values: list[float]) -> float:
    median = sorted(values)[len(values) // 2]
    deviations = sorted(abs(v - median) for v in values)
    mad = deviations[len(deviations) // 2]
    return 0.0 if mad < 1e-9 else 0.6745 * (value - median) / mad


def calculate(request: RunRequest) -> tuple[list[dict], dict, list[dict]]:
    rows: list[dict] = []
    prices = {"peak": request.peak_price, "flat": request.flat_price, "valley": request.valley_price}
    for seq in range(96):
        hour = seq / 4
        base = 980 + 180 * math.sin((hour - 7) * math.pi / 12) + 65 * math.sin((hour - 16) * math.pi / 6)
        planned = (base + 40 * math.sin(seq * 0.45)) * request.load_scale
        it = (28 * math.sin(seq * 0.36) + 12 * math.cos(seq * 0.12)) * request.load_scale
        cooling = 25 * math.sin((hour - 13) * math.pi / 9) * request.load_scale
        pv = (-(max(0, 75 * math.sin((hour - 7) * math.pi / 11)) * (0.8 + 0.12 * math.sin(seq * 0.8))) if 7 < hour < 18 else 0) * request.load_scale
        wind = -16 * math.sin(seq * 0.23) * request.load_scale
        storage = (-72 if 17 <= hour < 21 else 35 if 1 <= hour < 5 else 0) * request.load_scale
        residual = 11 * math.sin(seq * 1.27) * request.load_scale
        actual = planned + it + cooling + pv + wind + storage + residual
        if request.inject_spike and seq == 73:
            actual += 260
            residual += 260
        rows.append({
            "seq": seq, "time": label(hour), "tariff": tariff(hour), "planned_kw": planned,
            "actual_kw": actual, "deviation_kw": actual - planned, "it_kw": it, "cooling_kw": cooling,
            "pv_kw": pv, "wind_kw": wind, "storage_kw": storage, "residual_kw": residual,
            "baseline_kw": planned * 1.06, "rate": prices[tariff(hour)],
        })

    actual_energy = sum(row["actual_kw"] * 0.25 for row in rows)
    baseline_energy = sum(row["baseline_kw"] * 0.25 for row in rows)
    peak_demand = max(row["actual_kw"] for row in rows)
    planned_peak = max(row["planned_kw"] for row in rows)
    energy_charge = sum(row["actual_kw"] * 0.25 * row["rate"] for row in rows)
    demand_charge = peak_demand * request.demand_rate_yuan_per_kw
    capacity_charge = 2560.0
    pf_adjustment = energy_charge * max(0, 0.90 - request.power_factor) * 0.1
    simulated_bill = energy_charge + demand_charge + capacity_charge + pf_adjustment
    official_bill_simulated = simulated_bill * 1.013 + 1250
    counterfactual_cost = sum(row["baseline_kw"] * 0.25 * row["rate"] for row in rows) + planned_peak * request.demand_rate_yuan_per_kw + capacity_charge
    adjusted_baseline = baseline_energy * request.baseline_adjustment

    ramps = [rows[index]["actual_kw"] - rows[index - 1]["actual_kw"] for index in range(1, len(rows))]
    events: list[dict] = []
    for index, ramp in enumerate(ramps, start=1):
        score = modified_z(ramp, ramps)
        if abs(score) >= 3.5:
            events.append({"seq": index, "time": rows[index]["time"], "code": "RAMP", "score": score, "message": f"爬坡异常候选：{ramp:.1f} kW/15min"})
    if peak_demand >= request.demand_limit_kw:
        events.append({"seq": max(range(96), key=lambda i: rows[i]["actual_kw"]), "time": rows[max(range(96), key=lambda i: rows[i]["actual_kw"])]["time"], "code": "DEMAND_EXCEEDED", "score": 1.0, "message": "最大需量超过合同阈值"})
    elif peak_demand >= request.demand_limit_kw * 0.95:
        events.append({"seq": max(range(96), key=lambda i: rows[i]["actual_kw"]), "time": rows[max(range(96), key=lambda i: rows[i]["actual_kw"])]["time"], "code": "DEMAND_WARNING", "score": 0.95, "message": "最大需量达到合同阈值的 95%"})

    contribution = {key: sum(row[key] for row in rows) for key in ("it_kw", "cooling_kw", "pv_kw", "wind_kw", "storage_kw", "residual_kw")}
    summary = {
        "data_notice": "UCI 15分钟负荷数据结构参考 + 明确标识的确定性仿真合同、价格、设备贡献与正式账单。",
        "actual_energy_kwh": actual_energy, "baseline_energy_kwh": baseline_energy,
        "adjusted_baseline_kwh": adjusted_baseline, "peak_demand_kw": peak_demand,
        "planned_peak_kw": planned_peak, "demand_limit_kw": request.demand_limit_kw,
        "demand_margin_kw": request.demand_limit_kw - peak_demand,
        "energy_charge_yuan": energy_charge, "demand_charge_yuan": demand_charge,
        "capacity_charge_yuan": capacity_charge, "power_factor_adjustment_yuan": pf_adjustment,
        "simulated_bill_total_yuan": simulated_bill, "official_bill_total_yuan": official_bill_simulated,
        "bill_difference_yuan": official_bill_simulated - simulated_bill,
        "counterfactual_cost_yuan": counterfactual_cost, "verified_saving_yuan": counterfactual_cost - simulated_bill,
        "saving_uncertainty_pct": min(18, 6 + abs(request.baseline_adjustment - 1) * 30 + (4 if request.inject_spike else 0)),
        "contribution": contribution,
    }
    return rows, summary, events


def persist(request: RunRequest, rows: list[dict], summary: dict, events: list[dict]) -> int:
    with closing(connect()) as conn:
        cursor = conn.execute("INSERT INTO run(created_at, parameters_json, summary_json) VALUES (?, ?, ?)", (datetime.now(timezone.utc).isoformat(), request.model_dump_json(), json.dumps(summary)))
        run_id = cursor.lastrowid
        conn.executemany(
            """INSERT INTO interval_fact VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [(run_id, row["seq"], row["time"], row["tariff"], row["planned_kw"], row["actual_kw"], row["deviation_kw"], row["it_kw"], row["cooling_kw"], row["pv_kw"], row["wind_kw"], row["storage_kw"], row["residual_kw"]) for row in rows],
        )
        conn.executemany("INSERT INTO anomaly_event(run_id, seq, event_time, code, score, message) VALUES (?, ?, ?, ?, ?, ?)", [(run_id, item["seq"], item["time"], item["code"], item["score"], item["message"]) for item in events])
        conn.commit()
        return int(run_id)


def get_run(run_id: int) -> dict:
    with closing(connect()) as conn:
        run = conn.execute("SELECT * FROM run WHERE id = ?", (run_id,)).fetchone()
        if run is None:
            raise HTTPException(status_code=404, detail="未找到计算运行记录")
        events = [dict(item) for item in conn.execute("SELECT seq, event_time AS time, code, score, message FROM anomaly_event WHERE run_id = ? ORDER BY seq", (run_id,))]
    return {"id": run_id, "created_at": run["created_at"], "parameters": json.loads(run["parameters_json"]), "summary": json.loads(run["summary_json"]), "events": events}


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "module4-mv-api"}


@app.post("/api/runs", status_code=201)
def create_run(request: RunRequest) -> dict:
    rows, summary, events = calculate(request)
    run_id = persist(request, rows, summary, events)
    return get_run(run_id)


@app.get("/api/runs/latest")
def latest_run() -> dict:
    with closing(connect()) as conn:
        row = conn.execute("SELECT id FROM run ORDER BY id DESC LIMIT 1").fetchone()
    if row is None:
        return create_run(RunRequest())
    return get_run(int(row["id"]))


@app.get("/api/runs/{run_id}")
def read_run(run_id: int) -> dict:
    return get_run(run_id)


@app.get("/api/runs/{run_id}/intervals")
def intervals(run_id: int) -> list[dict]:
    get_run(run_id)
    with closing(connect()) as conn:
        return [dict(row) for row in conn.execute("SELECT seq, time_label AS time, tariff, planned_kw, actual_kw, deviation_kw, it_kw, cooling_kw, pv_kw, wind_kw, storage_kw, residual_kw FROM interval_fact WHERE run_id = ? ORDER BY seq", (run_id,))]


@app.get("/api/runs/{run_id}/export.csv")
def export_csv(run_id: int) -> StreamingResponse:
    records = intervals(run_id)
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=records[0].keys())
    writer.writeheader()
    writer.writerows(records)
    return StreamingResponse(iter(["\ufeff" + out.getvalue()]), media_type="text/csv", headers={"Content-Disposition": f"attachment; filename=module4_run_{run_id}.csv"})


@app.get("/api/data-dictionary")
def data_dictionary() -> list[dict]:
    return [
        {"category": "需量监测", "variables": "realtime_grid_power_kw, demand_15min_kw, demand_limit_kw, demand_risk_margin_kw, demand_warning_flag, warning_eta_min", "type": "float/int/datetime", "grain": "1分钟—15分钟"},
        {"category": "偏差归因", "variables": "planned_power_budget_kw, total_power_deviation_kw, decomposition_it/cooling/pv/wind/storage/residual_contrib_kw", "type": "float", "grain": "15分钟"},
        {"category": "账单与审计", "variables": "bill_energy/demand/capacity_charge_yuan, bill_power_factor_adjustment_yuan, simulated/official_bill_total_yuan, bill_difference_yuan, electricity_bill_ledger_id, audit_trace_id", "type": "float/string", "grain": "日/月/事件"},
        {"category": "M&V", "variables": "baseline_id, baseline_energy_kwh, counterfactual_cost_yuan, verified_saving_yuan, saving_uncertainty_pct", "type": "string/float", "grain": "报告期"},
        {"category": "异常", "variables": "asset_load_rate_pct, asset_ramp_rate_kw_min, anomaly_score, anomaly_code", "type": "float/enum", "grain": "1分钟/事件"},
    ]
