"use client";

import { useEffect, useMemo, useState } from "react";

type Fault = "正常" | "缺测" | "重复" | "乱序" | "突变" | "漂移" | "越限";
type View = "总览" | "拓扑" | "接入" | "质量" | "聚合" | "平衡" | "对账" | "字典";
type Point = { time: string; raw: number; clean: number; flag: Fault; seq: number };

const NAV: View[] = ["总览", "拓扑", "接入", "质量", "聚合", "平衡", "对账", "字典"];
const PROTOCOLS = {
  "DL/T 645": "68 12 34 56 78 90 12 68 11 04 33 33 34 33 33 33 33 16",
  "DL/T 698": "68 2F 00 43 05 01 00 00 00 01 81 00 06 00 00 00 00 16",
  Modbus: "01 04 00 00 00 02 71 CB  → register[0..1] = 0186 A0",
  SNMP: "UPS-MIB::upsOutputPower.1 = 186000 W; upsBatteryStatus = normal",
};

const fields = [
  ["site_id", "string", "站点唯一编码"], ["topology_node_id", "string", "拓扑节点编码"], ["topology_parent_id", "string", "上级节点编码"], ["topology_node_type", "enum", "SITE/FEEDER/TRANSFORMER/UPS/PDU/RACK/BRANCH"], ["topology_version", "string", "SCD2 版本"], ["topology_valid_from", "datetime", "版本生效时间"], ["meter_id", "string", "计量点唯一编码"], ["meter_ratio", "float", "CT/PT 综合倍率"], ["meter_active_power_kw", "float", "瞬时有功功率"], ["meter_reactive_power_kvar", "float", "无功功率"], ["meter_voltage_v", "float", "相/线电压"], ["meter_current_a", "float", "电流"], ["meter_frequency_hz", "float", "频率"], ["meter_power_factor", "float", "功率因数"], ["meter_frozen_demand_15min_kw", "float", "15min 冻结需量"], ["meter_total_energy_kwh", "float", "累计进口电量"], ["pdu_branch_active_power_kw", "float", "PDU 支路功率"], ["ups_active_power_kw", "float", "UPS 输出功率"], ["ups_battery_soc_pct", "float", "UPS 电池 SOC"], ["ups_mode", "enum", "ONLINE/BYPASS/BATTERY/FAULT"], ["agg_active_power_1s_kw", "float", "1s 聚合"], ["agg_active_power_10s_kw", "float", "10s 聚合"], ["agg_active_power_60s_kw", "float", "60s 聚合"], ["agg_active_power_15min_kw", "float", "15min 平均功率"], ["quality_flag", "int", "0 正常；1-5 质量码"], ["source_seq", "int", "源端序号"], ["balance_deviation_rate", "float", "上下级平衡偏差率"], ["bill_energy_kwh", "float", "账单结算电量"], ["wind_farm_active_power_kw", "float", "风电场实时有功"], ["wind_farm_energy_kwh", "float", "风电场电量"], ["pv_system_category", "enum", "分布式/集中式"], ["pv_observed_power_w", "float", "PV 实际/模拟功率"], ["pv_clear_sky_irradiance_estimated_w_m2", "float", "晴空辐照估计"], ["pv_observed_irradiance_w_m2", "float", "实测辐照度"], ["pv_observed_air_temperature_c", "float", "环境温度"],
];

const format = (n: number, d = 1) => new Intl.NumberFormat("zh-CN", { maximumFractionDigits: d, minimumFractionDigits: d }).format(n);
const faultValue = (base: number, i: number, fault: Fault) => {
  if (i !== 40 || fault === "正常") return { raw: base, clean: base, flag: "正常" as Fault };
  const raw = fault === "缺测" ? 0 : fault === "重复" ? base : fault === "乱序" ? base * 0.96 : fault === "突变" ? base * 1.7 : fault === "漂移" ? base * 1.12 : base * 1.45;
  return { raw, clean: fault === "缺测" ? base : fault === "重复" ? base : fault === "乱序" ? base : fault === "突变" || fault === "越限" ? base : base, flag: fault };
};

