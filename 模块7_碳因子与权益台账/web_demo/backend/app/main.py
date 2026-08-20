from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, field_validator


ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "backend" / "data" / "module7_demo.sqlite3"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
FORMULA_VERSION = "scope2-cn-demo-v1.0.0"

app = FastAPI(title="模块7 碳因子与权益台账 API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5177",
        "http://127.0.0.1:5177",
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class CalculationRequest(BaseModel):
    boundary_id: str = "BND-SH-DC"
    boundary_version: int = Field(1, ge=1)
    report_year: int = Field(2026, ge=2020, le=2100)
    activity_scale: float = Field(1.0, gt=0, le=3)
    green_claim_mwh: float = Field(4200.0, ge=0, le=100000)
    location_factor_id: str = "LOC-SH-2023"
    location_factor_version: str = "MEE-2025-47"
    residual_factor_id: str = "RES-CN-2023"
    residual_factor_version: str = "MEE-2025-47"
    contract_factor_id: str = "CONTRACT-GEC-ZERO"
    contract_factor_version: str = "GHGP-S2-2015"
    scenario: Literal["BASELINE", "DUPLICATE", "CROSS_YEAR", "OVER_ALLOCATE"] = "BASELINE"


class FactorCreate(BaseModel):
    factor_id: str = Field(min_length=3, max_length=80)
    version: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=2, max_length=160)
    method: Literal["LOCATION", "CONTRACT", "SUPPLIER", "RESIDUAL", "MARGINAL", "FOOTPRINT"]
    gas: Literal["CO2", "CH4", "N2O", "CO2e"] = "CO2e"
    value: float = Field(ge=0, le=10)
    unit: str = "kgCO2e/kWh"
    geography: str = "全国"
    factor_year: int = Field(2026, ge=1990, le=2100)
    valid_from: str = "2026-01-01"
    valid_to: str | None = None
    source_uri: str
    source_kind: Literal["OFFICIAL", "SUPPLIER", "DERIVED", "SIMULATED"] = "SUPPLIER"
    is_simulated: bool = False

    @field_validator("source_uri")
    @classmethod
    def source_required(cls, value: str) -> str:
        if not value.startswith(("http://", "https://", "urn:")):
            raise ValueError("来源必须是 http(s) URL 或 urn 标识")
        return value


class BoundaryCreate(BaseModel):
    boundary_id: str = "BND-SH-DC"
    name: str = "上海数据中心运营边界"
    reporting_entity_id: str = "ORG-DEMO-SH"
    valid_from: str = "2026-01-01"
    valid_to: str | None = None
    sites: list[dict] = Field(default_factory=list)


