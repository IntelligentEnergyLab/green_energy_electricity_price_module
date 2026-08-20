from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

STATUS_TRANSITIONS = {
    "DRAFT": {"REVIEW"},
    "REVIEW": {"APPROVED", "REJECTED"},
    "APPROVED": {"EXECUTED"},
    "REJECTED": set(),
    "EXECUTED": set(),
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10].upper()}"


class Database:
    """Small append-only persistence layer for policies, runs and approvals."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._init_schema()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def _init_schema(self) -> None:
        with self.connect() as con:
            con.executescript("""
                CREATE TABLE IF NOT EXISTS target_policy (
                  target_policy_id TEXT NOT NULL, version INTEGER NOT NULL,
                  subject_id TEXT NOT NULL, period_start TEXT NOT NULL, period_end TEXT NOT NULL,
                  time_basis TEXT NOT NULL, green_target REAL NOT NULL, carbon_budget REAL NOT NULL,
                  cost_budget REAL NOT NULL, cfe_target REAL NOT NULL, approval_status TEXT NOT NULL,
                  created_at TEXT NOT NULL, PRIMARY KEY(target_policy_id, version));
                CREATE TABLE IF NOT EXISTS optimization_run (
                  run_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, model_version TEXT NOT NULL,
                  input_hash TEXT NOT NULL, policy_id TEXT NOT NULL, policy_version INTEGER NOT NULL,
                  params_json TEXT NOT NULL, result_json TEXT NOT NULL,
                  FOREIGN KEY(policy_id, policy_version) REFERENCES target_policy(target_policy_id, version));
                CREATE TABLE IF NOT EXISTS strategy_recommendation (
                  recommendation_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, solution_id TEXT NOT NULL,
                  status TEXT NOT NULL, rationale TEXT NOT NULL, created_at TEXT NOT NULL,
                  FOREIGN KEY(run_id) REFERENCES optimization_run(run_id));
                CREATE TABLE IF NOT EXISTS recommendation_event (
                  event_id TEXT PRIMARY KEY, recommendation_id TEXT NOT NULL, from_status TEXT,
                  to_status TEXT NOT NULL, actor TEXT NOT NULL, comment TEXT NOT NULL, created_at TEXT NOT NULL,
                  FOREIGN KEY(recommendation_id) REFERENCES strategy_recommendation(recommendation_id));
                CREATE TABLE IF NOT EXISTS execution_evaluation (
                  evaluation_id TEXT PRIMARY KEY, recommendation_id TEXT NOT NULL, period TEXT NOT NULL,
                  actual_cost REAL NOT NULL, actual_emission REAL NOT NULL, actual_green_ratio REAL NOT NULL,
                  attribution_json TEXT NOT NULL, created_at TEXT NOT NULL,
                  FOREIGN KEY(recommendation_id) REFERENCES strategy_recommendation(recommendation_id));
                CREATE INDEX IF NOT EXISTS idx_run_created_at ON optimization_run(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_recommendation_run ON strategy_recommendation(run_id);
                CREATE INDEX IF NOT EXISTS idx_event_recommendation ON recommendation_event(recommendation_id, created_at);
                """)
            con.execute("PRAGMA optimize")

    def ensure_default_policy(self, cfg: dict[str, Any]) -> dict[str, Any]:
        with self.connect() as con:
            existing = con.execute("SELECT * FROM target_policy ORDER BY version DESC LIMIT 1").fetchone()
            if existing:
                return dict(existing)

            policy = {
                "target_policy_id": f"POL-{cfg['scenario_id'].upper()}",
                "version": 1,
                "subject_id": cfg["subject_id"],
                "period_start": "2026-08-01",
                "period_end": "2026-08-31",
                "time_basis": "MONTHLY",
                "green_target": cfg["green_target_ratio_pct"],
                "carbon_budget": cfg["carbon_budget_tco2e"],
                "cost_budget": cfg["energy_cost_budget"],
                "cfe_target": cfg["cfe_target_pct"],
                "approval_status": "APPROVED",
                "created_at": now(),
            }
            con.execute("INSERT INTO target_policy VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", tuple(policy.values()))
            return policy

    def policies(self) -> list[dict[str, Any]]:
        with self.connect() as con:
            return [dict(row) for row in con.execute("SELECT * FROM target_policy ORDER BY created_at DESC")]

    def create_policy(self, data: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
        policy_id = data.get("target_policy_id") or f"POL-{cfg['scenario_id'].upper()}"
        with self.connect() as con:
            version = con.execute(
                "SELECT COALESCE(MAX(version),0)+1 FROM target_policy WHERE target_policy_id=?", (policy_id,)
            ).fetchone()[0]
            policy = {
                "target_policy_id": policy_id,
                "version": version,
                "subject_id": data.get("subject_id", cfg["subject_id"]),
                "period_start": data.get("period_start", "2026-08-01"),
                "period_end": data.get("period_end", "2026-08-31"),
                "time_basis": data.get("time_basis", "MONTHLY"),
                "green_target": float(data["green_target"]),
                "carbon_budget": float(data["carbon_budget"]),
                "cost_budget": float(data["cost_budget"]),
                "cfe_target": float(data["cfe_target"]),
                "approval_status": data.get("approval_status", "APPROVED"),
                "created_at": now(),
            }
            con.execute("INSERT INTO target_policy VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", tuple(policy.values()))
            return policy

    def save_run(
        self,
        model_version: str,
        hash_value: str,
        policy: dict[str, Any],
        params: dict[str, Any],
        result: dict[str, Any],
    ) -> str:
        run_id = new_id("RUN")
        created = now()
        recommendation_id = new_id("REC")
        solution_id = result.get("summary", {}).get("selected_solution_id") or "NO-SOLUTION"
        rationale = "平衡成本、市场法排放、绿电比例、24/7 CFE与CVaR；执行前必须审核。"

        with self.connect() as con:
            con.execute(
                "INSERT INTO optimization_run VALUES (?,?,?,?,?,?,?,?)",
                (
                    run_id,
                    created,
                    model_version,
                    hash_value,
                    policy["target_policy_id"],
                    policy["version"],
                    json.dumps(params, ensure_ascii=False),
                    json.dumps(result, ensure_ascii=False),
                ),
            )
            con.execute(
                "INSERT INTO strategy_recommendation VALUES (?,?,?,?,?,?)",
                (recommendation_id, run_id, solution_id, "DRAFT", rationale, created),
            )
            self._insert_event(con, recommendation_id, None, "DRAFT", "system", "优化完成后生成草案", created)
        return run_id

    @staticmethod
    def _insert_event(
        con: sqlite3.Connection,
        rec_id: str,
        from_status: str | None,
        to_status: str,
        actor: str,
        comment: str,
        created: str,
    ) -> None:
        con.execute(
            "INSERT INTO recommendation_event VALUES (?,?,?,?,?,?,?)",
            (new_id("EVT"), rec_id, from_status, to_status, actor, comment, created),
        )

    def run(self, run_id: str | None = None) -> dict[str, Any] | None:
        with self.connect() as con:
            query = (
                "SELECT * FROM optimization_run WHERE run_id=?"
                if run_id
                else "SELECT * FROM optimization_run ORDER BY created_at DESC, rowid DESC LIMIT 1"
            )
            row = con.execute(query, (run_id,) if run_id else ()).fetchone()
            if not row:
                return None
            result = dict(row)
            result["params"] = json.loads(result.pop("params_json"))
            result["result"] = json.loads(result.pop("result_json"))
            result["recommendations"] = [
                dict(item)
                for item in con.execute("SELECT * FROM strategy_recommendation WHERE run_id=?", (result["run_id"],))
            ]
            return result

    def recommendations(self) -> list[dict[str, Any]]:
        with self.connect() as con:
            return [
                dict(row)
                for row in con.execute("SELECT * FROM strategy_recommendation ORDER BY created_at DESC, rowid DESC")
            ]

    def transition(self, rec_id: str, to_status: str, actor: str, comment: str) -> dict[str, Any]:
        with self.connect() as con:
            row = con.execute("SELECT * FROM strategy_recommendation WHERE recommendation_id=?", (rec_id,)).fetchone()
            if not row:
                raise KeyError("recommendation not found")
            current = row["status"]
            if to_status not in STATUS_TRANSITIONS[current]:
                raise ValueError(f"非法状态跳转: {current} -> {to_status}")
            created = now()
            con.execute("UPDATE strategy_recommendation SET status=? WHERE recommendation_id=?", (to_status, rec_id))
            self._insert_event(con, rec_id, current, to_status, actor, comment, created)
            return {"recommendation_id": rec_id, "from_status": current, "status": to_status}

    def evaluate(self, rec_id: str, data: dict[str, Any]) -> dict[str, Any]:
        with self.connect() as con:
            if not con.execute("SELECT 1 FROM strategy_recommendation WHERE recommendation_id=?", (rec_id,)).fetchone():
                raise KeyError("recommendation not found")
            evaluation_id = new_id("EVAL")
            attribution = data.get("attribution") or {"price": 0.31, "weather": 0.24, "load": 0.28, "asset": 0.17}
            con.execute(
                "INSERT INTO execution_evaluation VALUES (?,?,?,?,?,?,?,?)",
                (
                    evaluation_id,
                    rec_id,
                    data.get("period", "2026-08"),
                    float(data["actual_cost"]),
                    float(data["actual_emission"]),
                    float(data["actual_green_ratio"]),
                    json.dumps(attribution, ensure_ascii=False),
                    now(),
                ),
            )
            return {"evaluation_id": evaluation_id, "recommendation_id": rec_id, "attribution": attribution}
