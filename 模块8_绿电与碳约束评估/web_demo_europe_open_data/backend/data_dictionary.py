FIELDS = [
    ("target_policy_id", "string", "目标策略编号"),
    ("target_policy_version", "int", "目标策略版本"),
    ("target_subject_id", "string", "目标适用主体"),
    ("target_period_start", "date", "目标期间起点"),
    ("target_period_end", "date", "目标期间终点"),
    ("green_target_ratio_pct", "float", "绿电比例目标"),
    ("green_target_time_basis", "enum", "绿电目标时间口径"),
    ("carbon_budget_tco2e", "float", "期间碳排预算"),
    ("energy_cost_budget_yuan", "float", "期间电能成本预算"),
    ("cfe_247_target_pct", "float", "24/7 CFE目标"),
    ("scenario_id", "string", "优化情景编号"),
    ("scenario_type", "enum", "情景类型"),
    ("scenario_probability", "float", "情景概率"),
    ("forecast_load_energy_kwh", "float", "情景负荷电量"),
    ("forecast_pv_energy_kwh", "float", "情景光伏电量"),
    ("forecast_grid_price_yuan_kwh", "float", "情景购电价格"),
    ("forecast_grid_factor_kgco2e_kwh", "float", "情景电网排放因子"),
    ("certificate_price_yuan_mwh", "float", "绿证采购价格"),
    ("available_certificate_balance_mwh", "float", "可用绿证余额"),
    ("contract_remaining_energy_mwh", "float", "合同剩余待交电量"),
    ("storage_soc_pct", "float", "储能荷电状态"),
    ("storage_charge_limit_kw", "float", "储能最大充电功率"),
    ("storage_discharge_limit_kw", "float", "储能最大放电功率"),
    ("load_shift_up_limit_kw", "float", "可上移负荷上限"),
    ("load_shift_down_limit_kw", "float", "可下移负荷上限"),
    ("decision_grid_purchase_kwh", "float", "决策购电量"),
    ("decision_green_contract_mwh", "float", "决策新增绿电合同量"),
    ("decision_certificate_purchase_mwh", "float", "决策绿证采购量"),
    ("decision_storage_power_kw", "float", "决策储能功率"),
    ("decision_load_shift_kw", "float", "决策负荷迁移功率"),
    ("solution_total_cost_yuan", "float", "候选解总成本"),
    ("solution_emission_tco2e", "float", "候选解范围二排放"),
    ("solution_green_ratio_pct", "float", "候选解绿电比例"),
    ("solution_cfe_247_score_pct", "float", "小时匹配得分"),
    ("solution_cvar_yuan", "float", "成本尾部风险CVaR"),
    ("pareto_rank", "int", "Pareto非支配层级"),
    ("constraint_violation_total", "float", "硬约束违反总量"),
    ("green_target_gap_pct", "float", "绿电目标缺口"),
    ("carbon_budget_remaining_tco2e", "float", "剩余碳预算"),
    ("cost_budget_remaining_yuan", "float", "剩余成本预算"),
    ("budget_burn_rate_pct", "float", "预算烧结率"),
    ("forecast_end_of_period_cost_yuan", "float", "期末成本预测EAC"),
    ("recommendation_id", "string", "策略建议编号"),
    ("recommendation_status", "enum", "策略审批状态"),
    ("optimization_run_id", "string", "优化运行编号"),
    ("optimization_model_version", "string", "优化模型版本"),
    ("optimization_input_hash", "string", "优化输入快照哈希"),
    ("forecast_wind_energy_kwh", "float", "情景风电电量"),
]


def dictionary():
    rows = [
        {
            "name": n,
            "type": t,
            "meaning": m,
            "origin": "HTML模块8",
            "priority": (
                "P1" if n in {"cfe_247_target_pct", "solution_cfe_247_score_pct", "solution_cvar_yuan"} else "P0"
            ),
        }
        for n, t, m in FIELDS
    ]
    rows += [
        {
            "name": "solution_emission_location_tco2e",
            "type": "float",
            "meaning": "位置法范围二排放",
            "origin": "扩展字段",
            "priority": "P0",
        },
        {
            "name": "solution_emission_market_tco2e",
            "type": "float",
            "meaning": "市场法范围二排放",
            "origin": "扩展字段",
            "priority": "P0",
        },
        {
            "name": "data_classification",
            "type": "enum",
            "meaning": "OPEN/DERIVED/SIMULATED",
            "origin": "扩展字段",
            "priority": "P0",
        },
    ]
    return rows
