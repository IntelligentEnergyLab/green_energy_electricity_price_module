"""Generate reproducible default results and figures for the three Module 8 demos."""

from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[1]
DEMOS = {
    "shanghai_datacenter": "web_demo_shanghai_datacenter",
    "industrial_park": "web_demo_industrial_park",
    "europe_open_data": "web_demo_europe_open_data",
}


def load_engine(key: str, demo: str):
    path = ROOT / demo / "backend" / "engine.py"
    spec = importlib.util.spec_from_file_location(f"engine_{key}", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    assert spec.loader
    spec.loader.exec_module(module)
    return module


def save_dispatch(key: str, result: dict, accent: str) -> None:
    rows = result["intervals"]
    x = [i / 4 for i in range(len(rows))]
    plt.figure(figsize=(10.5, 4.8))
    plt.plot(x, [r["load_kw"] / 1000 for r in rows], label="Load", color="#455a64", linewidth=1.8)
    plt.plot(x, [r["renewable_kw"] / 1000 for r in rows], label="On-site renewable", color=accent, linewidth=1.8)
    plt.plot(x, [r["grid_purchase_kw"] / 1000 for r in rows], label="Grid purchase", color="#4f7cff", linewidth=1.5)
    plt.xlabel("Hour of day")
    plt.ylabel("Power (MW)")
    plt.xlim(0, 24)
    plt.grid(alpha=0.18)
    plt.legend(frameon=False, ncol=3)
    plt.tight_layout()
    plt.savefig(ROOT / "figures" / f"{key}_dispatch.png", dpi=180)
    plt.close()


def save_pareto(key: str, result: dict) -> None:
    rows = result["pareto"]
    costs = [r["solution_total_cost"] / 1_000_000 for r in rows]
    emissions = [r["solution_emission_market_tco2e"] for r in rows]
    colors = [r["solution_green_ratio_pct"] for r in rows]
    plt.figure(figsize=(7.4, 5.2))
    scatter = plt.scatter(costs, emissions, c=colors, cmap="viridis", s=38, alpha=0.88, edgecolors="white", linewidths=0.35)
    selected = result["selected"]
    plt.scatter([selected["solution_total_cost"] / 1_000_000], [selected["solution_emission_market_tco2e"]], marker="*", s=180, color="#ed6a5a", label="Balanced recommendation")
    plt.xlabel("Period cost (million currency units)")
    plt.ylabel("Market-based Scope 2 (tCO2e)")
    plt.grid(alpha=0.18)
    plt.legend(frameon=False)
    cbar = plt.colorbar(scatter)
    cbar.set_label("Green electricity ratio (%)")
    plt.tight_layout()
    plt.savefig(ROOT / "figures" / f"{key}_pareto.png", dpi=180)
    plt.close()


def save_sensitivity(key: str, result: dict) -> None:
    rows = sorted(result["sensitivity"], key=lambda r: abs(r["cost_impact"]))
    label_map = {
        "电价": "Electricity price", "负荷": "Load", "光伏出力": "PV output",
        "风电出力": "Wind output", "绿证价格": "Certificate price",
        "设备可用率": "Asset availability", "电网排放因子": "Grid emission factor",
    }
    labels = [label_map.get(r["parameter"], r["parameter"]) for r in rows]
    values = [r["cost_impact"] / 1_000_000 for r in rows]
    plt.figure(figsize=(8.3, 4.9))
    plt.barh(labels, values, color=["#d99732" if v >= 0 else "#47a987" for v in values])
    plt.axvline(0, color="#546e7a", linewidth=0.8)
    plt.xlabel("High-minus-low cost impact (million currency units)")
    plt.grid(axis="x", alpha=0.16)
    plt.tight_layout()
    plt.savefig(ROOT / "figures" / f"{key}_sensitivity.png", dpi=180)
    plt.close()


def main() -> None:
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "figures").mkdir(exist_ok=True)
    consolidated = []
    for key, demo in DEMOS.items():
        engine = load_engine(key, demo)
        config = engine.load_config()
        result = engine.run_optimization(config)
        payload = {
            "generated_at": "2026-08-20T00:00:00Z",
            "scenario": config,
            "source_manifest": engine.source_manifest(),
            "input_hash": engine.input_hash({"scenario": config, "inputs": {}}),
            "result": result,
        }
        (ROOT / "results" / f"{key}_default_result.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        summary = {"scenario": key, **result["summary"], **result["selected"]}
        consolidated.append(summary)
        with (ROOT / "results" / f"{key}_summary.csv").open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(["field", "value"])
            writer.writerows(summary.items())
        save_dispatch(key, result, config["accent"])
        save_pareto(key, result)
        save_sensitivity(key, result)

    fields = sorted({name for row in consolidated for name in row})
    with (ROOT / "results" / "consolidated_summary.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(consolidated)


if __name__ == "__main__":
    main()
