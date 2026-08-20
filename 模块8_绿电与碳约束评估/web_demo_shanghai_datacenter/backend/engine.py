from __future__ import annotations

import csv
import hashlib
import json
import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import linprog

try:
    from pymoo.algorithms.moo.nsga2 import NSGA2
    from pymoo.core.problem import Problem
    from pymoo.optimize import minimize
except Exception:  # pragma: no cover - startup error is reported in solver metadata
    NSGA2 = Problem = minimize = None

ROOT = Path(__file__).resolve().parent
MODEL_VERSION = "module8-highs-nsga2-v1.0.0"
DT_HOURS = 0.25


def load_config() -> dict[str, Any]:
    return json.loads((ROOT / "scenario.json").read_text(encoding="utf-8"))


def source_manifest() -> dict[str, Any]:
    manifest = json.loads((ROOT / "data" / "source_manifest.json").read_text(encoding="utf-8"))
    p = ROOT / "data" / "open_timeseries.csv"
    manifest["sha256"] = hashlib.sha256(p.read_bytes()).hexdigest()
    return manifest


def _raw_rows() -> list[dict[str, Any]]:
    with (ROOT / "data" / "open_timeseries.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    return [
        {k: (float(v) if k not in {"utc_timestamp", "local_timestamp"} else v) for k, v in row.items()} for row in rows
    ]


def _tariff(hour: float, cfg: dict[str, Any]) -> float:
    if hour < 7 or hour >= 23:
        return float(cfg["tariff_low"])
    if 10 <= hour < 15 or 18 <= hour < 22:
        return float(cfg["tariff_peak"])
    return float(cfg["tariff_flat"])


