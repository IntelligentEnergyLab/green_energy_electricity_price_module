import React, { FormEvent, useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

const API = import.meta.env.VITE_API_URL || "http://127.0.0.1:8007";

type Tab = "overview" | "boundary" | "activity" | "factors" | "claims" | "ledger" | "dictionary";
type Factor = { factor_id: string; version: string; name: string; method: string; gas: string; value: number; unit: string; geography: string; factor_year: number; source_uri: string; source_kind: string; is_simulated: number };
type Monthly = { period: string; site_id: string; metering_point_id: string; grid_import_mwh: number; grid_export_mwh: number; pv_self_mwh: number; wind_self_mwh: number; storage_charge_mwh: number; storage_discharge_mwh: number; facility_load_mwh: number; balance_residual_mwh: number; quality_code: string; eligible_green_mwh: number; unmatched_load_mwh: number; location_emission_tco2e: number; market_emission_tco2e: number; green_ratio_pct: number; market_intensity_kgco2e_kwh: number };
type Calculation = { calculation_id: string; created_at: string; assurance_status: string; source_snapshot_hash: string; formula_version: string; parameters: RequestState; totals: Record<string, number>; monthly: Monthly[]; validation: Validation; factors: Record<string, Factor>; allocations: Allocation[]; ledger: Ledger[]; evidence: Evidence[]; marginal_profile: { time: string; marginal_factor_kgco2e_kwh: number; shifted_load_mwh: number; avoided_emission_tco2e_total: number }[] };
type RequestState = { boundary_id: string; boundary_version: number; report_year: number; activity_scale: number; green_claim_mwh: number; location_factor_id: string; location_factor_version: string; residual_factor_id: string; residual_factor_version: string; contract_factor_id: string; contract_factor_version: string; scenario: string };
type Validation = { valid: boolean; requested_mwh: number; eligible_retired_balance_mwh: number; grid_import_mwh: number; matched_mwh: number; unmatched_mwh: number; checks: { name: string; status: string; detail: string }[]; errors: { code: string; message: string }[] };
type Allocation = { allocation_id: string; certificate_id: string; period: string; site_id: string; allocated_mwh: number; validation_status: string };
type Ledger = { ledger_entry_id: string; calculation_id: string; entry_type: string; accounting_method: string; period: string; site_id: string; emission_tco2e: number; reversal_of?: string; evidence_hash: string; created_at: string };
type Evidence = { evidence_id: string; evidence_type: string; source_uri: string; content_hash: string; note: string };
type Boundary = { boundary_id: string; version: number; reporting_entity_id: string; name: string; valid_from: string; valid_to?: string; sites: { site_id: string; name: string; province: string; tenants: string[] }[] };
type DictionaryRow = { seq: number; name: string; meaning: string; type: string; continuity: string; domain: string; source: string; frequency: string; function: string; priority: string };
type Source = { name: string; publisher: string; kind: string; access: string; license_note: string; url: string; accessed_at: string };
type Bootstrap = { boundaries: Boundary[]; factors: Factor[]; calculation: Calculation; data_dictionary: DictionaryRow[]; sources: Source[]; default_request: RequestState };

const tabs: { id: Tab; label: string; number: string }[] = [
  { id: "overview", label: "核算总览", number: "01" },
  { id: "boundary", label: "边界管理", number: "02" },
  { id: "activity", label: "活动与闭合", number: "03" },
  { id: "factors", label: "因子版本库", number: "04" },
  { id: "claims", label: "权益分配", number: "05" },
  { id: "ledger", label: "碳账与审计", number: "06" },
  { id: "dictionary", label: "数据与来源", number: "07" },
];

const fmt = (n: number | undefined, digits = 1) => Number(n || 0).toLocaleString("zh-CN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
const shortHash = (hash: string) => `${hash.slice(0, 10)}…${hash.slice(-8)}`;

async function apiFetch<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, { ...options, headers: { "Content-Type": "application/json", ...(options?.headers || {}) } });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw body;
  return body as T;
}