class AllocationPreview(BaseModel):
    request: CalculationRequest


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS accounting_boundary (
  boundary_id TEXT NOT NULL,
  version INTEGER NOT NULL,
  reporting_entity_id TEXT NOT NULL,
  name TEXT NOT NULL,
  valid_from TEXT NOT NULL,
  valid_to TEXT,
  sites_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (boundary_id, version)
);
CREATE TABLE IF NOT EXISTS energy_activity (
  activity_id TEXT PRIMARY KEY,
  boundary_id TEXT NOT NULL,
  boundary_version INTEGER NOT NULL,
  period TEXT NOT NULL,
  site_id TEXT NOT NULL,
  metering_point_id TEXT NOT NULL,
  grid_import_mwh REAL NOT NULL,
  grid_export_mwh REAL NOT NULL,
  pv_self_mwh REAL NOT NULL,
  wind_self_mwh REAL NOT NULL,
  storage_charge_mwh REAL NOT NULL,
  storage_discharge_mwh REAL NOT NULL,
  facility_load_mwh REAL NOT NULL,
  balance_residual_mwh REAL NOT NULL,
  quality_code TEXT NOT NULL,
  version INTEGER NOT NULL,
  source_system TEXT NOT NULL,
  is_frozen INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  FOREIGN KEY (boundary_id, boundary_version)
    REFERENCES accounting_boundary(boundary_id, version)
);
CREATE TABLE IF NOT EXISTS emission_factor (
  factor_id TEXT NOT NULL,
  version TEXT NOT NULL,
  name TEXT NOT NULL,
  method TEXT NOT NULL,
  gas TEXT NOT NULL,
  value REAL NOT NULL,
  unit TEXT NOT NULL,
  geography TEXT NOT NULL,
  factor_year INTEGER NOT NULL,
  valid_from TEXT NOT NULL,
  valid_to TEXT,
  source_uri TEXT NOT NULL,
  source_kind TEXT NOT NULL,
  is_simulated INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  PRIMARY KEY (factor_id, version)
);
CREATE TABLE IF NOT EXISTS certificate (
  certificate_id TEXT PRIMARY KEY,
  reporting_entity_id TEXT NOT NULL,
  production_year INTEGER NOT NULL,
  geography TEXT NOT NULL,
  energy_mwh REAL NOT NULL,
  remaining_mwh REAL NOT NULL,
  status TEXT NOT NULL,
  retirement_id TEXT NOT NULL UNIQUE,
  retired_at TEXT NOT NULL,
  evidence_hash TEXT NOT NULL,
  source_kind TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS emission_calculation (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  calculation_id TEXT NOT NULL UNIQUE,
  boundary_id TEXT NOT NULL,
  boundary_version INTEGER NOT NULL,
  report_year INTEGER NOT NULL,
  parameters_json TEXT NOT NULL,
  summary_json TEXT NOT NULL,
  source_snapshot_hash TEXT NOT NULL,
  formula_version TEXT NOT NULL,
  assurance_status TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS claim_allocation (
  allocation_id TEXT PRIMARY KEY,
  calculation_id TEXT NOT NULL,
  certificate_id TEXT NOT NULL,
  period TEXT NOT NULL,
  site_id TEXT NOT NULL,
  allocated_mwh REAL NOT NULL,
  validation_status TEXT NOT NULL,
  created_at TEXT NOT NULL,
  FOREIGN KEY(calculation_id) REFERENCES emission_calculation(calculation_id),
  FOREIGN KEY(certificate_id) REFERENCES certificate(certificate_id)
);
CREATE TABLE IF NOT EXISTS carbon_ledger (
  ledger_entry_id TEXT PRIMARY KEY,
  calculation_id TEXT NOT NULL,
  entry_type TEXT NOT NULL,
  accounting_method TEXT NOT NULL,
  period TEXT NOT NULL,
  site_id TEXT NOT NULL,
  emission_tco2e REAL NOT NULL,
  reversal_of TEXT,
  evidence_hash TEXT NOT NULL,
  created_at TEXT NOT NULL,
  FOREIGN KEY(calculation_id) REFERENCES emission_calculation(calculation_id),
  FOREIGN KEY(reversal_of) REFERENCES carbon_ledger(ledger_entry_id)
);
CREATE TABLE IF NOT EXISTS audit_evidence (
  evidence_id TEXT NOT NULL,
  version INTEGER NOT NULL,
  calculation_id TEXT NOT NULL,
  evidence_type TEXT NOT NULL,
  source_uri TEXT NOT NULL,
  content_hash TEXT NOT NULL,
  note TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY(evidence_id, version),
  FOREIGN KEY(calculation_id) REFERENCES emission_calculation(calculation_id)
);
CREATE INDEX IF NOT EXISTS idx_activity_boundary_period
  ON energy_activity(boundary_id, boundary_version, period);
CREATE INDEX IF NOT EXISTS idx_factor_method_geography
  ON emission_factor(method, geography, factor_year);
CREATE INDEX IF NOT EXISTS idx_calculation_boundary_created
  ON emission_calculation(boundary_id, created_at);
CREATE INDEX IF NOT EXISTS idx_ledger_calculation
  ON carbon_ledger(calculation_id, period, site_id);
CREATE INDEX IF NOT EXISTS idx_allocation_calculation
  ON claim_allocation(calculation_id, period, site_id);
CREATE TRIGGER IF NOT EXISTS immutable_calculation_update
BEFORE UPDATE ON emission_calculation BEGIN SELECT RAISE(ABORT, 'calculation is immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_calculation_delete
BEFORE DELETE ON emission_calculation BEGIN SELECT RAISE(ABORT, 'calculation is immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_ledger_update
BEFORE UPDATE ON carbon_ledger BEGIN SELECT RAISE(ABORT, 'ledger is append-only'); END;
CREATE TRIGGER IF NOT EXISTS immutable_ledger_delete
BEFORE DELETE ON carbon_ledger BEGIN SELECT RAISE(ABORT, 'ledger is append-only'); END;
"""


OFFICIAL_FACTORS = [
    ("LOC-CN-2023", "MEE-2025-47", "2023全国电力平均二氧化碳排放因子", "LOCATION", "CO2", 0.5306, "kgCO2/kWh", "全国", 2023, "2025-12-31", None, "https://www.mee.gov.cn/xxgk2018/xxgk/xxgk01/202512/t20251231_1139517.html", "OFFICIAL", 0),
    ("LOC-EAST-2023", "MEE-2025-47", "2023华东区域电力平均二氧化碳排放因子", "LOCATION", "CO2", 0.5500, "kgCO2/kWh", "华东", 2023, "2025-12-31", None, "https://www.mee.gov.cn/xxgk2018/xxgk/xxgk01/202512/W020251231726284332528.pdf", "OFFICIAL", 0),
    ("LOC-SH-2023", "MEE-2025-47", "2023上海电力平均二氧化碳排放因子", "LOCATION", "CO2", 0.5737, "kgCO2/kWh", "上海", 2023, "2025-12-31", None, "https://www.mee.gov.cn/xxgk2018/xxgk/xxgk01/202512/W020251231726284332528.pdf", "OFFICIAL", 0),
    ("RES-CN-2023", "MEE-2025-47", "2023全国电力平均因子（不包括市场化交易非化石电量）", "RESIDUAL", "CO2", 0.6096, "kgCO2/kWh", "全国", 2023, "2025-12-31", None, "https://www.mee.gov.cn/xxgk2018/xxgk/xxgk01/202512/W020251231726284332528.pdf", "OFFICIAL", 0),
    ("FOSSIL-CN-2023", "MEE-2025-47", "2023全国化石能源电力二氧化碳排放因子", "MARGINAL", "CO2", 0.8273, "kgCO2/kWh", "全国", 2023, "2025-12-31", None, "https://www.mee.gov.cn/xxgk2018/xxgk/xxgk01/202512/W020251231726284332528.pdf", "OFFICIAL", 0),
    ("CONTRACT-GEC-ZERO", "GHGP-S2-2015", "合格已核销绿证合同工具因子（范围二购电端）", "CONTRACT", "CO2e", 0.0, "kgCO2e/kWh", "中国", 2015, "2015-01-01", None, "https://ghgprotocol.org/scope-2-guidance", "DERIVED", 0),
    ("SUPPLIER-DEMO-2026", "SIM-2026-V1", "演示供应商特定因子", "SUPPLIER", "CO2e", 0.1800, "kgCO2e/kWh", "上海", 2026, "2026-01-01", "2026-12-31", "urn:simulation:module7:supplier-factor", "SIMULATED", 1),
    ("MARGINAL-DEMO-2026", "SIM-2026-V1", "演示时变边际因子基准", "MARGINAL", "CO2e", 0.8273, "kgCO2e/kWh", "上海", 2026, "2026-01-01", "2026-12-31", "urn:simulation:module7:marginal-factor", "SIMULATED", 1),
    ("FOOTPRINT-CN-2024", "MEE-2025-19", "2024全国电力平均碳足迹因子", "FOOTPRINT", "CO2e", 0.5777, "kgCO2e/kWh", "全国", 2024, "2025-10-23", None, "https://www.mee.gov.cn/xxgk2018/xxgk/xxgk01/202510/t20251024_1130734.html", "OFFICIAL", 0),
    ("FOOTPRINT-PV-2024", "MEE-2025-19", "2024光伏发电碳足迹因子", "FOOTPRINT", "CO2e", 0.0520, "kgCO2e/kWh", "全国", 2024, "2025-10-23", None, "https://www.mee.gov.cn/xxgk2018/xxgk/xxgk01/202510/W020251024569470952545.pdf", "OFFICIAL", 0),
    ("FOOTPRINT-WIND-2024", "MEE-2025-19", "2024风力发电碳足迹因子", "FOOTPRINT", "CO2e", 0.0324, "kgCO2e/kWh", "全国", 2024, "2025-10-23", None, "https://www.mee.gov.cn/xxgk2018/xxgk/xxgk01/202510/W020251024569470952545.pdf", "OFFICIAL", 0),
]

SITES = [
    {"site_id": "SHA-DC-A", "name": "浦东数据中心", "province": "上海", "tenants": ["核心算力租户", "云服务租户"]},
    {"site_id": "SHA-DC-B", "name": "临港数据中心", "province": "上海", "tenants": ["AI训练租户", "灾备租户"]},
]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical_hash(value: object) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def init_db() -> None:
    with closing(connect()) as conn:
        conn.executescript(SCHEMA)
        conn.execute(
            "INSERT OR IGNORE INTO accounting_boundary VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("BND-SH-DC", 1, "ORG-DEMO-SH", "上海数据中心运营边界", "2026-01-01", None, json.dumps(SITES, ensure_ascii=False), now_iso()),
        )
        for factor in OFFICIAL_FACTORS:
            conn.execute(
                "INSERT OR IGNORE INTO emission_factor VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (*factor, now_iso()),
            )
        seed_activities(conn)
        seed_certificates(conn)
        conn.execute("PRAGMA optimize")
        conn.commit()


def seed_activities(conn: sqlite3.Connection) -> None:
    if conn.execute("SELECT COUNT(*) FROM energy_activity").fetchone()[0]:
        return
    created = now_iso()
    for site_index, site in enumerate(SITES):
        site_scale = 1.0 if site_index == 0 else 0.76
        for month in range(1, 13):
            season = 1 + 0.10 * math.cos((month - 7) * math.pi / 6)
            grid = (760 + 42 * math.sin(month * 0.72)) * season * site_scale
            solar_shape = max(0.45, 0.82 + 0.34 * math.sin((month - 3) * math.pi / 6))
            pv = 72 * solar_shape * site_scale
            wind = (18 + 5 * math.sin(month * 1.17 + site_index)) * site_scale
            charge = (24 + 3 * math.sin(month * 0.9)) * site_scale
            discharge = charge * 0.88
            exported = max(0.4, (pv - 76 * site_scale) * 0.14)
            load = grid + pv + wind + discharge - charge
            supply = grid + (pv + wind + exported) + discharge
            uses = load + exported + charge
            residual = supply - uses
            quality = "ESTIMATED" if month == 9 and site_index == 1 else "CORRECTED" if month == 2 and site_index == 0 else "GOOD"
            period = f"2026-{month:02d}"
            conn.execute(
                """INSERT INTO energy_activity VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (f"ACT-{site['site_id']}-{month:02d}-V1", "BND-SH-DC", 1, period, site["site_id"], f"MTR-{site['site_id']}-GRID", grid, exported, pv, wind, charge, discharge, load, residual, quality, 1, "SIM-METER-2026", 1, created),
            )


def seed_certificates(conn: sqlite3.Connection) -> None:
    if conn.execute("SELECT COUNT(*) FROM certificate").fetchone()[0]:
        return
    for month in range(1, 13):
        cert_id = f"GEC-DEMO-2026-{month:02d}"
        energy = 430.0 + 25 * math.sin(month * 0.8)
        evidence_hash = canonical_hash({"certificate": cert_id, "year": 2026, "energy_mwh": energy, "status": "RETIRED"})
        conn.execute(
            "INSERT INTO certificate VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (cert_id, "ORG-DEMO-SH", 2026, "上海", energy, energy, "RETIRED", f"RET-DEMO-{month:02d}", f"2026-{month:02d}-28T00:00:00Z", evidence_hash, "SIMULATED"),
        )


def row_dict(row: sqlite3.Row) -> dict:
    return {key: row[key] for key in row.keys()}


def factor_value(conn: sqlite3.Connection, factor_id: str, version: str) -> dict:
    row = conn.execute("SELECT * FROM emission_factor WHERE factor_id=? AND version=?", (factor_id, version)).fetchone()
    if not row:
        raise HTTPException(status_code=422, detail=f"未找到因子版本：{factor_id}/{version}")
    return row_dict(row)


def scaled_activities(conn: sqlite3.Connection, request: CalculationRequest) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM energy_activity WHERE boundary_id=? AND boundary_version=? ORDER BY period, site_id",
        (request.boundary_id, request.boundary_version),
    ).fetchall()
    if not rows:
        raise HTTPException(status_code=404, detail="核算边界没有活动数据")
    result = []
    numeric = ["grid_import_mwh", "grid_export_mwh", "pv_self_mwh", "wind_self_mwh", "storage_charge_mwh", "storage_discharge_mwh", "facility_load_mwh", "balance_residual_mwh"]
    for row in rows:
        item = row_dict(row)
        item["period"] = f"{request.report_year}-{item['period'][-2:]}"
        for key in numeric:
            item[key] = float(item[key]) * request.activity_scale
        result.append(item)
    return result


def validate_allocation(conn: sqlite3.Connection, request: CalculationRequest, activities: list[dict] | None = None) -> dict:
    activities = activities or scaled_activities(conn, request)
    grid_total = sum(item["grid_import_mwh"] for item in activities)
    certificates = [row_dict(row) for row in conn.execute("SELECT * FROM certificate WHERE status='RETIRED' ORDER BY certificate_id")]
    errors: list[dict] = []
    if request.scenario == "DUPLICATE":
        errors.append({"code": "DUPLICATE_RETIREMENT", "message": "同一核销编号被两个权益分配请求引用，唯一性校验失败。"})
    if request.scenario == "CROSS_YEAR":
        errors.append({"code": "VINTAGE_MISMATCH", "message": f"绿证生产年份2025与消费年份{request.report_year}不一致。"})
    if request.scenario == "OVER_ALLOCATE":
        errors.append({"code": "CLAIM_EXCEEDS_LOAD", "message": "申请分配的绿色电量超过报告期购入电量。"})
    available = sum(float(item["remaining_mwh"]) for item in certificates if int(item["production_year"]) == request.report_year and item["geography"] == "上海")
    if request.green_claim_mwh > grid_total + 1e-9:
        errors.append({"code": "CLAIM_EXCEEDS_LOAD", "message": f"申请{request.green_claim_mwh:.1f} MWh，超过购入电量{grid_total:.1f} MWh。"})
    if request.green_claim_mwh > available + 1e-9:
        errors.append({"code": "INSUFFICIENT_RETIRED_BALANCE", "message": f"申请{request.green_claim_mwh:.1f} MWh，合格已核销余额仅{available:.1f} MWh。"})
    return {
        "valid": not errors,
        "requested_mwh": request.green_claim_mwh,
        "eligible_retired_balance_mwh": available,
        "grid_import_mwh": grid_total,
        "matched_mwh": min(request.green_claim_mwh, available, grid_total) if not errors else 0,
        "unmatched_mwh": max(0, grid_total - min(request.green_claim_mwh, available, grid_total)) if not errors else grid_total,
        "checks": [
            {"name": "核销状态", "status": "PASS", "detail": "仅使用 RETIRED 状态记录"},
            {"name": "证电年份", "status": "FAIL" if request.scenario == "CROSS_YEAR" else "PASS", "detail": f"生产与消费年份均为 {request.report_year}"},
            {"name": "环境权益归属地", "status": "PASS", "detail": "上海"},
            {"name": "唯一性", "status": "FAIL" if request.scenario == "DUPLICATE" else "PASS", "detail": "retirement_id 全局唯一"},
            {"name": "负荷与余额上限", "status": "FAIL" if any(e["code"] in {"CLAIM_EXCEEDS_LOAD", "INSUFFICIENT_RETIRED_BALANCE"} for e in errors) else "PASS", "detail": "分配量不超过负荷及核销余额"},
        ],
        "errors": errors,
    }


def allocate_certificates(conn: sqlite3.Connection, request: CalculationRequest, activities: list[dict]) -> list[dict]:
    remaining = request.green_claim_mwh
    certs = [row_dict(row) for row in conn.execute("SELECT * FROM certificate WHERE status='RETIRED' ORDER BY certificate_id")]
    allocations: list[dict] = []
    activity_total = sum(item["grid_import_mwh"] for item in activities)
    monthly_targets = {f"{request.report_year}-{m:02d}": request.green_claim_mwh * sum(a["grid_import_mwh"] for a in activities if a["period"].endswith(f"-{m:02d}")) / activity_total for m in range(1, 13)}
    cert_index = 0
    cert_left = float(certs[0]["remaining_mwh"]) if certs else 0
    for activity in activities:
        period = activity["period"]
        period_grid = sum(a["grid_import_mwh"] for a in activities if a["period"] == period)
        site_target = monthly_targets[period] * activity["grid_import_mwh"] / period_grid
        need = min(site_target, remaining)
        while need > 1e-9 and cert_index < len(certs):
            cert = certs[cert_index]
            if int(cert["production_year"]) != request.report_year or cert["geography"] != "上海":
                cert_index += 1
                cert_left = float(certs[cert_index]["remaining_mwh"]) if cert_index < len(certs) else 0
                continue
            amount = min(need, cert_left)
            allocations.append({
                "allocation_id": f"ALLOC-{uuid4().hex[:12].upper()}",
                "certificate_id": cert["certificate_id"],
                "period": period,
                "site_id": activity["site_id"],
                "allocated_mwh": amount,
                "validation_status": "VALID",
            })
            need -= amount
            remaining -= amount
            cert_left -= amount
            if cert_left <= 1e-9:
                cert_index += 1
                cert_left = float(certs[cert_index]["remaining_mwh"]) if cert_index < len(certs) else 0
    return allocations


def marginal_profile() -> list[dict]:
    points = []
    for index in range(96):
        hour = index / 4
        peak = math.exp(-((hour - 19) / 3.0) ** 2)
        valley = math.exp(-((hour - 4) / 2.8) ** 2)
        factor = min(0.95, max(0.68, 0.8273 * (1 + 0.12 * peak - 0.10 * valley)))
        shifted = -0.75 if 17 <= hour < 21 else 0.75 if 2 <= hour < 6 else 0
        points.append({"time": f"{int(hour):02d}:{int((hour % 1) * 60):02d}", "marginal_factor_kgco2e_kwh": factor, "shifted_load_mwh": shifted})
    baseline = sum(max(0, -p["shifted_load_mwh"]) * p["marginal_factor_kgco2e_kwh"] for p in points)
    replacement = sum(max(0, p["shifted_load_mwh"]) * p["marginal_factor_kgco2e_kwh"] for p in points)
    avoided = baseline - replacement
    for point in points:
        point["avoided_emission_tco2e_total"] = avoided
    return points


def calculation_payload(conn: sqlite3.Connection, request: CalculationRequest) -> dict:
    activities = scaled_activities(conn, request)
    validation = validate_allocation(conn, request, activities)
    if not validation["valid"]:
        raise HTTPException(status_code=422, detail={"message": "权益分配校验未通过", "validation": validation})
    loc = factor_value(conn, request.location_factor_id, request.location_factor_version)
    residual = factor_value(conn, request.residual_factor_id, request.residual_factor_version)
    contract = factor_value(conn, request.contract_factor_id, request.contract_factor_version)
    allocations = allocate_certificates(conn, request, activities)
    allocated_by_key: dict[tuple[str, str], float] = {}
    for allocation in allocations:
        key = (allocation["period"], allocation["site_id"])
        allocated_by_key[key] = allocated_by_key.get(key, 0) + allocation["allocated_mwh"]
    monthly: list[dict] = []
    ledger_rows: list[dict] = []
    for item in activities:
        eligible = allocated_by_key.get((item["period"], item["site_id"]), 0)
        unmatched = max(0, item["grid_import_mwh"] - eligible)
        location_emission = item["grid_import_mwh"] * float(loc["value"])
        market_emission = eligible * float(contract["value"]) + unmatched * float(residual["value"])
        green = item["pv_self_mwh"] + item["wind_self_mwh"] + eligible
        ratio = min(100, 100 * green / item["facility_load_mwh"]) if item["facility_load_mwh"] else 0
        monthly.append({
            **{key: item[key] for key in ["period", "site_id", "metering_point_id", "grid_import_mwh", "grid_export_mwh", "pv_self_mwh", "wind_self_mwh", "storage_charge_mwh", "storage_discharge_mwh", "facility_load_mwh", "balance_residual_mwh", "quality_code"]},
            "eligible_green_mwh": eligible,
            "unmatched_load_mwh": unmatched,
            "location_emission_tco2e": location_emission,
            "market_emission_tco2e": market_emission,
            "green_ratio_pct": ratio,
            "market_intensity_kgco2e_kwh": market_emission / item["facility_load_mwh"] if item["facility_load_mwh"] else 0,
        })
        for method, emission in (("LOCATION_BASED", location_emission), ("MARKET_BASED", market_emission)):
            ledger_rows.append({"entry_type": "CALCULATION", "accounting_method": method, "period": item["period"], "site_id": item["site_id"], "emission_tco2e": emission})
    totals = {key: sum(item[key] for item in monthly) for key in ["grid_import_mwh", "grid_export_mwh", "pv_self_mwh", "wind_self_mwh", "storage_charge_mwh", "storage_discharge_mwh", "facility_load_mwh", "balance_residual_mwh", "eligible_green_mwh", "unmatched_load_mwh", "location_emission_tco2e", "market_emission_tco2e"]}
    totals["green_ratio_pct"] = 100 * (totals["pv_self_mwh"] + totals["wind_self_mwh"] + totals["eligible_green_mwh"]) / totals["facility_load_mwh"]
    totals["market_intensity_kgco2e_kwh"] = totals["market_emission_tco2e"] / totals["facility_load_mwh"]
    totals["dual_difference_tco2e"] = totals["location_emission_tco2e"] - totals["market_emission_tco2e"]
    marginal = marginal_profile()
    totals["marginal_avoided_emission_tco2e"] = marginal[0]["avoided_emission_tco2e_total"]
    source_snapshot = {"request": request.model_dump(), "activity_ids": [item["activity_id"] for item in activities], "factors": [loc, residual, contract], "certificate_ids": sorted({a["certificate_id"] for a in allocations}), "formula_version": FORMULA_VERSION}
    return {"request": request.model_dump(), "monthly": monthly, "totals": totals, "validation": validation, "allocations": allocations, "ledger_rows": ledger_rows, "factors": {"location": loc, "residual": residual, "contract": contract}, "marginal_profile": marginal, "source_snapshot_hash": canonical_hash(source_snapshot), "formula_version": FORMULA_VERSION}


def persist_calculation(conn: sqlite3.Connection, payload: dict) -> str:
    calculation_id = f"CALC-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid4().hex[:6].upper()}"
    created = now_iso()
    conn.execute(
        "INSERT INTO emission_calculation(calculation_id,boundary_id,boundary_version,report_year,parameters_json,summary_json,source_snapshot_hash,formula_version,assurance_status,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (calculation_id, payload["request"]["boundary_id"], payload["request"]["boundary_version"], payload["request"]["report_year"], json.dumps(payload["request"], ensure_ascii=False), json.dumps({"totals": payload["totals"], "monthly": payload["monthly"], "validation": payload["validation"], "factors": payload["factors"], "marginal_profile": payload["marginal_profile"]}, ensure_ascii=False), payload["source_snapshot_hash"], payload["formula_version"], "DRAFT", created),
    )
    for allocation in payload["allocations"]:
        conn.execute("INSERT INTO claim_allocation VALUES (?,?,?,?,?,?,?,?)", (allocation["allocation_id"], calculation_id, allocation["certificate_id"], allocation["period"], allocation["site_id"], allocation["allocated_mwh"], allocation["validation_status"], created))
    for index, row in enumerate(payload["ledger_rows"], start=1):
        entry_id = f"LED-{calculation_id[-6:]}-{index:03d}"
        evidence_hash = canonical_hash({"calculation": calculation_id, **row, "source_snapshot_hash": payload["source_snapshot_hash"]})
        conn.execute("INSERT INTO carbon_ledger VALUES (?,?,?,?,?,?,?,?,?,?)", (entry_id, calculation_id, row["entry_type"], row["accounting_method"], row["period"], row["site_id"], row["emission_tco2e"], None, evidence_hash, created))
    evidence = [
        ("EVD-FACTOR", "排放因子", payload["factors"]["location"]["source_uri"], "位置法、剩余组合和合同因子版本快照"),
        ("EVD-METER", "计量活动量", "urn:simulation:module7:meter-activity", "固定三角函数与参数生成的演示活动数据"),
        ("EVD-GEC", "绿证核销", "urn:simulation:module7:gec-retirement", "演示核销记录；不代表国家绿证系统真实记录"),
    ]
    for evidence_id, evidence_type, uri, note in evidence:
        content_hash = canonical_hash({"calculation": calculation_id, "type": evidence_type, "uri": uri, "snapshot": payload["source_snapshot_hash"]})
        conn.execute("INSERT INTO audit_evidence VALUES (?,?,?,?,?,?,?,?)", (f"{evidence_id}-{calculation_id[-6:]}", 1, calculation_id, evidence_type, uri, content_hash, note, created))
    conn.commit()
    return calculation_id


def get_calculation(conn: sqlite3.Connection, calculation_id: str) -> dict:
    row = conn.execute("SELECT * FROM emission_calculation WHERE calculation_id=?", (calculation_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="未找到核算批次")
    summary = json.loads(row["summary_json"])
    allocations = [row_dict(item) for item in conn.execute("SELECT * FROM claim_allocation WHERE calculation_id=? ORDER BY period, site_id", (calculation_id,))]
    ledger = [row_dict(item) for item in conn.execute("SELECT * FROM carbon_ledger WHERE calculation_id=? ORDER BY period, site_id, accounting_method", (calculation_id,))]
    evidence = [row_dict(item) for item in conn.execute("SELECT * FROM audit_evidence WHERE calculation_id=? ORDER BY evidence_type", (calculation_id,))]
    return {"calculation_id": calculation_id, "created_at": row["created_at"], "assurance_status": row["assurance_status"], "source_snapshot_hash": row["source_snapshot_hash"], "formula_version": row["formula_version"], "parameters": json.loads(row["parameters_json"]), **summary, "allocations": allocations, "ledger": ledger, "evidence": evidence}


DATA_DICTIONARY = [
    (1,"accounting_boundary_id","核算边界编号","string","离散","组织内唯一","碳管理主数据","变更触发","边界主键","P0"),(2,"accounting_boundary_version","核算边界版本","int","离散","递增整数","碳管理主数据","变更触发","历史还原","P0"),(3,"reporting_entity_id","报告主体编号","string","离散","法人/组织唯一","企业主数据","变更触发","主体归属","P0"),(4,"site_id","场址编号","string","离散","平台唯一","资产主数据","变更触发","空间归属","P0"),(5,"metering_point_id","活动数据计量点编号","string","离散","平台唯一","模块1/计量台账","变更触发","数据追溯","P0"),(6,"activity_interval_start","活动数据时段起点","datetime","离散","15min/月边界","计量平台","15min/月","时间匹配","P0"),(7,"grid_import_energy_kwh","电网购入电量","float","连续","非负","关口电表","15min/月","范围二活动量","P0"),(8,"grid_export_energy_kwh","向电网送出电量","float","连续","非负","关口电表","15min/月","能量闭合","P0"),(9,"pv_self_consumed_energy_kwh","光伏自发自用电量","float","连续","白天出现","模块5/电表","15min/月","绿电构成","P0"),(10,"storage_charge_energy_kwh","储能充电电量","float","连续","非负","BESS电表","15min/月","能量闭合","P0"),(11,"storage_discharge_energy_kwh","储能放电电量","float","连续","非负","BESS电表","15min/月","能量闭合","P0"),(12,"contract_green_energy_mwh","合同确认绿电量","float","连续","结算期冻结","模块6","月/结算","市场法输入","P0"),(13,"retired_certificate_energy_mwh","已核销绿证电量","float","连续","核销事件阶跃","模块6","事件/月","权益上限","P0"),(14,"energy_balance_residual_kwh","边界能量闭合残差","float","连续","正常围绕0","核算引擎","15min/月","质量控制","P0"),(15,"activity_quality_code","活动数据质量码","enum","离散","GOOD/MISSING/ESTIMATED/CORRECTED","数据质量服务","每时段","审计","P0"),(16,"emission_factor_id","排放因子编号","string","离散","数据库内唯一","因子库","发布/更新","因子引用","P0"),(17,"emission_factor_name","排放因子名称","string","离散","官方/供应商命名","因子库","发布/更新","解释","P0"),(18,"emission_factor_method","因子适用方法","enum","离散","LOCATION/CONTRACT/SUPPLIER/RESIDUAL/MARGINAL","因子库","发布/更新","口径控制","P0"),(19,"emission_factor_gas","温室气体类别","enum","离散","CO2/CH4/N2O/CO2e","因子库","发布/更新","气体分解","P0"),(20,"emission_factor_value","排放因子数值","float","连续","非负","官方数据库/供应商","发布/更新","计算核心","P0"),(21,"emission_factor_unit","排放因子单位","string","离散","kgCO2e/kWh等","因子库","发布/更新","单位换算","P0"),(22,"emission_factor_geography","因子地理范围","string","离散","全国/区域/省/供应商","因子库","发布/更新","区域匹配","P0"),(23,"emission_factor_year","因子代表年份","int","离散","YYYY","因子库","年度","期间匹配","P0"),(24,"emission_factor_valid_from","因子生效日","date","离散","自然日","因子库","发布/更新","版本选择","P0"),(25,"emission_factor_valid_to","因子失效日","date","离散","日期/开放结束","因子库","发布/更新","版本选择","P0"),(26,"emission_factor_source_uri","因子来源链接","string","离散","官方页面/文件URI","因子库","发布/更新","来源审计","P0"),(27,"emission_factor_version","因子版本","string","离散","发布批次唯一","因子库","发布/更新","计算复现","P0"),(28,"accounting_method","核算方法","enum","离散","LOCATION_BASED/MARKET_BASED","核算任务","每次计算","双轨区分","P0"),(29,"eligible_green_energy_mwh","符合声明规则的绿色电量","float","连续","受负荷/证书/期间约束","分配引擎","月/报告期","市场法","P0"),(30,"unmatched_load_energy_mwh","未被合格权益覆盖的负荷电量","float","连续","负荷减合格分配","分配引擎","月/报告期","残余因子","P0"),(31,"location_based_emission_tco2e","位置法范围二排放","float","连续","非负","核算引擎","月/报告期","正式结果","P0"),(32,"market_based_emission_tco2e","市场法范围二排放","float","连续","非负","核算引擎","月/报告期","正式结果","P0"),(33,"marginal_avoided_emission_tco2e","边际避免排放估算","float","连续","情景量","优化分析","15min/情景","决策分析","P1"),(34,"green_electricity_ratio_pct","绿色用电占比","float","连续","0-100","核算引擎","月/报告期","目标跟踪","P0"),(35,"electricity_carbon_intensity_kgco2e_kwh","用电碳强度","float","连续","非负","核算引擎","15min/月","强度监视","P0"),(36,"claim_allocation_id","权益分配编号","string","离散","逐笔唯一","分配引擎","分配事件","唯一性","P0"),(37,"allocated_green_energy_mwh","本笔分配绿电量","float","连续","不超负荷和余额","分配引擎","分配事件","余额控制","P0"),(38,"calculation_id","核算运行编号","string","离散","每次运行唯一","核算引擎","每次计算","追溯","P0"),(39,"calculation_formula_version","计算公式版本","string","离散","规则发布时递增","规则库","每次计算","复现","P0"),(40,"carbon_ledger_entry_id","碳账分录编号","string","离散","逐笔唯一","碳账本","事件","审计","P0"),(41,"source_snapshot_hash","输入快照哈希","string","离散","SHA-256","核算服务","每次计算","防篡改","P0"),(42,"assurance_status","审验状态","enum","离散","DRAFT/REVIEWED/ASSURED/REJECTED","审计工作流","事件","报告控制","P0"),(43,"wind_self_consumed_energy_kwh","风电自发自用电量","float","连续","可跨昼夜","风电关口表/模块5","15min/月","绿电构成/范围二边界","P0")
]


def dictionary_records() -> list[dict]:
    keys = ["seq","name","meaning","type","continuity","domain","source","frequency","function","priority"]
    return [dict(zip(keys, item)) for item in DATA_DICTIONARY]


SOURCE_MANIFEST = [
    {"name":"2023年电力二氧化碳排放因子","publisher":"生态环境部、国家统计局","kind":"官方公开数据","access":"公告附件PDF直接下载；将全国、区域、省级及扣除市场化非化石电量因子整理为版本化记录。","license_note":"政府公开信息；保留原链接、文号、发布日期，不改变数值。","url":"https://www.mee.gov.cn/xxgk2018/xxgk/xxgk01/202512/t20251231_1139517.html","accessed_at":"2026-08-20"},
    {"name":"2024年全国电力碳足迹因子","publisher":"生态环境部、国家统计局、国家能源局","kind":"官方公开数据","access":"公告附件PDF直接下载；仅作为产品碳足迹参考，不用于默认范围二清单。","license_note":"政府公开信息；保留来源和口径。","url":"https://www.mee.gov.cn/xxgk2018/xxgk/xxgk01/202510/t20251024_1130734.html","accessed_at":"2026-08-20"},
    {"name":"可再生能源绿色电力证书管理实施细则（试行）","publisher":"国家能源局","kind":"现行政策","access":"国家能源局官网公开正文。","license_note":"政策引用；Demo仅实现校验逻辑，不连接国家绿证系统。","url":"https://www.nea.gov.cn/20260107/9a905f263a8b4aa4a06e1a96855cc8eb/c.html","accessed_at":"2026-08-20"},
    {"name":"GHG Protocol Scope 2 Guidance","publisher":"GHG Protocol","kind":"国际方法指南","access":"官网下载公开PDF。","license_note":"仅依据方法进行独立实现，不复制大段原文。","url":"https://ghgprotocol.org/scope-2-guidance","accessed_at":"2026-08-20"},
    {"name":"演示计量、合同和绿证数据","publisher":"本项目","kind":"确定性仿真","access":"由固定三角函数与公开参数生成，无随机抽样，同一输入可得到完全一致的结果。","license_note":"不代表任何真实企业、场址、租户或绿证账户。","url":"urn:simulation:module7","accessed_at":"2026-08-20"},
]


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "module7-carbon-ledger-api", "formula_version": FORMULA_VERSION}


@app.get("/api/bootstrap")
def bootstrap() -> dict:
    init_db()
    with closing(connect()) as conn:
        boundaries = list_boundaries(conn)
        factors = [row_dict(row) for row in conn.execute("SELECT * FROM emission_factor ORDER BY method, geography, factor_year DESC")]
        latest = conn.execute("SELECT calculation_id FROM emission_calculation ORDER BY id DESC LIMIT 1").fetchone()
        if not latest:
            payload = calculation_payload(conn, CalculationRequest())
            latest_id = persist_calculation(conn, payload)
        else:
            latest_id = latest["calculation_id"]
        calculation = get_calculation(conn, latest_id)
    return {"boundaries": boundaries, "factors": factors, "calculation": calculation, "data_dictionary": dictionary_records(), "sources": SOURCE_MANIFEST, "default_request": CalculationRequest().model_dump()}


def list_boundaries(conn: sqlite3.Connection) -> list[dict]:
    records = []
    for row in conn.execute("SELECT * FROM accounting_boundary ORDER BY boundary_id, version DESC"):
        item = row_dict(row)
        item["sites"] = json.loads(item.pop("sites_json"))
        records.append(item)
    return records


@app.get("/api/boundaries")
def boundaries() -> list[dict]:
    with closing(connect()) as conn:
        return list_boundaries(conn)


@app.post("/api/boundaries", status_code=201)
def add_boundary_version(body: BoundaryCreate) -> dict:
    with closing(connect()) as conn:
        current = conn.execute("SELECT COALESCE(MAX(version),0) FROM accounting_boundary WHERE boundary_id=?", (body.boundary_id,)).fetchone()[0]
        version = int(current) + 1
        sites = body.sites or SITES
        conn.execute("INSERT INTO accounting_boundary VALUES (?,?,?,?,?,?,?,?)", (body.boundary_id, version, body.reporting_entity_id, body.name, body.valid_from, body.valid_to, json.dumps(sites, ensure_ascii=False), now_iso()))
        conn.commit()
        return {"boundary_id": body.boundary_id, "version": version, "message": "已追加边界版本；历史版本未覆盖。"}


@app.get("/api/factors")
def factors(method: str | None = Query(None)) -> list[dict]:
    with closing(connect()) as conn:
        if method:
            rows = conn.execute("SELECT * FROM emission_factor WHERE method=? ORDER BY factor_year DESC", (method,))
        else:
            rows = conn.execute("SELECT * FROM emission_factor ORDER BY method, geography, factor_year DESC")
        return [row_dict(row) for row in rows]


@app.post("/api/factors", status_code=201)
def add_factor(body: FactorCreate) -> dict:
    with closing(connect()) as conn:
        try:
            conn.execute("INSERT INTO emission_factor VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (body.factor_id, body.version, body.name, body.method, body.gas, body.value, body.unit, body.geography, body.factor_year, body.valid_from, body.valid_to, body.source_uri, body.source_kind, int(body.is_simulated), now_iso()))
            conn.commit()
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="相同因子编号和版本已存在") from exc
    return {"factor_id": body.factor_id, "version": body.version, "message": "因子版本已追加。"}


@app.get("/api/activities")
def activities(boundary_id: str = "BND-SH-DC", boundary_version: int = 1) -> list[dict]:
    with closing(connect()) as conn:
        return [row_dict(row) for row in conn.execute("SELECT * FROM energy_activity WHERE boundary_id=? AND boundary_version=? ORDER BY period,site_id", (boundary_id,boundary_version))]


@app.post("/api/allocations/validate")
def allocation_validation(body: AllocationPreview) -> dict:
    with closing(connect()) as conn:
        return validate_allocation(conn, body.request)


@app.post("/api/calculations", status_code=201)
def create_calculation(body: CalculationRequest) -> dict:
    with closing(connect()) as conn:
        payload = calculation_payload(conn, body)
        calculation_id = persist_calculation(conn, payload)
        return get_calculation(conn, calculation_id)


@app.get("/api/calculations/latest")
def latest_calculation() -> dict:
    with closing(connect()) as conn:
        row = conn.execute("SELECT calculation_id FROM emission_calculation ORDER BY id DESC LIMIT 1").fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="尚无核算批次")
        return get_calculation(conn, row["calculation_id"])


@app.get("/api/calculations/{calculation_id}")
def read_calculation(calculation_id: str) -> dict:
    with closing(connect()) as conn:
        return get_calculation(conn, calculation_id)


@app.get("/api/ledger")
def ledger(calculation_id: str | None = None) -> list[dict]:
    with closing(connect()) as conn:
        if calculation_id:
            rows = conn.execute("SELECT * FROM carbon_ledger WHERE calculation_id=? ORDER BY created_at,ledger_entry_id", (calculation_id,))
        else:
            rows = conn.execute("SELECT * FROM carbon_ledger ORDER BY created_at DESC,ledger_entry_id LIMIT 500")
        return [row_dict(row) for row in rows]


@app.post("/api/ledger/{entry_id}/reverse", status_code=201)
def reverse_ledger_entry(entry_id: str) -> dict:
    with closing(connect()) as conn:
        source = conn.execute("SELECT * FROM carbon_ledger WHERE ledger_entry_id=?", (entry_id,)).fetchone()
        if not source:
            raise HTTPException(status_code=404, detail="未找到原分录")
        if conn.execute("SELECT 1 FROM carbon_ledger WHERE reversal_of=?", (entry_id,)).fetchone():
            raise HTTPException(status_code=409, detail="该分录已冲销")
        reversal_id = f"REV-{uuid4().hex[:12].upper()}"
        hash_value = canonical_hash({"reversal_of": entry_id, "amount": -source["emission_tco2e"], "calculation_id": source["calculation_id"]})
        conn.execute("INSERT INTO carbon_ledger VALUES (?,?,?,?,?,?,?,?,?,?)", (reversal_id, source["calculation_id"], "REVERSAL", source["accounting_method"], source["period"], source["site_id"], -source["emission_tco2e"], entry_id, hash_value, now_iso()))
        conn.commit()
        return {"ledger_entry_id": reversal_id, "reversal_of": entry_id, "message": "已追加反向分录，原分录保持不变。"}


@app.get("/api/calculations/{calculation_id}/export.csv")
def export_csv(calculation_id: str) -> StreamingResponse:
    with closing(connect()) as conn:
        calc = get_calculation(conn, calculation_id)
    output = io.StringIO()
    fields = list(calc["monthly"][0].keys())
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    writer.writerows(calc["monthly"])
    filename = f"module7_{calculation_id}.csv"
    return StreamingResponse(iter(["\ufeff" + output.getvalue()]), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f"attachment; filename={filename}"})


@app.get("/api/calculations/{calculation_id}/audit.json")
def export_audit(calculation_id: str) -> JSONResponse:
    with closing(connect()) as conn:
        calc = get_calculation(conn, calculation_id)
    return JSONResponse(content=calc, headers={"Content-Disposition": f"attachment; filename=module7_audit_{calculation_id}.json"})


@app.get("/api/data-dictionary")
def data_dictionary() -> list[dict]:
    return dictionary_records()


@app.get("/api/sources")
def sources() -> list[dict]:
    return SOURCE_MANIFEST
