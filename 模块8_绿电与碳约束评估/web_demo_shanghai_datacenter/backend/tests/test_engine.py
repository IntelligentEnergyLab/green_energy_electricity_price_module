from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data_dictionary import dictionary
from engine import build_timeseries, load_config, run_optimization, solve_dispatch


def test_data_dictionary_contains_all_html_fields():
    rows = dictionary()
    assert len([r for r in rows if r["origin"] == "HTML模块8"]) == 48
    assert {r["name"] for r in rows} >= {"solution_emission_location_tco2e", "solution_emission_market_tco2e"}


def test_highs_dispatch_balance_soc_and_energy_shift():
    cfg = load_config()
    series = build_timeseries(cfg)
    solved = solve_dispatch(series, cfg)
    assert solved.status == "OPTIMAL"
    assert len(solved.intervals) == 96
    assert all(10 - 1e-6 <= r["storage_soc_pct"] <= 90 + 1e-6 for r in solved.intervals)
    assert abs(sum(r["load_shift_kw"] for r in solved.intervals) * 0.25) < 1e-2
    for r in solved.intervals:
        lhs = r["grid_purchase_kw"] + r["renewable_kw"] + r["storage_power_kw"]
        rhs = r["load_kw"] + r["load_shift_kw"]
        assert abs(lhs - rhs) < 0.2


def test_run_has_scenarios_pareto_and_dual_scope2():
    result = run_optimization(load_config())
    assert len(result["scenarios"]) == 7
    assert result["pareto"]
    assert all(s["constraint_violation_total"] == 0 for s in result["pareto"])
    assert "location_emission_tco2e" in result["summary"]
    assert "market_emission_tco2e" in result["summary"]
    assert result["methodology"]["cfe"] == "voluntary_hourly_matching"