function aggregateMonthly(rows: Monthly[]) {
  const map = new Map<string, { period: string; grid: number; eligible: number; unmatched: number; location: number; market: number; load: number; pv: number; wind: number }>();
  rows.forEach((row) => {
    const item = map.get(row.period) || { period: row.period, grid: 0, eligible: 0, unmatched: 0, location: 0, market: 0, load: 0, pv: 0, wind: 0 };
    item.grid += row.grid_import_mwh; item.eligible += row.eligible_green_mwh; item.unmatched += row.unmatched_load_mwh;
    item.location += row.location_emission_tco2e; item.market += row.market_emission_tco2e; item.load += row.facility_load_mwh;
    item.pv += row.pv_self_mwh; item.wind += row.wind_self_mwh; map.set(row.period, item);
  });
  return Array.from(map.values());
}

function Sparkline({ values, color = "#55e7b3" }: { values: number[]; color?: string }) {
  if (!values.length) return null;
  const min = Math.min(...values), max = Math.max(...values), range = max - min || 1;
  const points = values.map((v, i) => `${(i / Math.max(1, values.length - 1)) * 100},${34 - ((v - min) / range) * 28}`).join(" ");
  return <svg className="spark" viewBox="0 0 100 38" preserveAspectRatio="none" aria-hidden="true"><polyline points={points} fill="none" stroke={color} strokeWidth="2.3" vectorEffect="non-scaling-stroke" /></svg>;
}

function Kpi({ label, value, unit, note, tone = "mint", values }: { label: string; value: string; unit?: string; note: string; tone?: string; values?: number[] }) {
  return <article className={`kpi ${tone}`}><div className="kpi-label">{label}</div><div className="kpi-number">{value}<small>{unit}</small></div><p>{note}</p>{values && <Sparkline values={values} color={tone === "amber" ? "#ffca73" : tone === "cyan" ? "#67dff5" : "#55e7b3"} />}</article>;
}

function Status({ value }: { value: string }) {
  const kind = ["PASS", "VALID", "GOOD", "OFFICIAL", "REVIEWED", "ASSURED"].includes(value) ? "ok" : ["FAIL", "REJECTED", "MISSING"].includes(value) ? "bad" : "warn";
  return <span className={`status ${kind}`}>{value}</span>;
}

function DualBars({ data }: { data: ReturnType<typeof aggregateMonthly> }) {
  const max = Math.max(...data.flatMap((d) => [d.location, d.market]), 1);
  return <div className="dual-bars" aria-label="位置法与市场法月度排放对比图">
    {data.map((d) => <div className="dual-row" key={d.period}><span>{d.period.slice(5)}月</span><div className="bar-pair"><i className="bar location" style={{ width: `${d.location / max * 100}%` }}><b>{fmt(d.location, 0)}</b></i><i className="bar market" style={{ width: `${d.market / max * 100}%` }}><b>{fmt(d.market, 0)}</b></i></div></div>)}
  </div>;
}

function CoverageBars({ data }: { data: ReturnType<typeof aggregateMonthly> }) {
  return <div className="coverage-bars" aria-label="绿电权益覆盖图">{data.map((d) => {
    const total = d.grid || 1; const matched = Math.min(100, d.eligible / total * 100);
    return <div className="coverage-row" key={d.period}><span>{d.period.slice(5)}</span><div className="coverage-track"><i style={{ width: `${matched}%` }} /><b>{fmt(matched, 0)}%</b></div><em>{fmt(d.grid, 0)} MWh</em></div>;
  })}</div>;
}

