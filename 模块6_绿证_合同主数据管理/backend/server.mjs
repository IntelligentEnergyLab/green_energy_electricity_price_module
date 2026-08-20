import express from "express";
import cors from "cors";
import multer from "multer";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const dataDir = path.join(root, "backend", "data");
const storeFile = path.join(dataDir, "demo-store.json");
const evidenceDir = path.join(dataDir, "evidence");
fs.mkdirSync(evidenceDir, { recursive: true });
const app = express();
app.use(cors({ origin: "http://127.0.0.1:5186" }));
app.use(express.json({ limit: "2mb" }));
const upload = multer({ dest: evidenceDir, limits: { fileSize: 5 * 1024 * 1024 } });

const seed = () => ({
  projects: [
    { id: "PRJ-WIND-01", name: "内蒙古辉腾梁风电一期", energyType: "WIND", province: "内蒙古", capacityMw: 49, source: "WRI 开放项目档案" },
    { id: "PRJ-SOLAR-02", name: "新疆阿克苏光伏项目", energyType: "SOLAR", province: "新疆", capacityMw: 40, source: "WRI 开放项目档案" },
    { id: "PRJ-HYDRO-01", name: "四川岷江水电项目", energyType: "HYDRO", province: "四川", capacityMw: 128, source: "WRI 开放项目档案" }
  ],
  certificates: [
    { id: "SIM-GEC-2026-0001", projectId: "PRJ-WIND-01", owner: "发电企业", quantity: 12000, available: 12000, status: "HELD", validUntil: "2028-01-31" },
    { id: "SIM-GEC-2026-0002", projectId: "PRJ-SOLAR-02", owner: "数据中心", quantity: 8000, available: 7420, status: "HELD", validUntil: "2028-02-29" },
    { id: "SIM-GEC-2026-0003", projectId: "PRJ-HYDRO-01", owner: "综合能源服务商", quantity: 7200, available: 7200, status: "FROZEN", validUntil: "2028-03-31" }
  ],
  contracts: [
    { id: "GPC-2026-001", name: "华北风电年度双边合同", buyer: "数据中心", seller: "发电企业", energyMwh: 12000, delivered: 9850, price: 348, status: "EFFECTIVE" },
    { id: "GPC-2026-002", name: "西北光伏月度交易", buyer: "数据中心", seller: "综合能源服务商", energyMwh: 8000, delivered: 7240, price: 326, status: "EFFECTIVE" }
  ],
  retirements: [{ id: "SIM-RET-001", certificateId: "SIM-GEC-2026-0002", subject: "数据中心", quantity: 580, date: "2026-07-15", status: "COMPLETED" }],
  events: [{ id: "SIM-EVT-001", certificateId: "SIM-GEC-2026-0001", type: "ISSUE", at: "2026-02-20T09:00:00+08:00" }],
  evidence: [], market: [{ month: "2025-12", issued: 211, traded: 202 }, { month: "2026-04", issued: 237, traded: 71.1 }, { month: "2026-05", issued: 358, traded: 33.88 }]
});
const read = () => { if (!fs.existsSync(storeFile)) fs.writeFileSync(storeFile, JSON.stringify(seed(), null, 2)); return JSON.parse(fs.readFileSync(storeFile, "utf8")); };
const write = (db) => fs.writeFileSync(storeFile, JSON.stringify(db, null, 2));
const summary = (db) => { const issued = db.certificates.reduce((n, x) => n + x.quantity, 0); const available = db.certificates.filter(x => x.status === "HELD").reduce((n, x) => n + x.available, 0); const planned = db.contracts.reduce((n,x)=>n+x.energyMwh,0); const delivered = db.contracts.reduce((n,x)=>n+x.delivered,0); return { issued, available, frozen: db.certificates.filter(x=>x.status==="FROZEN").reduce((n,x)=>n+x.available,0), performance: planned ? delivered/planned : 0, shortfall: planned-delivered, retired: db.retirements.reduce((n,x)=>n+x.quantity,0) }; };
app.get("/api/health", (_, res) => res.json({ ok: true, service: "module6-local-api" }));
app.get("/api/demo", (_, res) => { const db = read(); res.json({ ...db, summary: summary(db) }); });
app.post("/api/reset", (_, res) => { const db = seed(); write(db); res.json({ ok: true, ...db, summary: summary(db) }); });
app.post("/api/demo", (req, res) => { try { const db = read(); const { action, input = {}, certificateId, eventType, quantityMwh, subjectId } = req.body;
  if (action === "event") { const c = db.certificates.find(x=>x.id===certificateId); if (!c) throw Error("未找到绿证"); if (eventType === "FREEZE") c.status="FROZEN"; else if (eventType === "UNFREEZE") c.status="HELD"; else if (eventType === "TRANSFER") { c.owner="综合能源服务商"; c.status="HELD"; } else throw Error("不支持的状态操作"); db.events.unshift({id:`EVT-${Date.now()}`,certificateId,type:eventType,at:new Date().toISOString()}); }
  else if (action === "retire") { const c=db.certificates.find(x=>x.id===certificateId); const qty=Number(quantityMwh); if (!c || c.status!=="HELD" || qty<=0 || qty>c.available) throw Error("核销校验未通过"); c.available-=qty; db.retirements.unshift({id:`RET-${Date.now()}`,certificateId,subject:subjectId||"数据中心",quantity:qty,date:new Date().toISOString().slice(0,10),status:"COMPLETED"}); }
  else if (action === "add_project") db.projects.unshift({id:input.id||`PRJ-${Date.now()}`,name:input.name||"模拟新能源项目",energyType:input.energyType||"SOLAR",province:input.province||"河北",capacityMw:Number(input.capacityMw||30),source:"模拟仿真"});
  else if (action === "add_contract") db.contracts.unshift({id:input.id||`GPC-${Date.now()}`,name:input.name||"模拟绿电合同",buyer:input.buyer||"数据中心",seller:input.seller||"发电企业",energyMwh:Number(input.energyMwh||1000),delivered:0,price:Number(input.price||340),status:"EFFECTIVE"});
  else throw Error("未知业务操作"); write(db); res.json({ ok:true, data:{...db,summary:summary(db)} });
 } catch (e) { res.status(400).json({ error:e.message }); } });
app.post("/api/evidence", upload.single("file"), (req,res) => { const db=read(); if (!req.file) return res.status(400).json({error:"请选择文件"}); const sha256=crypto.createHash("sha256").update(fs.readFileSync(req.file.path)).digest("hex"); const item={id:`DOC-${Date.now()}`,fileName:req.file.originalname,entityId:req.body.entityId||"GPC-2026-001",sha256,createdAt:new Date().toISOString()}; db.evidence.unshift(item); write(db); res.json({ok:true,...item}); });
app.listen(8786, "127.0.0.1", () => console.log("模块6后端已启动：http://127.0.0.1:8786/api/health"));