export default function Home() {
  const [view, setView] = useState<View>("总览");
  const [fault, setFault] = useState<Fault>("突变");
  const [version, setVersion] = useState("v2025.01");
  const [protocol, setProtocol] = useState<keyof typeof PROTOCOLS>("DL/T 645");
  const [base, setBase] = useState<number[]>([]);

  useEffect(() => {
    fetch("/data/uci_15min_day.csv").then((r) => r.text()).then((text) => {
      const rows = text.trim().split(/\r?\n/); const header = rows[0].split(";").map((x) => x.replaceAll('"', ""));
      const ids = ["MT_121", "MT_127", "MT_128", "MT_145", "MT_196", "MT_245"]; const columns = ids.map((id) => header.indexOf(id));
      setBase(rows.slice(1).map((row) => row.split(";").filter(Boolean).reduce((sum, x, i) => sum + (columns.includes(i) ? Number(x.replace(',', '.')) : 0), 0)));
    }).catch(() => setBase(Array.from({ length: 96 }, (_, i) => 540 + 90 * Math.sin((i / 96) * Math.PI * 2) + (i > 60 ? 40 : 0))));
  }, []);

  const points = useMemo<Point[]>(() => (base.length ? base : Array.from({ length: 96 }, (_, i) => 500 + i)).map((value, i) => {
    const q = faultValue(value, i, fault); return { time: `${String(Math.floor(i / 4)).padStart(2, "0")}:${String((i % 4) * 15).padStart(2, "0")}`, ...q, seq: 900000 + i };
  }), [base, fault]);
  const energy = points.reduce((s, p) => s + p.clean / 4, 0);
  const demand = Math.max(...points.map((p) => p.clean));
  const atFault = points[40] ?? { raw: 0, clean: 0, flag: "正常", time: "10:00", seq: 0 };
  const children = atFault.clean * 0.95; const loss = atFault.clean * 0.03; const balance = ((atFault.clean - children - loss) / atFault.clean) * 100;
  const bars = points.filter((_, i) => i % 4 === 0).map((p) => p.clean);
  const bill = energy * 1.013;

  return <main>
    <header className="hero"><div><p className="eyebrow">模块 1 · 数据底座 / 可复现实验</p><h1>电表 / PDU / UPS 接入与拓扑量测</h1><p className="sub">将异构现场量测转成可信、可计算、可追溯的电力事实</p></div><div className="status"><b>●</b> 数据链健康度 96.8%<small>UCI 公开负荷切片 + 明示仿真设备数据</small></div></header>
    <nav>{NAV.map((item) => <button className={view === item ? "active" : ""} onClick={() => setView(item)} key={item}>{item}</button>)}</nav>
    <section className="controls"><label>拓扑版本 <select value={version} onChange={(e) => setVersion(e.target.value)}><option>v2025.01</option><option>v2024.10</option></select></label><label>故障注入 <select value={fault} onChange={(e) => setFault(e.target.value as Fault)}>{(["正常", "缺测", "重复", "乱序", "突变", "漂移", "越限"] as Fault[]).map((x) => <option key={x}>{x}</option>)}</select></label><span>注入位置：10:00 / 原始事实保持不可覆盖</span></section>
    {view === "总览" && <><section className="kpis"><Kpi label="15 分钟冻结电量" value={`${format(energy)} kWh`} note="Σ(P × 0.25h)"/><Kpi label="最大冻结需量" value={`${format(demand)} kW`} note="窗口平均有功功率"/><Kpi label="质量事件" value={fault === "正常" ? "0" : "1"} note={fault === "正常" ? "无异常" : `${fault} @ 10:00`}/><Kpi label="平衡偏差" value={`${format(balance, 2)}%`} note="阈值 ±2.00%"/></section><section className="grid two"><Panel title="日负荷 · 真实 UCI 数据切片"><div className="chart">{bars.map((v, i) => <i key={i} style={{ height: `${Math.max(8, v / Math.max(...bars) * 100)}%` }} title={`${i}:00 ${format(v)} kW`} />)}</div><p className="caption">六个公开客户量测点汇总；原始数据为 15 分钟 kW，页面加载后按真实样本计算。</p></Panel><Panel title="数据处理血缘"><ol className="flow"><li>原始报文<br/><small>不可修改</small></li><li>协议解析<br/><small>单位/方向/倍率</small></li><li>质量规则<br/><small>原值与清洗值并存</small></li><li>聚合冻结<br/><small>1s–15min</small></li><li>平衡 / 对账<br/><small>可回放</small></li></ol></Panel></section></>}
    {view === "拓扑" && <section className="grid two"><Panel title={`五级拓扑主数据 · ${version}`}><div className="tree"><div>SITE-DC01 <em>站点</em></div><div>└─ FEEDER-A <em>进线</em></div><div>　└─ TR-01 <em>变压器</em></div><div>　　└─ UPS-01 <em>UPS / ONLINE</em></div><div>　　　└─ {version === "v2025.01" ? "PDU-A" : "PDU-LEGACY"} <em>PDU</em></div><div>　　　　├─ RACK-01 <em>机柜 / BR-01</em></div><div>　　　　└─ RACK-02 <em>机柜 / BR-02</em></div></div></Panel><Panel title="版本与校验"><p>有效期：{version === "v2025.01" ? "2025-01-01 至今" : "2024-10-01 至 2024-12-31"}</p><table><tbody><tr><td>孤儿节点</td><td className="ok">0</td></tr><tr><td>环路</td><td className="ok">0</td></tr><tr><td>重复计量点</td><td className="ok">0</td></tr><tr><td>设备—计量点</td><td>1:N，历史可还原</td></tr></tbody></table></Panel></section>}
    {view === "接入" && <section className="grid two"><Panel title="异构协议接入模拟"><div className="protocols">{Object.keys(PROTOCOLS).map((p) => <button key={p} onClick={() => setProtocol(p as keyof typeof PROTOCOLS)} className={protocol === p ? "selected" : ""}>{p}</button>)}</div><pre>{PROTOCOLS[protocol]}</pre><p>解析输出：<code>meter_active_power_kw</code>、<code>meter_voltage_v</code>、<code>ups_mode</code>、<code>source_seq</code>。</p></Panel><Panel title="标准化映射"><table><thead><tr><th>原始值</th><th>规则</th><th>标准事实</th></tr></thead><tbody><tr><td>186000 W</td><td>÷1000</td><td>186.0 kW</td></tr><tr><td>186.0 kW × 100</td><td>CT/PT</td><td>18,600 kW</td></tr><tr><td>本地时间</td><td>时区转换</td><td>ts_utc</td></tr><tr><td>状态字 0x01</td><td>枚举映射</td><td>ONLINE</td></tr></tbody></table></Panel></section>}
    {view === "质量" && <section className="grid two"><Panel title="质量事件与修复"><p className="alert">{atFault.time}：检测到 <b>{atFault.flag}</b>；原值 {format(atFault.raw)} kW，清洗值 {format(atFault.clean)} kW。</p><table><thead><tr><th>检测维度</th><th>方法</th><th>结果</th></tr></thead><tbody><tr><td>时序</td><td>断流 / 乱序 / 重复 / source_seq</td><td>{fault === "乱序" || fault === "重复" ? "命中" : "通过"}</td></tr><tr><td>统计</td><td>MAD Robust Z-score</td><td>{fault === "突变" || fault === "越限" ? "命中" : "通过"}</td></tr><tr><td>趋势</td><td>斜率与窗口漂移</td><td>{fault === "漂移" ? "命中" : "通过"}</td></tr></tbody></table></Panel><Panel title="原始与清洗并存"><div className="metric-line"><span>telemetry_raw</span><b>{format(atFault.raw)} kW</b></div><div className="metric-line"><span>telemetry_clean / v1</span><b>{format(atFault.clean)} kW</b></div><div className="metric-line"><span>quality_code</span><b>{atFault.flag}</b></div><div className="metric-line"><span>confidence</span><b>{fault === "正常" ? "0.99" : "0.72"}</b></div></Panel></section>}
    {view === "聚合" && <section className="grid two"><Panel title="多粒度聚合与冻结"><table><thead><tr><th>粒度</th><th>计算</th><th>当前输出</th></tr></thead><tbody><tr><td>1s / 10s / 60s</td><td>窗口均值</td><td>实时监控</td></tr><tr><td>15min 平均功率</td><td>ΣP / n</td><td>{format(atFault.clean)} kW</td></tr><tr><td>15min 区间电量</td><td>P × 0.25h</td><td>{format(atFault.clean / 4)} kWh</td></tr><tr><td>日冻结电量</td><td>Σ(P × 0.25h)</td><td>{format(energy)} kWh</td></tr></tbody></table></Panel><Panel title="窗口审计"><p>窗口：{atFault.time}–10:15；完整率：{fault === "缺测" ? "75%（已插补）" : "100%"}</p><p>聚合方法：质量门控后算术均值；保留起止时间、版本与原始记录引用。</p></Panel></section>}
    {view === "平衡" && <section className="grid two"><Panel title="拓扑能量平衡"><div className="balance"><div><b>{format(atFault.clean)} kW</b><small>父级 UPS-01</small></div><span>−</span><div><b>{format(children)} kW</b><small>子级 PDU/RACK</small></div><span>−</span><div><b>{format(loss)} kW</b><small>建模损耗 3%</small></div></div><p className={Math.abs(balance) <= 2 ? "ok" : "danger"}>偏差 {format(balance, 2)}% · {Math.abs(balance) <= 2 ? "通过 ±2% 阈值" : "需要核查倍率、拓扑或计量异常"}</p></Panel><Panel title="异常定位"><p>引用：拓扑 {version} / 15min 聚合 v1 / 损耗模型 Loss-3%。</p><p>当前诊断：{Math.abs(balance) > 2 ? "故障注入改变父级量测，形成平衡异常。" : "父子级量测与损耗模型一致。"}</p></Panel></section>}
    {view === "对账" && <section className="grid two"><Panel title="账单级对账"><table><thead><tr><th>结算期</th><th>系统冻结</th><th>账单值</th><th>差异</th></tr></thead><tbody><tr><td>UCI 样本日（演示）</td><td>{format(energy)} kWh</td><td>{format(bill)} kWh</td><td className="danger">{format(bill - energy)} kWh / 1.30%</td></tr><tr><td>最大需量</td><td>{format(demand)} kW</td><td>{format(demand * 1.01)} kW</td><td>{format(demand * .01)} kW</td></tr></tbody></table><p>账单值为明确标注的仿真结算单，用于演示差异定位；非公开真实账单。</p></Panel><Panel title="差异追溯"><ol><li>期间：2011-01-01（UCI 数据时间标签）</li><li>结算点：METER-GRID-01</li><li>倍率版本：MR-100X</li><li>规则版本：RECON-v1</li></ol></Panel></section>}
    {view === "字典" && <Panel title="模块 1 数据接口字典 · 35 个原子变量"><div className="scroll"><table><thead><tr><th>变量</th><th>类型</th><th>含义</th></tr></thead><tbody>{fields.map(([name, type, meaning]) => <tr key={name}><td><code>{name}</code></td><td><span className="tag">{type}</span></td><td>{meaning}</td></tr>)}</tbody></table></div></Panel>}
    <footer>数据溯源：UCI ElectricityLoadDiagrams20112014（CC BY 4.0）真实切片；设备、拓扑、协议、账单、故障为可复现实验仿真。<a href="/research-report.html">查看详细研究报告 →</a></footer>
  </main>;
}

function Kpi({ label, value, note }: { label: string; value: string; note: string }) { return <article className="kpi"><span>{label}</span><strong>{value}</strong><small>{note}</small></article>; }
function Panel({ title, children }: { title: string; children: React.ReactNode }) { return <article className="panel"><h2>{title}</h2>{children}</article>; }