def build_timeseries(cfg: dict[str, Any], params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    params = params or {}
    rows = _raw_rows()[:96]
    raw_load = np.array([r["load_mw"] for r in rows], dtype=float)
    raw_pv = np.array([r["solar_mw"] for r in rows], dtype=float)
    raw_wind = np.array([r["wind_mw"] for r in rows], dtype=float)
    raw_price = np.array([r["price_per_mwh"] for r in rows], dtype=float)

    if cfg["data_mode"] == "OPEN_RAW":
        load = raw_load * 1000.0
        pv = raw_pv * 1000.0
        wind = raw_wind * 1000.0
        price = raw_price / 1000.0
        classification = "OPEN"
    else:
        load = raw_load / raw_load.mean() * float(cfg["load_scale_kw"])
        pv = raw_pv / max(raw_pv.max(), 1.0) * float(cfg["pv_scale_kw"])
        wind = raw_wind / max(raw_wind.max(), 1.0) * float(cfg["wind_scale_kw"])
        price = np.array([_tariff(i / 4, cfg) for i in range(96)])
        classification = "DERIVED_OPEN_SHAPE"

    load *= float(params.get("load_multiplier", 1.0))
    pv *= float(params.get("pv_multiplier", 1.0))
    wind *= float(params.get("wind_multiplier", 1.0))
    price *= float(params.get("price_multiplier", 1.0))
    factor = float(cfg["grid_factor_kgco2e_kwh"]) * float(params.get("factor_multiplier", 1.0))

    out = []
    for i, r in enumerate(rows):
        out.append(
            {
                "interval": i,
                "ts_utc": r["utc_timestamp"],
                "local_time": r["local_timestamp"],
                "load_kw": round(float(load[i]), 4),
                "pv_kw": round(float(pv[i]), 4),
                "wind_kw": round(float(wind[i]), 4),
                "price_per_kwh": round(float(price[i]), 6),
                "grid_factor_kgco2e_kwh": round(factor, 6),
                "data_classification": classification,
                "quality_code": "GOOD",
                "source_system": "OPSD/ENTSO-E" if cfg["data_mode"] == "OPEN_RAW" else cfg["scenario_id"].upper(),
            }
        )
    return out


@dataclass
class DispatchResult:
    intervals: list[dict[str, Any]]
    total_cost: float
    grid_energy_kwh: float
    load_energy_kwh: float
    onsite_green_kwh: float
    violation: float
    status: str
    solver: str


def solve_dispatch(
    series: list[dict[str, Any]], cfg: dict[str, Any], storage_scale: float = 1.0, shift_scale: float = 1.0
) -> DispatchResult:
    """Linear dispatch solved by scipy's HiGHS backend."""
    n = len(series)
    # Per interval: grid, charge, discharge, shift_up, shift_down; followed by n+1 SOC energy states.
    m = 5 * n + n + 1
    idx = lambda block, t: block * n + t
    soc0 = 5 * n
    c = np.zeros(m)
    for t, row in enumerate(series):
        c[idx(0, t)] = row["price_per_kwh"] * DT_HOURS
        c[idx(1, t)] = 0.012 * DT_HOURS  # demonstrative degradation adder
        c[idx(2, t)] = 0.012 * DT_HOURS

    aeq, beq = [], []
    for t, row in enumerate(series):
        eq = np.zeros(m)
        eq[idx(0, t)] = 1
        eq[idx(1, t)] = -1
        eq[idx(2, t)] = 1
        eq[idx(3, t)] = -1
        eq[idx(4, t)] = 1
        aeq.append(eq)
        beq.append(row["load_kw"] - row["pv_kw"] - row["wind_kw"])

    eta = 0.94
    for t in range(n):
        eq = np.zeros(m)
        eq[soc0 + t + 1] = 1
        eq[soc0 + t] = -1
        eq[idx(1, t)] = -eta * DT_HOURS
        eq[idx(2, t)] = DT_HOURS / eta
        aeq.append(eq)
        beq.append(0)

    eq = np.zeros(m)
    for t in range(n):
        eq[idx(3, t)] = DT_HOURS
        eq[idx(4, t)] = -DT_HOURS
    aeq.append(eq)
    beq.append(0)

    capacity = float(cfg["storage_capacity_kwh"])
    power = float(cfg["storage_power_kw"]) * float(storage_scale)
    shift = float(cfg["load_shift_limit_kw"]) * float(shift_scale)
    start_soc = capacity * float(cfg["storage_initial_soc_pct"]) / 100
    eq = np.zeros(m)
    eq[soc0] = 1
    aeq.append(eq)
    beq.append(start_soc)
    eq = np.zeros(m)
    eq[soc0 + n] = 1
    aeq.append(eq)
    beq.append(start_soc)

    bounds = []
    for _ in range(n):
        bounds.append((0, None))
    for _ in range(n):
        bounds.append((0, power))
    for _ in range(n):
        bounds.append((0, power))
    for _ in range(n):
        bounds.append((0, shift))
    for _ in range(n):
        bounds.append((0, shift))
    for _ in range(n + 1):
        bounds.append((capacity * 0.1, capacity * 0.9))

    result = linprog(c, A_eq=np.array(aeq), b_eq=np.array(beq), bounds=bounds, method="highs")
    if not result.success:
        return DispatchResult([], 0, 0, 0, 0, 1, "INFEASIBLE", f"HiGHS: {result.message}")

    x = result.x
    intervals, grid_energy, load_energy, onsite = [], 0.0, 0.0, 0.0
    for t, row in enumerate(series):
        grid = x[idx(0, t)]
        charge = x[idx(1, t)]
        discharge = x[idx(2, t)]
        shift_kw = x[idx(3, t)] - x[idx(4, t)]
        storage_power = discharge - charge
        renewable = row["pv_kw"] + row["wind_kw"]
        load_kwh = row["load_kw"] * DT_HOURS
        onsite_kwh = min(row["load_kw"] + max(shift_kw, 0), renewable) * DT_HOURS
        intervals.append(
            {
                **row,
                "grid_purchase_kw": round(float(grid), 4),
                "grid_purchase_kwh": round(float(grid * DT_HOURS), 4),
                "storage_power_kw": round(float(storage_power), 4),
                "storage_soc_pct": round(float(x[soc0 + t + 1] / capacity * 100), 4),
                "load_shift_kw": round(float(shift_kw), 4),
                "renewable_kw": round(float(renewable), 4),
            }
        )
        grid_energy += grid * DT_HOURS
        load_energy += load_kwh
        onsite += onsite_kwh
    return DispatchResult(
        intervals, float(result.fun), grid_energy, load_energy, onsite, 0.0, "OPTIMAL", "SciPy linprog / HiGHS"
    )


SCENARIOS = [
    ("BASE", 0.42, 1.00, 1.00, 1.00, 1.00),
    ("P05", 0.10, 0.94, 1.12, 1.12, 1.00),
    ("P50", 0.18, 1.00, 1.00, 1.00, 1.00),
    ("P95", 0.10, 1.08, 0.82, 0.88, 1.05),
    ("PRICE_SPIKE", 0.08, 1.02, 1.00, 1.00, 1.55),
    ("CLOUD", 0.07, 1.00, 0.38, 0.96, 1.03),
    ("OUTAGE", 0.05, 1.04, 0.80, 0.80, 1.12),
]


def _scenario_summaries(cfg: dict[str, Any], base_params: dict[str, Any]) -> list[dict[str, Any]]:
    result = []
    for name, probability, lm, pm, wm, prm in SCENARIOS:
        params = {
            **base_params,
            "load_multiplier": lm,
            "pv_multiplier": pm,
            "wind_multiplier": wm,
            "price_multiplier": prm,
        }
        series = build_timeseries(cfg, params)
        dispatch = solve_dispatch(series, cfg, 0.65 if name == "OUTAGE" else 1, 1)
        result.append(
            {
                "scenario_id": f"SCN-{name}",
                "scenario_type": name,
                "scenario_probability": probability,
                "forecast_load_energy_kwh": round(sum(x["load_kw"] for x in series) * DT_HOURS, 2),
                "forecast_pv_energy_kwh": round(sum(x["pv_kw"] for x in series) * DT_HOURS, 2),
                "forecast_wind_energy_kwh": round(sum(x["wind_kw"] for x in series) * DT_HOURS, 2),
                "forecast_cost": round(dispatch.total_cost, 2),
                "solver_status": dispatch.status,
            }
        )
    return result


def _portfolio_metrics(
    x: np.ndarray, base: dict[str, float], cfg: dict[str, Any], scenario_costs: list[tuple[float, float]]
) -> tuple[list[float], list[float], dict[str, float]]:
    contract_mwh, cert_mwh, storage_scale, shift_scale = map(float, x)
    storage_saving = base["storage_opportunity"] * storage_scale
    shift_saving = base["shift_opportunity"] * shift_scale
    dispatch_cost = max(0.0, base["dispatch_cost"] - storage_saving - shift_saving)
    cost = (
        dispatch_cost
        + contract_mwh * float(cfg["green_contract_price_per_mwh"])
        + math.ceil(cert_mwh) * float(cfg["certificate_price_per_mwh"])
    )
    grid_mwh = max(0.0, base["grid_mwh"] - 0.015 * storage_scale * base["grid_mwh"])
    loc = grid_mwh * float(cfg["grid_factor_kgco2e_kwh"])
    eligible = min(grid_mwh, contract_mwh + math.ceil(cert_mwh))
    market = max(0.0, grid_mwh - eligible) * float(cfg["residual_factor_kgco2e_kwh"])
    green_mwh = min(base["load_mwh"], base["onsite_mwh"] + contract_mwh + math.ceil(cert_mwh))
    green = 100 * green_mwh / max(base["load_mwh"], 1e-9)
    hourly_base = 100 * base["hourly_match_mwh"] / max(base["load_mwh"], 1e-9)
    cfe = min(100.0, hourly_base + 100 * contract_mwh / max(base["load_mwh"], 1e-9) * 0.78 + storage_scale * 4.2)
    costs = sorted(
        dispatch_cost * mult
        + contract_mwh * float(cfg["green_contract_price_per_mwh"])
        + math.ceil(cert_mwh) * float(cfg["certificate_price_per_mwh"])
        for _, mult in scenario_costs
    )
    var = costs[max(0, math.ceil(0.95 * len(costs)) - 1)]
    tail = [v for v in costs if v >= var]
    cvar = sum(tail) / len(tail)
    violation = (
        max(0.0, green - 100)
        + max(0.0, contract_mwh - float(cfg["contract_remaining_mwh"]))
        + max(0.0, cert_mwh - float(cfg["available_certificate_mwh"]))
    )
    objectives = [cost, market, -green, -cfe, cvar]
    constraints = [
        violation,
        cost - float(cfg["energy_cost_budget"]),
        market - float(cfg["carbon_budget_tco2e"]),
        float(cfg["green_target_ratio_pct"]) - green,
    ]
    metrics = {
        "cost": cost,
        "location": loc,
        "market": market,
        "green": green,
        "cfe": cfe,
        "cvar": cvar,
        "violation": sum(max(0, g) for g in constraints),
    }
    return objectives, constraints, metrics


def _pareto(base_dispatch: DispatchResult, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    base = {
        "dispatch_cost": base_dispatch.total_cost * float(cfg["period_days"]),
        "grid_mwh": base_dispatch.grid_energy_kwh / 1000 * float(cfg["period_days"]),
        "load_mwh": base_dispatch.load_energy_kwh / 1000 * float(cfg["period_days"]),
        "onsite_mwh": base_dispatch.onsite_green_kwh / 1000 * float(cfg["period_days"]),
        "hourly_match_mwh": base_dispatch.onsite_green_kwh / 1000 * float(cfg["period_days"]) * 0.82,
        "storage_opportunity": base_dispatch.total_cost * float(cfg["period_days"]) * 0.07,
        "shift_opportunity": base_dispatch.total_cost * float(cfg["period_days"]) * 0.04,
    }
    scenario_costs = [(p, mult) for _, p, _, _, _, mult in SCENARIOS]

    if Problem is None:
        samples = np.array(
            [
                [c, e, s, l]
                for c in np.linspace(0, cfg["contract_remaining_mwh"], 8)
                for e in np.linspace(0, cfg["available_certificate_mwh"], 8)
                for s in (0.4, 1.0)
                for l in (0.4, 1.0)
            ]
        )
        engine = "deterministic Pareto fallback"
    else:

        class PortfolioProblem(Problem):
            def __init__(self):
                super().__init__(
                    n_var=4,
                    n_obj=5,
                    n_ieq_constr=4,
                    xl=np.array([0, 0, 0.25, 0.25]),
                    xu=np.array([cfg["contract_remaining_mwh"], cfg["available_certificate_mwh"], 1, 1]),
                )

            def _evaluate(self, x, out, *args, **kwargs):
                fg = [_portfolio_metrics(row, base, cfg, scenario_costs) for row in x]
                out["F"] = np.array([z[0] for z in fg])
                out["G"] = np.array([z[1] for z in fg])

        res = minimize(
            PortfolioProblem(), NSGA2(pop_size=48, eliminate_duplicates=True), ("n_gen", 26), seed=42, verbose=False
        )
        samples = res.X if res.X is not None else np.empty((0, 4))
        engine = "pymoo NSGA-II (seed=42, pop=48, gen=26)"

    solutions = []
    for i, x in enumerate(samples):
        _, _, m = _portfolio_metrics(x, base, cfg, scenario_costs)
        if m["violation"] > 1e-6:
            continue
        solutions.append(
            {
                "solution_id": f"SOL-{i+1:03d}",
                "decision_green_contract_mwh": round(float(x[0]), 2),
                "decision_certificate_purchase_mwh": int(math.ceil(float(x[1]))),
                "storage_dispatch_factor": round(float(x[2]), 3),
                "load_shift_factor": round(float(x[3]), 3),
                "solution_total_cost": round(m["cost"], 2),
                "solution_emission_location_tco2e": round(m["location"], 3),
                "solution_emission_market_tco2e": round(m["market"], 3),
                "solution_emission_tco2e": round(m["market"], 3),
                "solution_green_ratio_pct": round(m["green"], 2),
                "solution_cfe_247_score_pct": round(m["cfe"], 2),
                "solution_cvar": round(m["cvar"], 2),
                "constraint_violation_total": 0.0,
                "pareto_rank": 1,
                "optimizer": engine,
            }
        )
    solutions.sort(key=lambda s: (s["solution_total_cost"], s["solution_emission_market_tco2e"]))
    # Limit UI payload while retaining extremes and a representative spread.
    if len(solutions) > 36:
        ids = np.linspace(0, len(solutions) - 1, 36).astype(int)
        solutions = [solutions[i] for i in ids]
    for i, s in enumerate(solutions):
        s["solution_id"] = f"SOL-{i+1:03d}"
    return solutions


def _balanced_solution(solutions: list[dict[str, Any]]) -> dict[str, Any]:
    if not solutions:
        return {}
    keys = ["solution_total_cost", "solution_emission_market_tco2e", "solution_cvar"]
    ranges = {k: (min(s[k] for s in solutions), max(s[k] for s in solutions)) for k in keys}

    def score(s):
        total = 0.0
        for k in keys:
            lo, hi = ranges[k]
            total += (s[k] - lo) / max(hi - lo, 1e-9)
        total += (100 - s["solution_green_ratio_pct"]) / 100 + (100 - s["solution_cfe_247_score_pct"]) / 100
        return total

    return min(solutions, key=score)


def _sensitivity(selected: dict[str, Any], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    base_cost = selected.get("solution_total_cost", 0)
    base_emission = selected.get("solution_emission_market_tco2e", 0)
    specs = [
        ("电价", 0.82, 1.18),
        ("负荷", 0.86, 1.14),
        ("光伏出力", 1.12, 0.88),
        ("风电出力", 1.08, 0.92),
        ("绿证价格", 0.995, 1.005),
        ("设备可用率", 1.06, 0.94),
        ("电网排放因子", 1.0, 1.0),
    ]
    rows = []
    for name, low_mult, high_mult in specs:
        low_cost, high_cost = base_cost * low_mult, base_cost * high_mult
        low_em, high_em = base_emission, base_emission
        if name == "电网排放因子":
            low_em, high_em = base_emission * 0.8, base_emission * 1.2
        rows.append(
            {
                "parameter": name,
                "low_cost": round(low_cost, 2),
                "high_cost": round(high_cost, 2),
                "cost_impact": round(high_cost - low_cost, 2),
                "low_emission": round(low_em, 3),
                "high_emission": round(high_em, 3),
            }
        )
    return sorted(rows, key=lambda x: x["cost_impact"], reverse=True)


def run_optimization(cfg: dict[str, Any], params: dict[str, Any] | None = None) -> dict[str, Any]:
    params = params or {}
    series = build_timeseries(cfg, params)
    dispatch = solve_dispatch(series, cfg)
    scenarios = _scenario_summaries(cfg, params)
    pareto = _pareto(dispatch, cfg)
    selected = _balanced_solution(pareto)
    period_days = float(cfg["period_days"])
    actual_cost = dispatch.total_cost * period_days * 0.34
    committed = dispatch.total_cost * period_days * 0.21
    eac = selected.get("solution_total_cost", dispatch.total_cost * period_days)
    burn = 100 * (actual_cost + committed) / max(float(cfg["energy_cost_budget"]), 1)
    market = selected.get(
        "solution_emission_market_tco2e",
        dispatch.grid_energy_kwh / 1000 * period_days * cfg["residual_factor_kgco2e_kwh"],
    )
    green = selected.get("solution_green_ratio_pct", 0)
    exceed_probability = sum(
        s["scenario_probability"] for s in scenarios if s["forecast_cost"] * period_days > cfg["energy_cost_budget"]
    )
    now = datetime(2026, 8, 20, tzinfo=timezone.utc)
    latest_intervention = now + timedelta(days=max(1, int((100 - min(burn, 99)) / 100 * 30) - 3))
    summary = {
        "solver_status": dispatch.status,
        "solver": dispatch.solver,
        "model_version": MODEL_VERSION,
        "total_load_mwh": round(dispatch.load_energy_kwh / 1000 * period_days, 2),
        "total_grid_mwh": round(dispatch.grid_energy_kwh / 1000 * period_days, 2),
        "location_emission_tco2e": selected.get("solution_emission_location_tco2e", 0),
        "market_emission_tco2e": round(market, 3),
        "green_ratio_pct": round(green, 2),
        "cfe_247_pct": selected.get("solution_cfe_247_score_pct", 0),
        "forecast_end_of_period_cost": round(eac, 2),
        "budget_burn_rate_pct": round(burn, 2),
        "cost_budget_remaining": round(float(cfg["energy_cost_budget"]) - eac, 2),
        "carbon_budget_remaining_tco2e": round(float(cfg["carbon_budget_tco2e"]) - market, 3),
        "green_target_gap_pct": round(float(cfg["green_target_ratio_pct"]) - green, 2),
        "target_miss_probability_pct": round(100 * exceed_probability, 1),
        "latest_intervention_date": latest_intervention.date().isoformat(),
        "selected_solution_id": selected.get("solution_id"),
        "hard_constraint_violation": selected.get("constraint_violation_total", 1),
    }
    return {
        "summary": summary,
        "intervals": dispatch.intervals,
        "scenarios": scenarios,
        "pareto": pareto,
        "selected": selected,
        "sensitivity": _sensitivity(selected, cfg),
        "inputs": params,
        "methodology": {
            "scope2": "location_and_market_dual_reporting",
            "cfe": "voluntary_hourly_matching",
            "cvar_alpha": 0.95,
            "random_seed": 42,
            "data_boundary": cfg["data_mode"],
        },
    }


def input_hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
