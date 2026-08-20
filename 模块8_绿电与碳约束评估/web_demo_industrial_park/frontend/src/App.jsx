import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  BadgeCheck,
  BarChart3,
  BookOpen,
  ChartNoAxesCombined,
  CircleDollarSign,
  Database,
  Download,
  Gauge,
  GitBranch,
  Leaf,
  Play,
  RefreshCw,
  Settings2,
  ShieldCheck,
  TriangleAlert,
  Workflow,
} from "lucide-react";
import { BACKEND_PORT } from "./scenario";

// ---------- API and shared display helpers ----------
const API = `${location.protocol}//${location.hostname}:${BACKEND_PORT}/api`;
const tabs = [
  ["overview", "决策总览", Gauge],
  ["targets", "目标策略", Settings2],
  ["scenarios", "情景缺口", Activity],
  ["pareto", "Pareto方案", GitBranch],
  ["sensitivity", "敏感性", BarChart3],
  ["workflow", "推荐闭环", Workflow],
  ["dictionary", "数据字典", Database],
  ["sources", "方法与来源", BookOpen],
];

const fmt = (v, digits = 1) =>
  Number(v ?? 0).toLocaleString("zh-CN", { maximumFractionDigits: digits });
const pct = (v) => `${fmt(v, 1)}%`;

