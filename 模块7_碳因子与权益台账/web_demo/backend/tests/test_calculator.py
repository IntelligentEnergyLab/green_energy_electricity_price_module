from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture()
def isolated_db(tmp_path, monkeypatch):
    db_path = tmp_path / "module7_test.sqlite3"
    monkeypatch.setattr(main, "DB_PATH", db_path)
    main.init_db()
    return db_path


def test_official_factor_seed(isolated_db):
    with main.connect() as conn:
        sh = main.factor_value(conn, "LOC-SH-2023", "MEE-2025-47")
        residual = main.factor_value(conn, "RES-CN-2023", "MEE-2025-47")
    assert sh["value"] == pytest.approx(0.5737)
    assert residual["value"] == pytest.approx(0.6096)
    assert sh["source_kind"] == "OFFICIAL"


def test_baseline_dual_accounting_and_balance(isolated_db):
    request = main.CalculationRequest(green_claim_mwh=4200)
    with main.connect() as conn:
        payload = main.calculation_payload(conn, request)
    totals = payload["totals"]
    assert payload["validation"]["valid"] is True
    assert totals["eligible_green_mwh"] == pytest.approx(4200, abs=1e-6)
    assert totals["unmatched_load_mwh"] == pytest.approx(totals["grid_import_mwh"] - 4200)
    assert totals["location_emission_tco2e"] == pytest.approx(totals["grid_import_mwh"] * 0.5737)
    assert totals["market_emission_tco2e"] == pytest.approx(totals["unmatched_load_mwh"] * 0.6096)
    assert abs(totals["balance_residual_mwh"]) < 1e-8
    assert 0 < totals["green_ratio_pct"] < 100


@pytest.mark.parametrize("scenario,code", [
    ("DUPLICATE", "DUPLICATE_RETIREMENT"),
    ("CROSS_YEAR", "VINTAGE_MISMATCH"),
    ("OVER_ALLOCATE", "CLAIM_EXCEEDS_LOAD"),
])
def test_invalid_claim_scenarios_are_blocked(isolated_db, scenario, code):
    request = main.CalculationRequest(scenario=scenario)
    with main.connect() as conn:
        validation = main.validate_allocation(conn, request)
    assert validation["valid"] is False
    assert code in {error["code"] for error in validation["errors"]}


def test_snapshot_hash_is_deterministic(isolated_db):
    request = main.CalculationRequest(activity_scale=1.07, green_claim_mwh=3900)
    with main.connect() as conn:
        first = main.calculation_payload(conn, request)
        second = main.calculation_payload(conn, request)
    assert first["source_snapshot_hash"] == second["source_snapshot_hash"]
    assert len(first["source_snapshot_hash"]) == 64


def test_append_only_ledger_and_reversal(isolated_db):
    with main.connect() as conn:
        payload = main.calculation_payload(conn, main.CalculationRequest())
        calculation_id = main.persist_calculation(conn, payload)
        entry = conn.execute("SELECT * FROM carbon_ledger WHERE calculation_id=? LIMIT 1", (calculation_id,)).fetchone()
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE carbon_ledger SET emission_tco2e=0 WHERE ledger_entry_id=?", (entry["ledger_entry_id"],))
    response = main.reverse_ledger_entry(entry["ledger_entry_id"])
    with main.connect() as conn:
        reversal = conn.execute("SELECT * FROM carbon_ledger WHERE ledger_entry_id=?", (response["ledger_entry_id"],)).fetchone()
        original = conn.execute("SELECT * FROM carbon_ledger WHERE ledger_entry_id=?", (entry["ledger_entry_id"],)).fetchone()
    assert reversal["emission_tco2e"] == pytest.approx(-original["emission_tco2e"])
    assert reversal["reversal_of"] == original["ledger_entry_id"]


def test_api_end_to_end_and_exports(isolated_db):
    with TestClient(main.app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        preflight = client.options(
            "/api/bootstrap",
            headers={
                "Origin": "http://127.0.0.1:5177",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers["access-control-allow-origin"] == "http://127.0.0.1:5177"
        bootstrap = client.get("/api/bootstrap")
        assert bootstrap.status_code == 200
        assert len(bootstrap.json()["data_dictionary"]) == 43
        created = client.post("/api/calculations", json={"green_claim_mwh": 3600})
        assert created.status_code == 201
        calc = created.json()
        calc_id = calc["calculation_id"]
        csv_response = client.get(f"/api/calculations/{calc_id}/export.csv")
        audit_response = client.get(f"/api/calculations/{calc_id}/audit.json")
        assert csv_response.status_code == 200
        assert "location_emission_tco2e" in csv_response.text
        assert audit_response.status_code == 200
        assert audit_response.json()["source_snapshot_hash"] == calc["source_snapshot_hash"]


def test_factor_versions_are_appended(isolated_db):
    body = main.FactorCreate(
        factor_id="SUPPLIER-TEST",
        version="V1",
        name="测试供应商因子",
        method="SUPPLIER",
        value=0.22,
        source_uri="urn:test:supplier",
    )
    result = main.add_factor(body)
    assert result["version"] == "V1"
    with main.connect() as conn:
        count = conn.execute("SELECT COUNT(*) FROM emission_factor WHERE factor_id='SUPPLIER-TEST'").fetchone()[0]
    assert count == 1
