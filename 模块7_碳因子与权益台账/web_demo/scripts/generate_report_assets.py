from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[1]
MODULE_ROOT = ROOT.parent
BACKEND = ROOT / "backend"
ASSET_DIR = MODULE_ROOT / "研究报告_assets"
DATA_DIR = BACKEND / "data"
sys.path.insert(0, str(BACKEND))

from app import main  # noqa: E402


plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Arial Unicode MS", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def save_figure(name: str) -> None:
    plt.tight_layout()
    plt.savefig(ASSET_DIR / name, dpi=180, bbox_inches="tight", facecolor="#f6faf8")
    plt.close()


def main_run() -> None:
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    main.init_db()
    with main.connect() as conn:
        payload = main.calculation_payload(conn, main.CalculationRequest())
        factors = [main.row_dict(row) for row in conn.execute("SELECT * FROM emission_factor ORDER BY method, geography, factor_year")]

    result = {
        "scenario": "上海数据中心运营边界 · 2026 · 默认合规基线",
        "parameters": payload["request"],
        "totals": payload["totals"],
        "monthly": payload["monthly"],
        "source_snapshot_hash": payload["source_snapshot_hash"],
        "formula_version": payload["formula_version"],
        "notice": "活动量、合同和绿证为确定性仿真；排放因子中 source_kind=OFFICIAL 的记录来自政府公开文件。",
    }
    (DATA_DIR / "default_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    (DATA_DIR / "source_manifest.json").write_text(json.dumps(main.SOURCE_MANIFEST, ensure_ascii=False, indent=2), encoding="utf-8")
    with (DATA_DIR / "emission_factors.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(factors[0].keys()))
        writer.writeheader()
        writer.writerows(factors)

    months = [f"{m:02d}" for m in range(1, 13)]
    agg = defaultdict(lambda: defaultdict(float))
    for row in payload["monthly"]:
        month = row["period"][-2:]
        for key in ["grid_import_mwh", "pv_self_mwh", "wind_self_mwh", "eligible_green_mwh", "unmatched_load_mwh", "location_emission_tco2e", "market_emission_tco2e", "facility_load_mwh", "balance_residual_mwh"]:
            agg[month][key] += row[key]

    plt.figure(figsize=(10.5, 4.8))
    x = range(12)
    plt.bar([i - .18 for i in x], [agg[m]["location_emission_tco2e"] for m in months], width=.36, label="Location-based", color="#1f8aa0")
    plt.bar([i + .18 for i in x], [agg[m]["market_emission_tco2e"] for m in months], width=.36, label="Market-based", color="#e3a84c")
    plt.xticks(list(x), [f"{m}月" for m in months])
    plt.ylabel("tCO2e")
    plt.title("2026年月度范围二排放：位置法与市场法")
    plt.legend(frameon=False, ncol=2)
    plt.grid(axis="y", alpha=.18)
    save_figure("01_双轨排放对比.png")

    plt.figure(figsize=(10.5, 4.8))
    eligible = [agg[m]["eligible_green_mwh"] for m in months]
    unmatched = [agg[m]["unmatched_load_mwh"] for m in months]
    plt.bar(months, eligible, label="已匹配核销权益", color="#42c697")
    plt.bar(months, unmatched, bottom=eligible, label="未匹配购电", color="#d7e2dd")
    plt.ylabel("MWh")
    plt.title("月度购入电量的权益覆盖结构")
    plt.legend(frameon=False, ncol=2)
    plt.grid(axis="y", alpha=.18)
    save_figure("02_权益覆盖结构.png")

    plt.figure(figsize=(10.5, 4.8))
    grid = [agg[m]["grid_import_mwh"] for m in months]
    onsite = [agg[m]["pv_self_mwh"] + agg[m]["wind_self_mwh"] for m in months]
    load = [agg[m]["facility_load_mwh"] for m in months]
    plt.plot(months, grid, marker="o", label="电网购入", color="#1f8aa0")
    plt.plot(months, load, marker="o", label="场址负荷", color="#263d35")
    plt.fill_between(months, onsite, alpha=.35, label="光伏+风电自用", color="#42c697")
    plt.ylabel("MWh")
    plt.title("活动量归集与年度用电结构")
    plt.legend(frameon=False, ncol=3)
    plt.grid(alpha=.18)
    save_figure("03_活动量与能量闭合.png")

    marginal = payload["marginal_profile"]
    indexes = list(range(96))
    factors_y = [row["marginal_factor_kgco2e_kwh"] for row in marginal]
    shifts = [row["shifted_load_mwh"] for row in marginal]
    fig, ax1 = plt.subplots(figsize=(10.5, 4.8))
    ax1.plot(indexes, factors_y, color="#d28c31", label="仿真边际因子")
    ax1.set_ylabel("kgCO2e/kWh")
    ax1.set_xticks([0, 16, 32, 48, 64, 80, 95], ["00:00", "04:00", "08:00", "12:00", "16:00", "20:00", "23:45"])
    ax2 = ax1.twinx()
    ax2.bar(indexes, shifts, color=["#42c697" if value > 0 else "#1f8aa0" for value in shifts], alpha=.45, width=1)
    ax2.set_ylabel("移入为正 / 移出为负（MWh）")
    ax1.set_title(f"边际避免排放情景（仅决策分析）：{payload['totals']['marginal_avoided_emission_tco2e']:.2f} tCO2e")
    ax1.grid(alpha=.18)
    save_figure("04_边际避免排放情景.png")

    print(json.dumps({"assets": 4, "totals": payload["totals"], "hash": payload["source_snapshot_hash"]}, ensure_ascii=False))


if __name__ == "__main__":
    main_run()