async function request(path, options = {}) {
  const res = await fetch(`${API}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok)
    throw new Error(
      (await res.json().catch(() => ({ detail: res.statusText }))).detail ||
        res.statusText,
    );
  return res.json();
}

// ---------- Lightweight canvas charts ----------
function LineCanvas({ data, series, height = 260 }) {
  const ref = useRef(null);
  useEffect(() => {
    const canvas = ref.current,
      dpr = window.devicePixelRatio || 1,
      w = canvas.clientWidth,
      h = height;
    canvas.width = w * dpr;
    canvas.height = h * dpr;
    const c = canvas.getContext("2d");
    c.scale(dpr, dpr);
    c.clearRect(0, 0, w, h);
    const pad = { l: 44, r: 16, t: 18, b: 32 };
    const values = data.flatMap((r) =>
      series.map((s) => Number(r[s.key] || 0)),
    );
    const min = Math.min(0, ...values),
      max = Math.max(1, ...values),
      x = (i) =>
        pad.l + (i * (w - pad.l - pad.r)) / Math.max(data.length - 1, 1),
      y = (v) => pad.t + ((max - v) * (h - pad.t - pad.b)) / (max - min);
    c.strokeStyle = "#d8e2e8";
    c.lineWidth = 1;
    c.font = "11px system-ui";
    c.fillStyle = "#72818b";
    for (let i = 0; i < 5; i++) {
      const yy = pad.t + (i * (h - pad.t - pad.b)) / 4;
      c.beginPath();
      c.moveTo(pad.l, yy);
      c.lineTo(w - pad.r, yy);
      c.stroke();
      c.fillText(fmt(max - ((max - min) * i) / 4, 0), 3, yy + 4);
    }
    series.forEach((s) => {
      c.strokeStyle = s.color;
      c.lineWidth = 2;
      c.beginPath();
      data.forEach((r, i) => {
        const xx = x(i),
          yy = y(Number(r[s.key] || 0));
        i ? c.lineTo(xx, yy) : c.moveTo(xx, yy);
      });
      c.stroke();
    });
    c.fillStyle = "#72818b";
    ["00:00", "06:00", "12:00", "18:00", "24:00"].forEach((t, i) =>
      c.fillText(t, pad.l + (i * (w - pad.l - pad.r)) / 4 - 12, h - 9),
    );
  }, [data, series, height]);
  return (
    <canvas
      className="chart"
      ref={ref}
      style={{ height }}
      aria-label="时序计算结果图"
    />
  );
}

function ParetoCanvas({ data, selected }) {
  const ref = useRef(null);
  useEffect(() => {
    const canvas = ref.current,
      dpr = window.devicePixelRatio || 1,
      w = canvas.clientWidth,
      h = 300;
    canvas.width = w * dpr;
    canvas.height = h * dpr;
    const c = canvas.getContext("2d");
    c.scale(dpr, dpr);
    c.clearRect(0, 0, w, h);
    const p = { l: 58, r: 20, t: 20, b: 42 };
    const xs = data.map((d) => d.solution_total_cost),
      ys = data.map((d) => d.solution_emission_market_tco2e),
      xmin = Math.min(...xs, 0),
      xmax = Math.max(...xs, 1),
      ymin = Math.min(...ys, 0),
      ymax = Math.max(...ys, 1);
    const x = (v) => p.l + ((v - xmin) / (xmax - xmin || 1)) * (w - p.l - p.r),
      y = (v) => h - p.b - ((v - ymin) / (ymax - ymin || 1)) * (h - p.t - p.b);
    c.strokeStyle = "#d8e2e8";
    c.strokeRect(p.l, p.t, w - p.l - p.r, h - p.t - p.b);
    data.forEach((d) => {
      c.beginPath();
      c.fillStyle = d.solution_id === selected ? "#ffb84d" : "#20c997";
      c.arc(
        x(d.solution_total_cost),
        y(d.solution_emission_market_tco2e),
        d.solution_id === selected ? 7 : 4,
        0,
        Math.PI * 2,
      );
      c.fill();
    });
    c.fillStyle = "#6f7f88";
    c.font = "12px system-ui";
    c.fillText("总成本 →", w / 2 - 28, h - 10);
    c.save();
    c.translate(14, h / 2 + 30);
    c.rotate(-Math.PI / 2);
    c.fillText("市场法排放 →", 0, 0);
    c.restore();
  }, [data, selected]);
  return (
    <canvas
      className="chart"
      ref={ref}
      style={{ height: 300 }}
      aria-label="成本与市场法排放Pareto前沿"
    />
  );
}

function Kpi({ label, value, meta, icon: Icon, tone = "green" }) {
  return (
    <article className={`kpi ${tone}`}>
      <div className="kpi-icon">
        <Icon size={19} />
      </div>
      <div>
        <small>{label}</small>
        <strong>{value}</strong>
        <span>{meta}</span>
      </div>
    </article>
  );
}
function Badge({ ok, children }) {
  return (
    <span className={`badge ${ok ? "ok" : "warn"}`}>
      {ok ? <BadgeCheck size={13} /> : <TriangleAlert size={13} />} {children}
    </span>
  );
}

// ---------- Application shell and data loading ----------
export default function App() {
  const [tab, setTab] = useState("overview"),
    [scenario, setScenario] = useState(null),
    [run, setRun] = useState(null),
    [dict, setDict] = useState([]),
    [busy, setBusy] = useState(true),
    [error, setError] = useState(""),
    [notice, setNotice] = useState("");
  const [params, setParams] = useState({
    load_multiplier: 1,
    pv_multiplier: 1,
    wind_multiplier: 1,
    price_multiplier: 1,
    factor_multiplier: 1,
  });
  const [policy, setPolicy] = useState(null);
  const load = async () => {
    setBusy(true);
    setError("");
    try {
      const [s, r, d, p] = await Promise.all([
        request("/scenario"),
        request("/optimization-runs/latest"),
        request("/data-dictionary"),
        request("/target-policies"),
      ]);
      setScenario(s);
      setRun(r);
      setDict(d);
      setPolicy(p[0]);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };
  useEffect(() => {
    load();
  }, []);
  const calculate = async () => {
    setBusy(true);
    setError("");
    try {
      const r = await request("/optimization-runs", {
        method: "POST",
        body: JSON.stringify(params),
      });
      setRun(r);
      setNotice(`新运行 ${r.run_id} 已保存，历史结果未覆盖`);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };
  if (!scenario && busy)
    return (
      <div className="loading">
        <RefreshCw className="spin" /> 正在加载优化模型…
      </div>
    );
  if (!scenario)
    return <div className="loading error">无法连接后端：{error}</div>;
  const result = run?.result || {},
    sum = result.summary || {},
    intervals = result.intervals || [],
    pareto = result.pareto || [],
    rec = run?.recommendations?.[0];
  return (
    <div className="app" style={{ "--accent": scenario.accent }}>
      <aside className="sidebar">
        <div className="brand">
          <div className="brandmark">
            <Leaf />
          </div>
          <div>
            <b>碳绿协同</b>
            <small>MODULE 08</small>
          </div>
        </div>
        <div className="context">
          <span>当前决策边界</span>
          <b>{scenario.region}</b>
          <small>{scenario.subject_id}</small>
        </div>
        <nav>
          {tabs.map(([id, label, Icon]) => (
            <button
              key={id}
              className={tab === id ? "active" : ""}
              onClick={() => setTab(id)}
            >
              <Icon size={17} />
              {label}
            </button>
          ))}
        </nav>
        <div className="sidebar-foot">
          <ShieldCheck size={15} />
          <span>
            仅生成建议
            <br />
            <small>不成交 · 不下发控制</small>
          </span>
        </div>
      </aside>
      <main>
        <header className="topbar">
          <div>
            <span className="eyebrow">GREEN POWER × CARBON × COST</span>
            <h1>{scenario.title}</h1>
            <p>{scenario.subtitle}</p>
          </div>
          <div className="header-actions">
            <Badge ok={sum.hard_constraint_violation === 0}>
              {sum.hard_constraint_violation === 0
                ? "硬约束通过"
                : "存在约束缺口"}
            </Badge>
            <button className="primary" onClick={calculate} disabled={busy}>
              {busy ? (
                <RefreshCw className="spin" size={16} />
              ) : (
                <Play size={16} />
              )}
              运行优化
            </button>
          </div>
        </header>
        {error && <div className="alert">{error}</div>}
        {notice && <div className="notice">{notice}</div>}
        {tab === "overview" && (
          <section className="page">
            <div className="section-head">
              <div>
                <span className="eyebrow">运行 {run?.run_id}</span>
                <h2>目标达成态势</h2>
              </div>
              <span className="muted">
                模型 {run?.model_version} · 输入 {run?.input_hash?.slice(0, 12)}
                …
              </span>
            </div>
            <div className="kpi-grid">
              <Kpi
                icon={CircleDollarSign}
                label="期末成本 EAC"
                value={`${scenario.currency_symbol}${fmt(sum.forecast_end_of_period_cost, 0)}`}
                meta={`预算余量 ${scenario.currency_symbol}${fmt(sum.cost_budget_remaining, 0)}`}
                tone={sum.cost_budget_remaining >= 0 ? "green" : "red"}
              />
              <Kpi
                icon={Leaf}
                label="绿电比例"
                value={pct(sum.green_ratio_pct)}
                meta={`目标缺口 ${pct(sum.green_target_gap_pct)}`}
                tone={sum.green_target_gap_pct <= 0 ? "green" : "amber"}
              />
              <Kpi
                icon={Activity}
                label="市场法排放"
                value={`${fmt(sum.market_emission_tco2e, 2)} tCO₂e`}
                meta={`位置法 ${fmt(sum.location_emission_tco2e, 2)} tCO₂e`}
                tone={sum.carbon_budget_remaining_tco2e >= 0 ? "green" : "red"}
              />
              <Kpi
                icon={Gauge}
                label="24/7 CFE"
                value={pct(sum.cfe_247_pct)}
                meta="自愿小时匹配指标"
                tone="blue"
              />
            </div>
            <div className="grid-2">
              <article className="panel wide">
                <div className="panel-title">
                  <div>
                    <h3>15分钟功率与调度</h3>
                    <p>负荷、可再生出力、优化后电网购电</p>
                  </div>
                  <div className="legend">
                    <i className="load" />
                    负荷
                    <i className="renew" />
                    风光
                    <i className="grid" />
                    购电
                  </div>
                </div>
                <LineCanvas
                  data={intervals}
                  series={[
                    { key: "load_kw", color: "#8fa3ad" },
                    { key: "renewable_kw", color: "#20c997" },
                    { key: "grid_purchase_kw", color: "#4f7cff" },
                  ]}
                />
              </article>
              <article className="panel">
                <h3>预算烧结</h3>
                <div
                  className="donut"
                  style={{ "--value": Math.min(sum.budget_burn_rate_pct, 100) }}
                >
                  <div>
                    <strong>{pct(sum.budget_burn_rate_pct)}</strong>
                    <small>已发生+已承诺</small>
                  </div>
                </div>
                <dl className="mini">
                  <div>
                    <dt>超支/不达标概率</dt>
                    <dd>{pct(sum.target_miss_probability_pct)}</dd>
                  </div>
                  <div>
                    <dt>最迟干预日</dt>
                    <dd>{sum.latest_intervention_date}</dd>
                  </div>
                  <div>
                    <dt>碳预算余量</dt>
                    <dd>{fmt(sum.carbon_budget_remaining_tco2e, 2)} t</dd>
                  </div>
                </dl>
              </article>
            </div>
            <div className="grid-2">
              <article className="panel">
                <h3>储能 SOC</h3>
                <LineCanvas
                  height={190}
                  data={intervals}
                  series={[{ key: "storage_soc_pct", color: "#ffb84d" }]}
                />
              </article>
              <article className="panel recommendation">
                <span className="eyebrow">BALANCED RECOMMENDATION</span>
                <h3>{result.selected?.solution_id || "暂无可行方案"}</h3>
                <p>
                  新增绿电合同{" "}
                  <b>{fmt(result.selected?.decision_green_contract_mwh)} MWh</b>
                  ，采购绿证{" "}
                  <b>
                    {fmt(result.selected?.decision_certificate_purchase_mwh, 0)}{" "}
                    个
                  </b>
                  ；方案在成本、市场法排放、绿电比例与尾部风险之间保持均衡。
                </p>
                <button onClick={() => setTab("workflow")}>
                  进入审批闭环 →
                </button>
              </article>
            </div>
          </section>
        )}
        {tab === "targets" && (
          <Targets
            policy={policy}
            scenario={scenario}
            onSaved={(p) => {
              setPolicy(p);
              setNotice(`目标策略已创建版本 v${p.version}`);
            }}
          />
        )}
        {tab === "scenarios" && (
          <Scenarios rows={result.scenarios || []} scenario={scenario} />
        )}
        {tab === "pareto" && (
          <Pareto
            rows={pareto}
            selected={sum.selected_solution_id}
            scenario={scenario}
          />
        )}
        {tab === "sensitivity" && (
          <Sensitivity rows={result.sensitivity || []} scenario={scenario} />
        )}
        {tab === "workflow" && (
          <WorkflowPage
            rec={rec}
            selected={result.selected}
            scenario={scenario}
            onChanged={load}
          />
        )}
        {tab === "dictionary" && <Dictionary rows={dict} />}
        {tab === "sources" && (
          <Sources scenario={scenario} methodology={result.methodology} />
        )}
        <footer>
          <span>数据分类：{scenario.data_mode}</span>
          <span>位置法与市场法双轨 · 24/7 CFE单独披露</span>
          <span>结果仅供演示决策</span>
        </footer>
      </main>
    </div>
  );
}

// ---------- Functional pages ----------
function Targets({ policy, scenario, onSaved }) {
  const [form, setForm] = useState(() => ({
    green_target: policy?.green_target || scenario.green_target_ratio_pct,
    carbon_budget: policy?.carbon_budget || scenario.carbon_budget_tco2e,
    cost_budget: policy?.cost_budget || scenario.energy_cost_budget,
    cfe_target: policy?.cfe_target || scenario.cfe_target_pct,
    time_basis: "MONTHLY",
  }));
  const save = async () =>
    onSaved(
      await request("/target-policies", {
        method: "POST",
        body: JSON.stringify(form),
      }),
    );
  return (
    <section className="page">
      <div className="section-head">
        <div>
          <span className="eyebrow">VERSIONED POLICY</span>
          <h2>目标与口径配置</h2>
        </div>
        <Badge ok>当前 v{policy?.version} 已审批</Badge>
      </div>
      <div className="panel form-card">
        <div className="form-grid">
          <label>
            绿电比例目标 (%)
            <input
              type="number"
              value={form.green_target}
              onChange={(e) =>
                setForm({ ...form, green_target: +e.target.value })
              }
            />
          </label>
          <label>
            期间碳预算 (tCO₂e)
            <input
              type="number"
              value={form.carbon_budget}
              onChange={(e) =>
                setForm({ ...form, carbon_budget: +e.target.value })
              }
            />
          </label>
          <label>
            成本预算 ({scenario.currency})
            <input
              type="number"
              value={form.cost_budget}
              onChange={(e) =>
                setForm({ ...form, cost_budget: +e.target.value })
              }
            />
          </label>
          <label>
            24/7 CFE目标 (%)
            <input
              type="number"
              value={form.cfe_target}
              onChange={(e) =>
                setForm({ ...form, cfe_target: +e.target.value })
              }
            />
          </label>
          <label>
            时间口径
            <select
              value={form.time_basis}
              onChange={(e) => setForm({ ...form, time_basis: e.target.value })}
            >
              <option>ANNUAL</option>
              <option>MONTHLY</option>
              <option>DAILY</option>
              <option>HOURLY</option>
            </select>
          </label>
        </div>
        <div className="boundary">
          <ShieldCheck />{" "}
          每次保存生成新版本；历史版本与已完成优化运行不会被覆盖。
        </div>
        <button className="primary" onClick={save}>
          保存并创建新版本
        </button>
      </div>
    </section>
  );
}
function Scenarios({ rows, scenario }) {
  return (
    <section className="page">
      <div className="section-head">
        <div>
          <span className="eyebrow">P05 · P50 · P95 · STRESS</span>
          <h2>滚动缺口与压力情景</h2>
        </div>
        <Badge ok={rows.every((r) => r.solver_status === "OPTIMAL")}>
          {rows.length} 个情景可复现
        </Badge>
      </div>
      <div className="panel table-wrap">
        <table>
          <thead>
            <tr>
              <th>情景</th>
              <th>概率</th>
              <th>负荷 MWh</th>
              <th>光伏 MWh</th>
              <th>风电 MWh</th>
              <th>单日成本</th>
              <th>求解状态</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.scenario_id}>
                <td>
                  <b>{r.scenario_type}</b>
                </td>
                <td>{pct(r.scenario_probability * 100)}</td>
                <td>{fmt(r.forecast_load_energy_kwh / 1000)}</td>
                <td>{fmt(r.forecast_pv_energy_kwh / 1000)}</td>
                <td>{fmt(r.forecast_wind_energy_kwh / 1000)}</td>
                <td>
                  {scenario.currency_symbol}
                  {fmt(r.forecast_cost, 0)}
                </td>
                <td>
                  <Badge ok={r.solver_status === "OPTIMAL"}>
                    {r.solver_status}
                  </Badge>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
function Pareto({ rows, selected, scenario }) {
  return (
    <section className="page">
      <div className="section-head">
        <div>
          <span className="eyebrow">NSGA-II × HiGHS</span>
          <h2>多目标 Pareto 候选解</h2>
        </div>
        <span className="muted">
          {rows.length} 个非支配可行解 · 硬约束零违反
        </span>
      </div>
      <div className="grid-2">
        <article className="panel wide">
          <h3>成本—市场法排放前沿</h3>
          <ParetoCanvas data={rows} selected={selected} />
        </article>
        <article className="panel">
          <h3>选中方案</h3>
          {rows
            .filter((r) => r.solution_id === selected)
            .map((r) => (
              <dl className="summary-list" key={r.solution_id}>
                <div>
                  <dt>方案</dt>
                  <dd>{r.solution_id}</dd>
                </div>
                <div>
                  <dt>成本</dt>
                  <dd>
                    {scenario.currency_symbol}
                    {fmt(r.solution_total_cost, 0)}
                  </dd>
                </div>
                <div>
                  <dt>位置法</dt>
                  <dd>{fmt(r.solution_emission_location_tco2e, 2)} t</dd>
                </div>
                <div>
                  <dt>市场法</dt>
                  <dd>{fmt(r.solution_emission_market_tco2e, 2)} t</dd>
                </div>
                <div>
                  <dt>绿电比例</dt>
                  <dd>{pct(r.solution_green_ratio_pct)}</dd>
                </div>
                <div>
                  <dt>24/7 CFE</dt>
                  <dd>{pct(r.solution_cfe_247_score_pct)}</dd>
                </div>
                <div>
                  <dt>CVaR95</dt>
                  <dd>
                    {scenario.currency_symbol}
                    {fmt(r.solution_cvar, 0)}
                  </dd>
                </div>
              </dl>
            ))}
        </article>
      </div>
      <div className="panel table-wrap">
        <table>
          <thead>
            <tr>
              <th>方案</th>
              <th>总成本</th>
              <th>市场法 tCO₂e</th>
              <th>绿电</th>
              <th>24/7</th>
              <th>绿电合同 MWh</th>
              <th>绿证</th>
              <th>CVaR95</th>
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, 18).map((r) => (
              <tr
                className={r.solution_id === selected ? "selected-row" : ""}
                key={r.solution_id}
              >
                <td>
                  <b>{r.solution_id}</b>
                </td>
                <td>
                  {scenario.currency_symbol}
                  {fmt(r.solution_total_cost, 0)}
                </td>
                <td>{fmt(r.solution_emission_market_tco2e, 2)}</td>
                <td>{pct(r.solution_green_ratio_pct)}</td>
                <td>{pct(r.solution_cfe_247_score_pct)}</td>
                <td>{fmt(r.decision_green_contract_mwh)}</td>
                <td>{r.decision_certificate_purchase_mwh}</td>
                <td>
                  {scenario.currency_symbol}
                  {fmt(r.solution_cvar, 0)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
function Sensitivity({ rows, scenario }) {
  const max = Math.max(...rows.map((r) => Math.abs(r.cost_impact)), 1);
  return (
    <section className="page">
      <div className="section-head">
        <div>
          <span className="eyebrow">ONE-AT-A-TIME · ±20%</span>
          <h2>敏感性与稳定区间</h2>
        </div>
        <Badge ok>固定种子 42</Badge>
      </div>
      <article className="panel">
        <h3>成本影响龙卷风图</h3>
        <div className="tornado">
          {rows.map((r) => (
            <div className="tornado-row" key={r.parameter}>
              <b>{r.parameter}</b>
              <div className="bar-track">
                <span
                  style={{
                    width: `${Math.max(2, (Math.abs(r.cost_impact) / max) * 100)}%`,
                  }}
                />
              </div>
              <em>
                {scenario.currency_symbol}
                {fmt(r.cost_impact, 0)}
              </em>
            </div>
          ))}
        </div>
      </article>
      <div className="grid-2">
        <article className="panel">
          <h3>压力测试解释</h3>
          <p className="copy">
            电价和负荷通常主导成本尾部风险；光伏、风电与设备可用率改变可再生能源缺口和储能可调空间；电网因子主要影响位置法结果。所有扰动均引用当前运行快照。
          </p>
        </article>
        <article className="panel">
          <h3>使用边界</h3>
          <p className="copy">
            敏感性用于识别阈值，不证明因果关系。生产环境需以实际预测误差分布、合同报价阶梯和设备故障统计替换演示扰动。
          </p>
        </article>
      </div>
    </section>
  );
}
function WorkflowPage({ rec, selected, scenario, onChanged }) {
  const [msg, setMsg] = useState("");
  const move = async (to) => {
    try {
      await request(`/recommendations/${rec.recommendation_id}/transition`, {
        method: "POST",
        body: JSON.stringify({
          to_status: to,
          actor: "demo-reviewer",
          comment: "Web Demo 审批操作",
        }),
      });
      setMsg(`已转为 ${to}`);
      onChanged();
    } catch (e) {
      setMsg(e.message);
    }
  };
  const evaluate = async () => {
    try {
      await request(
        `/recommendations/${rec.recommendation_id}/execution-evaluations`,
        {
          method: "POST",
          body: JSON.stringify({
            period: "2026-08",
            actual_cost: (selected?.solution_total_cost || 0) * 1.018,
            actual_emission:
              (selected?.solution_emission_market_tco2e || 0) * 1.03,
            actual_green_ratio: (selected?.solution_green_ratio_pct || 0) - 1.4,
          }),
        },
      );
      setMsg("执行评价已追加保存");
    } catch (e) {
      setMsg(e.message);
    }
  };
  if (!rec)
    return (
      <section className="page">
        <div className="panel">暂无推荐</div>
      </section>
    );
  return (
    <section className="page">
      <div className="section-head">
        <div>
          <span className="eyebrow">APPEND-ONLY WORKFLOW</span>
          <h2>策略推荐与执行闭环</h2>
        </div>
        <Badge ok={rec.status === "APPROVED" || rec.status === "EXECUTED"}>
          {rec.status}
        </Badge>
      </div>
      <div className="grid-2">
        <article className="panel recommendation">
          <span className="eyebrow">{rec.recommendation_id}</span>
          <h3>建议采用 {rec.solution_id}</h3>
          <p>{rec.rationale}</p>
          <dl className="mini">
            <div>
              <dt>合同量</dt>
              <dd>{fmt(selected?.decision_green_contract_mwh)} MWh</dd>
            </div>
            <div>
              <dt>绿证</dt>
              <dd>{fmt(selected?.decision_certificate_purchase_mwh, 0)} 个</dd>
            </div>
            <div>
              <dt>预期成本</dt>
              <dd>
                {scenario.currency_symbol}
                {fmt(selected?.solution_total_cost, 0)}
              </dd>
            </div>
          </dl>
        </article>
        <article className="panel">
          <h3>审批动作</h3>
          <div className="flow">
            <span className={rec.status === "DRAFT" ? "current" : ""}>
              DRAFT
            </span>
            <i>→</i>
            <span className={rec.status === "REVIEW" ? "current" : ""}>
              REVIEW
            </span>
            <i>→</i>
            <span className={rec.status === "APPROVED" ? "current" : ""}>
              APPROVED
            </span>
            <i>→</i>
            <span className={rec.status === "EXECUTED" ? "current" : ""}>
              EXECUTED
            </span>
          </div>
          <div className="button-row">
            {rec.status === "DRAFT" && (
              <button className="primary" onClick={() => move("REVIEW")}>
                提交复核
              </button>
            )}
            {rec.status === "REVIEW" && (
              <>
                <button className="primary" onClick={() => move("APPROVED")}>
                  批准
                </button>
                <button onClick={() => move("REJECTED")}>驳回</button>
              </>
            )}
            {rec.status === "APPROVED" && (
              <button className="primary" onClick={() => move("EXECUTED")}>
                标记已执行
              </button>
            )}
            {rec.status === "EXECUTED" && (
              <button onClick={evaluate}>追加执行评价</button>
            )}
          </div>
          {msg && <p className="notice-inline">{msg}</p>}
          <div className="boundary">
            <ShieldCheck /> 状态跳转受服务端约束；Demo 不会触发交易或设备控制。
          </div>
        </article>
      </div>
    </section>
  );
}
function Dictionary({ rows }) {
  const [q, setQ] = useState("");
  const data = useMemo(
    () =>
      rows.filter((r) =>
        `${r.name}${r.meaning}`.toLowerCase().includes(q.toLowerCase()),
      ),
    [rows, q],
  );
  return (
    <section className="page">
      <div className="section-head">
        <div>
          <span className="eyebrow">48 HTML FIELDS + EXTENSIONS</span>
          <h2>数据接口与类型</h2>
        </div>
        <input
          className="search"
          placeholder="搜索变量…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
      </div>
      <div className="panel table-wrap">
        <table>
          <thead>
            <tr>
              <th>变量名</th>
              <th>含义</th>
              <th>类型</th>
              <th>来源</th>
              <th>优先级</th>
            </tr>
          </thead>
          <tbody>
            {data.map((r) => (
              <tr key={r.name}>
                <td>
                  <code>{r.name}</code>
                </td>
                <td>{r.meaning}</td>
                <td>
                  <span className="type">{r.type}</span>
                </td>
                <td>{r.origin}</td>
                <td>{r.priority}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
function Sources({ scenario, methodology }) {
  const s = scenario.source_manifest;
  return (
    <section className="page">
      <div className="section-head">
        <div>
          <span className="eyebrow">PROVENANCE · METHOD · BOUNDARY</span>
          <h2>计算原理与数据来源</h2>
        </div>
        <Badge ok>SHA-256 可核验</Badge>
      </div>
      <div className="source-grid">
        <article className="panel">
          <h3>开放时序</h3>
          <p className="copy">
            <b>{s.dataset}</b>
            <br />
            {s.subset}
            <br />
            原始来源：{s.primary_source}
          </p>
          <a href={s.source_url} target="_blank">
            查看官方数据页 ↗
          </a>
          <code className="hash">{s.sha256}</code>
        </article>
        <article className="panel">
          <h3>数据变换</h3>
          <p className="copy">{s.transform}</p>
          <span className="type">{scenario.data_mode}</span>
        </article>
        <article className="panel">
          <h3>优化</h3>
          <p className="copy">
            HiGHS
            求解15分钟线性调度基线；NSGA-II固定种子生成成本、市场法排放、绿电比例、24/7
            CFE和CVaR的非支配解集。
          </p>
        </article>
        <article className="panel">
          <h3>碳与权益边界</h3>
          <p className="copy">
            {methodology?.scope2}；24/7 CFE={methodology?.cfe}
            。绿证核销与现场物理电量分账，位置法不因证书采购而减少。
          </p>
        </article>
      </div>
      <div className="panel source-links">
        <h3>主要依据</h3>
        <a href="https://ghgprotocol.org/scope-2-guidance" target="_blank">
          GHG Protocol Scope 2 Guidance
        </a>
        <a
          href="https://www.nea.gov.cn/20260107/9a905f263a8b4aa4a06e1a96855cc8eb/c.html"
          target="_blank"
        >
          国家能源局绿证实施细则
        </a>
        <a
          href="https://www.mee.gov.cn/xxgk2018/xxgk/xxgk01/202512/t20251231_1139517.html"
          target="_blank"
        >
          生态环境部2023年电力排放因子
        </a>
        <a href="https://highs.dev/" target="_blank">
          HiGHS
        </a>
        <a href="https://pymoo.org/algorithms/moo/nsga2.html" target="_blank">
          pymoo NSGA-II
        </a>
      </div>
    </section>
  );
}