function App() {
  const [data, setData] = useState<Bootstrap | null>(null);
  const [calculation, setCalculation] = useState<Calculation | null>(null);
  const [request, setRequest] = useState<RequestState | null>(null);
  const [active, setActive] = useState<Tab>("overview");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>("");
  const [notice, setNotice] = useState<string>("");
  const [dictQuery, setDictQuery] = useState("");
  const [factorForm, setFactorForm] = useState({ factor_id: "SUPPLIER-NEW", version: "V1", name: "新供应商因子", method: "SUPPLIER", gas: "CO2e", value: 0.25, unit: "kgCO2e/kWh", geography: "上海", factor_year: 2026, valid_from: "2026-01-01", source_uri: "urn:supplier:statement", source_kind: "SUPPLIER", is_simulated: false });

  const load = async () => {
    try {
      const result = await apiFetch<Bootstrap>("/api/bootstrap"); setData(result); setCalculation(result.calculation); setRequest(result.default_request);
    } catch (caught: any) {
      const detail = caught?.detail;
      if (typeof detail === "string") {
        setError(`核算服务返回错误：${detail}`);
      } else {
        setError(`无法连接核算服务（${API}）。请运行 start_demo.ps1；如服务已启动，请查看 .demo-logs。`);
      }
    }
  };
  useEffect(() => { void load(); }, []);

  const monthly = useMemo(() => aggregateMonthly(calculation?.monthly || []), [calculation]);
  const filteredDictionary = useMemo(() => (data?.data_dictionary || []).filter((row) => `${row.name}${row.meaning}${row.source}${row.function}`.toLowerCase().includes(dictQuery.toLowerCase())), [data, dictQuery]);
  if (!data || !calculation || !request) return <main className="loading"><div className="loader-mark">C7</div><h1>正在载入可审计碳账本</h1><p>{error || "读取边界、因子版本与最近核算批次…"}</p></main>;

  const run = async () => {
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await apiFetch<Calculation>("/api/calculations", { method: "POST", body: JSON.stringify(request) });
      setCalculation(result); setNotice(`核算批次 ${result.calculation_id} 已追加到账本。`); setActive("overview");
    } catch (caught: any) {
      const detail = caught?.detail; const validation = detail?.validation;
      setError(validation?.errors?.map((item: any) => item.message).join("；") || detail?.message || detail || "核算失败"); setActive("claims");
    } finally { setBusy(false); }
  };

  const refreshFactors = async () => {
    const factors = await apiFetch<Factor[]>("/api/factors"); setData({ ...data, factors });
  };

  const addFactor = async (event: FormEvent) => {
    event.preventDefault(); setError("");
    try { await apiFetch("/api/factors", { method: "POST", body: JSON.stringify(factorForm) }); await refreshFactors(); setNotice("新的因子版本已追加，历史版本未覆盖。"); }
    catch (caught: any) { setError(caught?.detail || "因子版本添加失败"); }
  };

  const addBoundaryVersion = async () => {
    const boundary = data.boundaries[0];
    await apiFetch("/api/boundaries", { method: "POST", body: JSON.stringify({ boundary_id: boundary.boundary_id, name: boundary.name, reporting_entity_id: boundary.reporting_entity_id, valid_from: `${request.report_year}-01-01`, sites: boundary.sites }) });
    const boundaries = await apiFetch<Boundary[]>("/api/boundaries"); setData({ ...data, boundaries }); setNotice("已追加边界版本，可继续使用原版本复算历史批次。");
  };

  const reverse = async (entryId: string) => {
    try { await apiFetch(`/api/ledger/${entryId}/reverse`, { method: "POST" }); const latest = await apiFetch<Calculation>(`/api/calculations/${calculation.calculation_id}`); setCalculation(latest); setNotice(`已为 ${entryId} 追加反向分录。`); }
    catch (caught: any) { setError(caught?.detail || "冲销失败"); }
  };

  const totals = calculation.totals;
  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><span>C7</span><div><b>CARBON RIGHTS</b><small>碳因子与权益台账</small></div></div>
      <nav>{tabs.map((tab) => <button key={tab.id} className={active === tab.id ? "active" : ""} onClick={() => setActive(tab.id)}><i>{tab.number}</i><span>{tab.label}</span></button>)}</nav>
      <div className="side-proof"><b>证据链状态</b><div><span /> 输入快照已固化</div><div><span /> 双轨结果独立留痕</div><div><span /> 账本仅追加</div><small>{shortHash(calculation.source_snapshot_hash)}</small></div>
    </aside>

    <main className="workspace">
      <header className="topbar"><div><span>绿色电力与碳管理 / 模块 7</span><h1>{tabs.find((t) => t.id === active)?.label}</h1></div><div className="top-actions"><span className="live-dot"><i />服务在线</span><a className="ghost-button" href={`${API}/api/calculations/${calculation.calculation_id}/export.csv`}>导出 CSV</a><a className="primary-small" href={`${API}/api/calculations/${calculation.calculation_id}/audit.json`}>审计包 JSON</a></div></header>
      {(error || notice) && <div className={`toast ${error ? "error" : "success"}`}><b>{error ? "校验未通过" : "操作完成"}</b><span>{error || notice}</span><button onClick={() => { setError(""); setNotice(""); }}>×</button></div>}

      {active === "overview" && <>
        <section className="hero-panel"><div className="hero-copy"><div className="eyebrow">2026 · 上海数据中心运营边界</div><h2>让每一吨排放<br/><em>都能回到证据。</em></h2><p>实际活动量、官方因子与已核销权益分别建账；位置法与市场法从同一输入快照独立计算。</p><div className="hero-meta"><span><b>{calculation.formula_version}</b>公式版本</span><span><b>{calculation.assurance_status}</b>审验状态</span><span><b>{calculation.calculation_id}</b>核算批次</span></div></div>
          <form className="run-card" onSubmit={(e) => { e.preventDefault(); void run(); }}><div className="run-title"><div><small>SCENARIO CONTROL</small><h3>重算一个情景</h3></div><span className="version-chip">V{request.boundary_version}</span></div>
            <label>活动量倍率 <b>{request.activity_scale.toFixed(2)}×</b><input type="range" min="0.5" max="1.5" step="0.01" value={request.activity_scale} onChange={(e) => setRequest({ ...request, activity_scale: Number(e.target.value) })} /></label>
            <label>申请绿电权益 <b>{fmt(request.green_claim_mwh, 0)} MWh</b><input type="range" min="0" max="5200" step="50" value={request.green_claim_mwh} onChange={(e) => setRequest({ ...request, green_claim_mwh: Number(e.target.value) })} /></label>
            <div className="two-fields"><label>位置法因子<select value={`${request.location_factor_id}|${request.location_factor_version}`} onChange={(e) => { const [id, version] = e.target.value.split("|"); setRequest({ ...request, location_factor_id: id, location_factor_version: version }); }}>{data.factors.filter((f) => f.method === "LOCATION").map((f) => <option key={`${f.factor_id}${f.version}`} value={`${f.factor_id}|${f.version}`}>{f.geography} · {f.value}</option>)}</select></label><label>校验场景<select value={request.scenario} onChange={(e) => setRequest({ ...request, scenario: e.target.value })}><option value="BASELINE">合规基线</option><option value="DUPLICATE">重复核销</option><option value="CROSS_YEAR">跨年证书</option><option value="OVER_ALLOCATE">超额声明</option></select></label></div>
            <button className="run-button" disabled={busy}>{busy ? "正在固化输入快照…" : "运行双轨核算 →"}</button><p className="simulation-note">计量、合同与绿证为确定性仿真；官方因子保持原值。</p>
          </form></section>
        <section className="kpi-grid">
          <Kpi label="报告期总用电" value={fmt(totals.facility_load_mwh, 0)} unit="MWh" note={`电网购入 ${fmt(totals.grid_import_mwh, 0)} MWh`} values={monthly.map((m) => m.load)} />
          <Kpi label="位置法范围二" value={fmt(totals.location_emission_tco2e, 0)} unit="tCO₂e" note={`${calculation.factors.location.geography} · ${calculation.factors.location.value} kgCO₂/kWh`} tone="cyan" values={monthly.map((m) => m.location)} />
          <Kpi label="市场法范围二" value={fmt(totals.market_emission_tco2e, 0)} unit="tCO₂e" note={`较位置法 ${totals.dual_difference_tco2e >= 0 ? "低" : "高"} ${fmt(Math.abs(totals.dual_difference_tco2e), 0)} t`} tone="amber" values={monthly.map((m) => m.market)} />
          <Kpi label="绿色用电占比" value={fmt(totals.green_ratio_pct, 1)} unit="%" note={`已匹配权益 ${fmt(totals.eligible_green_mwh, 0)} MWh`} values={monthly.map((m) => (m.eligible + m.pv + m.wind) / m.load * 100)} />
        </section>
        <section className="chart-grid"><article className="panel chart-panel wide"><div className="panel-heading"><div><small>DUAL REPORTING</small><h3>两种口径，独立留痕</h3></div><div className="legend"><span className="l-location">位置法</span><span className="l-market">市场法</span></div></div><DualBars data={monthly} /></article><article className="panel chart-panel"><div className="panel-heading"><div><small>RIGHTS COVERAGE</small><h3>月度权益覆盖</h3></div><b>{fmt(calculation.validation.matched_mwh, 0)} MWh</b></div><CoverageBars data={monthly} /></article></section>
        <section className="method-strip"><div><span>01</span><b>冻结活动量</b><small>原值、更正值、质量码并存</small></div><i>→</i><div><span>02</span><b>绑定因子版本</b><small>年份、地域、单位、来源</small></div><i>→</i><div><span>03</span><b>校验环境权益</b><small>核销、年份、地域、唯一性</small></div><i>→</i><div><span>04</span><b>追加碳账分录</b><small>可冲销，不静默覆盖</small></div></section>
      </>}

      {active === "boundary" && <section className="content-stack"><div className="section-intro"><div><small>ACCOUNTING BOUNDARY</small><h2>组织、场址、租户与计量点</h2><p>同一报告期电量只能进入一个边界；任何调整通过新版本表达。</p></div><button className="primary-small" onClick={() => void addBoundaryVersion()}>追加边界版本</button></div>
        <div className="boundary-layout"><article className="panel boundary-tree"><div className="tree-root"><span>法人</span><b>{data.boundaries[0].reporting_entity_id}</b><small>{data.boundaries[0].name}</small></div><div className="tree-sites">{data.boundaries[0].sites.map((site) => <div className="tree-site" key={site.site_id}><span>场址 · {site.province}</span><b>{site.name}</b><small>{site.site_id}</small><div>{site.tenants.map((tenant) => <i key={tenant}>{tenant}</i>)}</div></div>)}</div></article>
          <article className="panel version-list"><div className="panel-heading"><div><small>VERSION HISTORY</small><h3>边界版本记录</h3></div><span>{data.boundaries.length} 个版本</span></div>{data.boundaries.map((boundary) => <div className="version-row" key={`${boundary.boundary_id}-${boundary.version}`}><span>V{boundary.version}</span><div><b>{boundary.name}</b><small>{boundary.valid_from} — {boundary.valid_to || "开放结束"}</small></div><Status value={boundary.version === request.boundary_version ? "当前核算" : "历史可重放"} /></div>)}</article></div>
        <div className="panel rule-callout"><b>边界控制规则</b><span>运营控制法 · 月度归集 · 计量点唯一映射 · 分摊规则显式版本化</span><code>boundary_id + version → site_id → metering_point_id → tenant</code></div></section>}

      {active === "activity" && <section className="content-stack"><div className="section-intro"><div><small>ACTIVITY CLOSURE</small><h2>实际活动量与能量闭合</h2><p>供应侧与使用侧逐月对齐，原始、冻结、更正状态不互相覆盖。</p></div><div className="balance-score"><span>年度闭合残差</span><b>{fmt(totals.balance_residual_mwh, 6)} MWh</b></div></div>
        <div className="activity-summary"><div><span>电网购入</span><b>{fmt(totals.grid_import_mwh, 0)}</b><small>MWh</small></div><div><span>光伏自用</span><b>{fmt(totals.pv_self_mwh, 0)}</b><small>MWh</small></div><div><span>风电自用</span><b>{fmt(totals.wind_self_mwh, 0)}</b><small>MWh</small></div><div><span>储能往返</span><b>{fmt(totals.storage_charge_mwh, 0)} / {fmt(totals.storage_discharge_mwh, 0)}</b><small>充 / 放 MWh</small></div></div>
        <article className="panel table-panel"><div className="panel-heading"><div><small>MONTHLY FACTS</small><h3>冻结活动事实</h3></div><span>24 条 · 2 场址 × 12 月</span></div><div className="table-scroll"><table><thead><tr><th>期间 / 场址</th><th>购入</th><th>光伏</th><th>风电</th><th>储能充/放</th><th>场址负荷</th><th>闭合残差</th><th>质量</th></tr></thead><tbody>{calculation.monthly.map((row) => <tr key={`${row.period}${row.site_id}`}><td><b>{row.period}</b><small>{row.site_id}</small></td><td>{fmt(row.grid_import_mwh)}</td><td>{fmt(row.pv_self_mwh)}</td><td>{fmt(row.wind_self_mwh)}</td><td>{fmt(row.storage_charge_mwh)} / {fmt(row.storage_discharge_mwh)}</td><td>{fmt(row.facility_load_mwh)}</td><td className="mono">{row.balance_residual_mwh.toFixed(6)}</td><td><Status value={row.quality_code} /></td></tr>)}</tbody></table></div></article>
        <div className="formula-box"><b>闭合公式</b><code>购入 +（光伏自用 + 风电自用 + 外送）+ 储能放电 − 场址负荷 − 外送 − 储能充电 = 闭合残差</code><span>外送电量仅参与物理闭合，不从购入电量范围二结果中重复扣减。</span></div></section>}

      {active === "factors" && <section className="content-stack"><div className="section-intro"><div><small>VERSIONED FACTOR LIBRARY</small><h2>排放因子版本库</h2><p>清单因子、产品碳足迹和决策分析因子分开标记，计算只绑定一个明确版本。</p></div><div className="factor-count"><b>{data.factors.length}</b><span>因子版本</span></div></div>
        <div className="panel factor-cards">{data.factors.map((factor) => <article key={`${factor.factor_id}${factor.version}`}><div><Status value={factor.source_kind} /><span className={`method ${factor.method.toLowerCase()}`}>{factor.method}</span></div><h3>{factor.name}</h3><strong>{factor.value}<small>{factor.unit}</small></strong><p>{factor.geography} · {factor.factor_year} · {factor.gas}</p><footer><code>{factor.factor_id} / {factor.version}</code><a href={factor.source_uri.startsWith("http") ? factor.source_uri : undefined} target="_blank" rel="noreferrer">{factor.is_simulated ? "仿真来源" : "查看来源"}</a></footer></article>)}</div>
        <form className="panel factor-form" onSubmit={(e) => void addFactor(e)}><div><small>APPEND FACTOR VERSION</small><h3>追加供应商或项目因子</h3><p>用于演示版本化管理；正式使用前应完成证据审验。</p></div><label>因子编号<input value={factorForm.factor_id} onChange={(e) => setFactorForm({ ...factorForm, factor_id: e.target.value })} /></label><label>版本<input value={factorForm.version} onChange={(e) => setFactorForm({ ...factorForm, version: e.target.value })} /></label><label>名称<input value={factorForm.name} onChange={(e) => setFactorForm({ ...factorForm, name: e.target.value })} /></label><label>数值<input type="number" step="0.0001" value={factorForm.value} onChange={(e) => setFactorForm({ ...factorForm, value: Number(e.target.value) })} /></label><label>来源 URI<input value={factorForm.source_uri} onChange={(e) => setFactorForm({ ...factorForm, source_uri: e.target.value })} /></label><button className="primary-small">追加版本</button></form>
        <div className="scope-warning"><b>口径隔离</b><span>2024全国电力碳足迹因子用于产品生命周期核算参考，默认不会替代范围二位置法电力二氧化碳排放因子。</span></div></section>}

      {active === "claims" && <section className="content-stack"><div className="section-intro"><div><small>CLAIM ALLOCATION</small><h2>绿色权益分配与唯一性控制</h2><p>2026年起证书生产年份应与消费年份一致；分配量同时受核销余额与实际购电量约束。</p></div><div className={`validation-seal ${calculation.validation.valid ? "pass" : "fail"}`}><span>{calculation.validation.valid ? "✓" : "!"}</span><b>{calculation.validation.valid ? "全部通过" : "存在冲突"}</b></div></div>
        <div className="claim-layout"><article className="panel checks"><div className="panel-heading"><div><small>QUALITY GATES</small><h3>五道权益闸门</h3></div></div>{calculation.validation.checks.map((check, i) => <div className="check-row" key={check.name}><span>{String(i + 1).padStart(2, "0")}</span><div><b>{check.name}</b><small>{check.detail}</small></div><Status value={check.status} /></div>)}</article>
          <article className="panel claim-balance"><small>ELIGIBLE BALANCE</small><h3>权益—负荷匹配</h3><div className="donut" style={{ "--value": `${Math.min(100, calculation.validation.matched_mwh / calculation.validation.grid_import_mwh * 100)}%` } as React.CSSProperties}><div><b>{fmt(calculation.validation.matched_mwh / calculation.validation.grid_import_mwh * 100, 1)}%</b><span>购入电覆盖</span></div></div><dl><div><dt>申请分配</dt><dd>{fmt(calculation.validation.requested_mwh)} MWh</dd></div><div><dt>合格核销余额</dt><dd>{fmt(calculation.validation.eligible_retired_balance_mwh)} MWh</dd></div><div><dt>未匹配负荷</dt><dd>{fmt(calculation.validation.unmatched_mwh)} MWh</dd></div></dl></article></div>
        <article className="panel table-panel"><div className="panel-heading"><div><small>ALLOCATION EVENTS</small><h3>权益分配事件</h3></div><span>{calculation.allocations.length} 条</span></div><div className="table-scroll compact"><table><thead><tr><th>分配编号</th><th>证书</th><th>期间</th><th>场址</th><th>分配量</th><th>状态</th></tr></thead><tbody>{calculation.allocations.slice(0, 80).map((row) => <tr key={row.allocation_id}><td className="mono">{row.allocation_id}</td><td>{row.certificate_id}</td><td>{row.period}</td><td>{row.site_id}</td><td>{fmt(row.allocated_mwh, 2)} MWh</td><td><Status value={row.validation_status} /></td></tr>)}</tbody></table></div></article></section>}

      {active === "ledger" && <section className="content-stack"><div className="section-intro"><div><small>APPEND-ONLY CARBON LEDGER</small><h2>碳账分录与审计证据</h2><p>输入快照、公式、因子版本、分配事件和证据哈希共同锁定一次核算。</p></div><div className="hash-box"><span>SHA-256</span><code>{shortHash(calculation.source_snapshot_hash)}</code></div></div>
        <div className="audit-grid"><article className="panel trace-card"><span>01</span><b>输入快照</b><code>{shortHash(calculation.source_snapshot_hash)}</code></article><article className="panel trace-card"><span>02</span><b>公式版本</b><code>{calculation.formula_version}</code></article><article className="panel trace-card"><span>03</span><b>账本分录</b><code>{calculation.ledger.length} entries</code></article><article className="panel trace-card"><span>04</span><b>审验证据</b><code>{calculation.evidence.length} packages</code></article></div>
        <article className="panel table-panel"><div className="panel-heading"><div><small>LEDGER ENTRIES</small><h3>不可覆盖的碳账</h3></div><span>点击冲销将追加反向分录</span></div><div className="table-scroll compact"><table><thead><tr><th>分录</th><th>方法</th><th>期间 / 场址</th><th>排放量</th><th>证据哈希</th><th>操作</th></tr></thead><tbody>{calculation.ledger.slice(0, 80).map((row) => <tr key={row.ledger_entry_id}><td><b>{row.ledger_entry_id}</b><small>{row.entry_type}{row.reversal_of ? ` · ${row.reversal_of}` : ""}</small></td><td><span className={`method ${row.accounting_method.startsWith("LOCATION") ? "location" : "residual"}`}>{row.accounting_method}</span></td><td>{row.period}<small>{row.site_id}</small></td><td className={row.emission_tco2e < 0 ? "negative" : ""}>{fmt(row.emission_tco2e, 3)} t</td><td className="mono">{shortHash(row.evidence_hash)}</td><td>{!row.reversal_of && row.entry_type !== "REVERSAL" ? <button className="text-button" onClick={() => void reverse(row.ledger_entry_id)}>冲销</button> : <Status value="已冲销" />}</td></tr>)}</tbody></table></div></article>
        <div className="evidence-grid">{calculation.evidence.map((item) => <article className="panel evidence-card" key={item.evidence_id}><span>{item.evidence_type}</span><b>{item.evidence_id}</b><p>{item.note}</p><code>{shortHash(item.content_hash)}</code></article>)}</div></section>}

      {active === "dictionary" && <section className="content-stack"><div className="section-intro"><div><small>DATA CONTRACT & PROVENANCE</small><h2>43个原子变量与数据来源</h2><p>严格一行一个变量；官方公开数据与确定性仿真数据分开声明。</p></div><input className="search" placeholder="搜索变量、含义或来源…" value={dictQuery} onChange={(e) => setDictQuery(e.target.value)} /></div>
        <article className="panel table-panel"><div className="panel-heading"><div><small>DATA DICTIONARY</small><h3>模块数据接口</h3></div><span>{filteredDictionary.length} / 43</span></div><div className="table-scroll dictionary-table"><table><thead><tr><th>#</th><th>变量名</th><th>含义</th><th>类型</th><th>合法域</th><th>来源</th><th>频率</th><th>优先级</th></tr></thead><tbody>{filteredDictionary.map((row) => <tr key={row.seq}><td>{row.seq}</td><td className="mono">{row.name}</td><td>{row.meaning}</td><td>{row.type} · {row.continuity}</td><td>{row.domain}</td><td>{row.source}</td><td>{row.frequency}</td><td><Status value={row.priority} /></td></tr>)}</tbody></table></div></article>
        <div className="sources-grid">{data.sources.map((source) => <article className="panel source-card" key={source.name}><div><Status value={source.kind.includes("官方") || source.kind.includes("政策") ? "OFFICIAL" : source.kind.includes("仿真") ? "SIMULATED" : "REFERENCE"} /><small>访问于 {source.accessed_at}</small></div><h3>{source.name}</h3><b>{source.publisher}</b><p>{source.access}</p><footer><span>{source.license_note}</span>{source.url.startsWith("http") && <a href={source.url} target="_blank" rel="noreferrer">打开来源 ↗</a>}</footer></article>)}</div></section>}
    </main>
  </div>;
}

createRoot(document.getElementById("root")!).render(<React.StrictMode><App /></React.StrictMode>);
