/* eslint-disable @typescript-eslint/no-explicit-any */
import { env } from "cloudflare:workers";
import { assertTransition, deliveryMetrics, validateRetirement } from "@/lib/domain.mjs";

export const dynamic = "force-dynamic";
const RULE = "NEA-2025-107";

async function sha(value: string) {
  const bytes = new TextEncoder().encode(value);
  return [...new Uint8Array(await crypto.subtle.digest("SHA-256", bytes))].map((x) => x.toString(16).padStart(2, "0")).join("");
}

const schema = [
  "CREATE TABLE IF NOT EXISTS renewable_project (id TEXT NOT NULL, version INTEGER NOT NULL, name TEXT NOT NULL, energy_type TEXT NOT NULL, province TEXT NOT NULL, capacity_mw REAL NOT NULL, grid_date TEXT NOT NULL, meter_point_id TEXT NOT NULL, external_id TEXT, source_type TEXT NOT NULL, valid_from TEXT NOT NULL, PRIMARY KEY(id,version))",
  "CREATE UNIQUE INDEX IF NOT EXISTS uq_project_version ON renewable_project(id,version)",
  "CREATE INDEX IF NOT EXISTS idx_project_energy_type ON renewable_project(energy_type)",
  "CREATE TABLE IF NOT EXISTS green_certificate (id TEXT PRIMARY KEY, project_id TEXT NOT NULL, type TEXT NOT NULL, quantity_mwh REAL NOT NULL, generation_start TEXT NOT NULL, generation_end TEXT NOT NULL, issue_date TEXT NOT NULL, valid_until TEXT NOT NULL, status TEXT NOT NULL, owner_id TEXT NOT NULL, attribute_province TEXT NOT NULL, available_mwh REAL NOT NULL)",
  "CREATE INDEX IF NOT EXISTS idx_certificate_owner_status ON green_certificate(owner_id,status)",
  "CREATE TABLE IF NOT EXISTS certificate_event (id TEXT PRIMARY KEY, certificate_id TEXT NOT NULL, type TEXT NOT NULL, event_time TEXT NOT NULL, quantity_mwh REAL NOT NULL, from_owner_id TEXT, to_owner_id TEXT, transaction_id TEXT, rule_version TEXT NOT NULL, previous_hash TEXT, event_hash TEXT NOT NULL)",
  "CREATE INDEX IF NOT EXISTS idx_event_certificate_time ON certificate_event(certificate_id,event_time)",
  "CREATE TABLE IF NOT EXISTS green_power_contract (id TEXT NOT NULL, version INTEGER NOT NULL, name TEXT NOT NULL, status TEXT NOT NULL, product_type TEXT NOT NULL, seller_id TEXT NOT NULL, buyer_id TEXT NOT NULL, start_date TEXT NOT NULL, end_date TEXT NOT NULL, energy_mwh REAL NOT NULL, energy_price REAL NOT NULL, attribute_price REAL NOT NULL, region TEXT NOT NULL, settlement_method TEXT NOT NULL, source_hash TEXT NOT NULL, PRIMARY KEY(id,version))",
  "CREATE INDEX IF NOT EXISTS idx_contract_status_period ON green_power_contract(status,start_date)",
  "CREATE TABLE IF NOT EXISTS contract_delivery (id TEXT PRIMARY KEY, contract_id TEXT NOT NULL, interval_start TEXT NOT NULL, scheduled_mwh REAL NOT NULL, metered_mwh REAL NOT NULL, settled_mwh REAL NOT NULL, shortfall_mwh REAL NOT NULL, energy_cost REAL NOT NULL, attribute_cost REAL NOT NULL, deviation_fee REAL NOT NULL, settlement_version INTEGER NOT NULL)",
  "CREATE UNIQUE INDEX IF NOT EXISTS uq_delivery_contract_interval ON contract_delivery(contract_id,interval_start)",
  "CREATE TABLE IF NOT EXISTS retirement_record (id TEXT PRIMARY KEY, certificate_id TEXT NOT NULL, subject_id TEXT NOT NULL, retirement_date TEXT NOT NULL, quantity_mwh REAL NOT NULL, claim_start TEXT NOT NULL, claim_end TEXT NOT NULL, claim_province TEXT NOT NULL, consumption_mwh REAL NOT NULL, duplicate_flag INTEGER NOT NULL, status TEXT NOT NULL, rule_version TEXT NOT NULL)",
  "CREATE INDEX IF NOT EXISTS idx_retirement_subject_period ON retirement_record(subject_id,claim_start)",
  "CREATE TABLE IF NOT EXISTS evidence_document (id TEXT PRIMARY KEY, entity_type TEXT NOT NULL, entity_id TEXT NOT NULL, file_name TEXT NOT NULL, uri TEXT NOT NULL, sha256 TEXT NOT NULL, source_type TEXT NOT NULL, created_at TEXT NOT NULL, version INTEGER NOT NULL)",
  "CREATE INDEX IF NOT EXISTS idx_evidence_entity ON evidence_document(entity_type,entity_id)",
  "CREATE TABLE IF NOT EXISTS market_stat (month TEXT PRIMARY KEY, issued_million REAL NOT NULL, traded_million REAL NOT NULL, green_power_million REAL NOT NULL, avg_price REAL NOT NULL, source_url TEXT NOT NULL)",
];

const projects = [
  ["PRJ-SOLAR-01","Aksai A","SOLAR","甘肃",20,"2015-06-30","SIM-MP-6201","WKS0070352"],
  ["PRJ-SOLAR-02","Aksu 1","SOLAR","新疆",40,"2016-09-15","SIM-MP-6501","WKS0065982"],
  ["PRJ-SOLAR-03","Aksu A","SOLAR","新疆",40,"2017-03-20","SIM-MP-6502","WKS0065981"],
  ["PRJ-WIND-01","Abag Banner Huiteng Liang Phase 1","WIND","内蒙古",49,"2014-11-01","SIM-MP-1501","WRI1072152"],
  ["PRJ-WIND-02","Anhui Laian Baoshan Wind","WIND","安徽",49,"2018-07-01","SIM-MP-3401","WRI1071797"],
  ["PRJ-WIND-03","Anhui Laian Longtougang Wind","WIND","安徽",49,"2018-12-01","SIM-MP-3402","WRI1071802"],
  ["PRJ-HYDRO-01","Aba Minjiang River Jiangseba","HYDRO","四川",128,"2013-05-01","SIM-MP-5101","WRI1072501"],
  ["PRJ-HYDRO-02","Ahai","HYDRO","云南",4750,"2012-12-01","SIM-MP-5301","WRI1000457"],
  ["PRJ-HYDRO-03","Alashan","HYDRO","内蒙古",9,"2015-08-01","SIM-MP-1502","WRI1071447"],
];

async function ensureDb() {
  const db = env.DB;
  await db.batch(schema.map((s) => db.prepare(s)));
  const count = await db.prepare("SELECT (SELECT COUNT(*) FROM renewable_project) AS p,(SELECT COUNT(*) FROM green_certificate) AS c,(SELECT COUNT(*) FROM certificate_event) AS e,(SELECT COUNT(*) FROM green_power_contract) AS k").first<{p:number;c:number;e:number;k:number}>();
  if ((count?.p??0)>0 && (count?.c??0)>0 && (count?.e??0)>0 && (count?.k??0)>0) return;
  await db.batch(projects.map((p) => db.prepare("INSERT OR IGNORE INTO renewable_project VALUES (?,?,?,?,?,?,?,?,?,?,?)").bind(p[0],1,p[1],p[2],p[3],p[4],p[5],p[6],p[7],"OPEN_WRI_CC_BY_4.0","2026-08-20")));
  const certs = [
    ["SIM-GEC-2026-0001","PRJ-WIND-01","TRADEABLE",12000,"2026-01-01","2026-01-31","2026-02-20","2028-01-31","HELD","ORG-GENERATOR-01","内蒙古",12000],
    ["SIM-GEC-2026-0002","PRJ-SOLAR-02","TRADEABLE",8000,"2026-02-01","2026-02-28","2026-03-20","2028-02-29","HELD","ORG-DATACENTER-01","北京",7420],
    ["SIM-GEC-2026-0003","PRJ-WIND-02","TRADEABLE",7200,"2026-03-01","2026-03-31","2026-04-20","2028-03-31","FROZEN","ORG-SERVICE-01","安徽",7200],
    ["SIM-GEC-2025-0004","PRJ-SOLAR-01","TRADEABLE",6000,"2025-08-01","2025-08-31","2025-09-20","2027-08-31","HELD","ORG-DATACENTER-01","北京",6000],
  ];
  await db.batch(certs.map((c) => db.prepare("INSERT OR IGNORE INTO green_certificate VALUES (?,?,?,?,?,?,?,?,?,?,?,?)").bind(...c)));
  const baseEvents = certs.map((c, i) => ({id:`SIM-EVT-ISSUE-${i+1}`,cid:c[0],time:`${c[6]}T09:00:00+08:00`,q:c[3],to:c[9]}));
  for (const e of baseEvents) {
    const h = await sha(JSON.stringify(e));
    await db.prepare("INSERT OR IGNORE INTO certificate_event VALUES (?,?,?,?,?,?,?,?,?,?,?)").bind(e.id,e.cid,"ISSUE",e.time,e.q,null,e.to,null,RULE,null,h).run();
  }
  const contracts = [
    ["GPC-2026-001",1,"华北风电年度双边","EFFECTIVE","ANNUAL_BILATERAL","ORG-GENERATOR-01","ORG-DATACENTER-01","2026-01-01","2026-12-31",12000,348,5.4,"北京","MONTHLY","SIM-HASH-CONTRACT-001"],
    ["GPC-2026-002",1,"西北光伏月度交易","EFFECTIVE","MONTHLY_GREEN_POWER","ORG-SERVICE-01","ORG-DATACENTER-01","2026-01-01","2026-12-31",8000,326,5.9,"北京","MONTHLY","SIM-HASH-CONTRACT-002"],
    ["GPC-2026-003",2,"华东风电代理采购","SUSPENDED","AGENCY","ORG-GENERATOR-02","ORG-SERVICE-01","2026-03-01","2026-12-31",7200,355,5.8,"安徽","MONTHLY","SIM-HASH-CONTRACT-003"],
  ];
  await db.batch(contracts.map((c) => db.prepare("INSERT OR IGNORE INTO green_power_contract VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)").bind(...c)));
  const deliveryInputs = [["GPC-2026-001",1000,985,985,348,5.4],["GPC-2026-002",800,746,724,326,5.9],["GPC-2026-003",720,681,671,355,5.8]];
  await db.batch(deliveryInputs.map((d,i) => { const m=deliveryMetrics(d[1],d[2],d[3],d[4],d[5]); return db.prepare("INSERT OR IGNORE INTO contract_delivery VALUES (?,?,?,?,?,?,?,?,?,?,?)").bind(`SIM-DEL-${i+1}`,d[0],`2026-0${i+1}-01`,d[1],d[2],d[3],m.shortfall,m.energyCost,m.attributeCost,m.deviationFee,1); }));
  await db.batch([
    db.prepare("INSERT OR IGNORE INTO retirement_record VALUES (?,?,?,?,?,?,?,?,?,?,?,?)").bind("SIM-RET-001","SIM-GEC-2026-0002","ORG-DATACENTER-01","2026-07-15",580,"2026-01-01","2026-06-30","北京",18200,0,"COMPLETED",RULE),
    db.prepare("INSERT OR IGNORE INTO market_stat VALUES (?,?,?,?,?,?)").bind("2025-12",211,202,22.75,5.15,"https://www.nea.gov.cn/20260122/4494e983105a4dae9a791611d8e46dcd/c.html"),
    db.prepare("INSERT OR IGNORE INTO market_stat VALUES (?,?,?,?,?,?)").bind("2026-04",237,71.10,29.72,5.84,"https://www.nea.gov.cn/20260602/a7e494c0ee274b839b9febc63b74d861/c.html"),
    db.prepare("INSERT OR IGNORE INTO market_stat VALUES (?,?,?,?,?,?)").bind("2026-05",358,33.88,0,-1,"https://gec.nea.gov.cn/"),
  ]);
  await db.prepare("PRAGMA optimize").run();
}

async function queryAll() {
  const db=env.DB;
  const [p,c,e,k,d,r,v,m] = await Promise.all([
    db.prepare("SELECT * FROM renewable_project ORDER BY energy_type,id").all(),
    db.prepare("SELECT * FROM green_certificate ORDER BY issue_date DESC").all(),
    db.prepare("SELECT * FROM certificate_event ORDER BY event_time DESC").all(),
    db.prepare("SELECT * FROM green_power_contract ORDER BY id,version DESC").all(),
    db.prepare("SELECT * FROM contract_delivery ORDER BY interval_start").all(),
    db.prepare("SELECT * FROM retirement_record ORDER BY retirement_date DESC").all(),
    db.prepare("SELECT * FROM evidence_document ORDER BY created_at DESC").all(),
    db.prepare("SELECT * FROM market_stat ORDER BY month").all(),
  ]);
  const certs=c.results as Record<string,unknown>[];
  const contracts=k.results as Record<string,unknown>[];
  const deliveries=d.results as Record<string,unknown>[];
  const issued=certs.reduce((s,x)=>s+Number(x.quantity_mwh),0), totalBalance=certs.reduce((s,x)=>s+Number(x.available_mwh),0);
  const available=certs.filter(x=>x.status==="HELD").reduce((s,x)=>s+Number(x.available_mwh),0);
  const scheduled=deliveries.reduce((s,x)=>s+Number(x.scheduled_mwh),0), settled=deliveries.reduce((s,x)=>s+Number(x.settled_mwh),0);
  return { projects:p.results, certificates:certs, events:e.results, contracts, deliveries, retirements:r.results, evidence:v.results, market:m.results,
    summary:{issued,available,frozen:certs.filter(x=>x.status==="FROZEN").reduce((s,x)=>s+Number(x.available_mwh),0),retired:issued-totalBalance,performance:scheduled?settled/scheduled:0,shortfall:Math.max(scheduled-settled,0),riskCount:6,greenCoverage:0.713} };
}

export async function GET() {
  try { await ensureDb(); return Response.json(await queryAll()); }
  catch (error) { return Response.json({error:error instanceof Error?error.message:"数据库错误"},{status:500}); }
}

export async function POST(request: Request) {
  try {
    await ensureDb(); const body=await request.json() as Record<string,any>; const db=env.DB;
    if (body.action==="precheck_retirement") return Response.json(validateRetirement(body.input));
    if (body.action==="retire") {
      const cert=await db.prepare("SELECT * FROM green_certificate WHERE id=?").bind(body.certificateId).first<Record<string,any>>();
      if(!cert) throw new Error("证书不存在");
      const duplicate=await db.prepare("SELECT COUNT(*) AS n FROM retirement_record WHERE certificate_id=? AND status='COMPLETED'").bind(cert.id).first<{n:number}>();
      const input={status:cert.status,ownerId:cert.owner_id,subjectId:body.subjectId,generationYear:String(cert.generation_start).slice(0,4),claimYear:String(body.claimStart).slice(0,4),attributeProvince:cert.attribute_province,claimProvince:body.claimProvince,quantityMwh:Number(body.quantityMwh),availableMwh:Number(cert.available_mwh),actualConsumptionMwh:Number(body.consumptionMwh),duplicate:(duplicate?.n??0)>0,validUntil:cert.valid_until,retirementDate:body.retirementDate};
      const check=validateRetirement(input); if(!check.ok) return Response.json(check,{status:422});
      const id=`SIM-RET-${Date.now()}`; const remaining=Number(cert.available_mwh)-Number(body.quantityMwh); const eventId=`SIM-EVT-RET-${Date.now()}`;
      const prev=await db.prepare("SELECT event_hash FROM certificate_event WHERE certificate_id=? ORDER BY event_time DESC LIMIT 1").bind(cert.id).first<{event_hash:string}>();
      const eventHash=await sha(JSON.stringify({eventId,certificateId:cert.id,quantity:body.quantityMwh,previousHash:prev?.event_hash}));
      await db.batch([
        db.prepare("INSERT INTO retirement_record VALUES (?,?,?,?,?,?,?,?,?,?,?,?)").bind(id,cert.id,body.subjectId,body.retirementDate,body.quantityMwh,body.claimStart,body.claimEnd,body.claimProvince,body.consumptionMwh,0,"COMPLETED",RULE),
        db.prepare("INSERT INTO certificate_event VALUES (?,?,?,?,?,?,?,?,?,?,?)").bind(eventId,cert.id,"RETIRE",`${body.retirementDate}T12:00:00+08:00`,body.quantityMwh,cert.owner_id,null,null,RULE,prev?.event_hash??null,eventHash),
        db.prepare("UPDATE green_certificate SET available_mwh=?,status=? WHERE id=?").bind(remaining,remaining===0?"RETIRED":"HELD",cert.id),
      ]);
    } else if(body.action==="event") {
      const cert=await db.prepare("SELECT * FROM green_certificate WHERE id=?").bind(body.certificateId).first<Record<string,any>>(); if(!cert) throw new Error("证书不存在");
      const next=assertTransition(cert.status,body.eventType); const eventId=body.eventId||`SIM-EVT-${Date.now()}`;
      const duplicate=await db.prepare("SELECT id FROM certificate_event WHERE id=?").bind(eventId).first(); if(duplicate) throw new Error("事件幂等键已存在");
      const prev=await db.prepare("SELECT event_hash FROM certificate_event WHERE certificate_id=? ORDER BY event_time DESC LIMIT 1").bind(cert.id).first<{event_hash:string}>();
      const owner=body.eventType==="TRANSFER"?(body.toOwnerId||cert.owner_id):cert.owner_id; const h=await sha(JSON.stringify({eventId,certificateId:cert.id,type:body.eventType,previousHash:prev?.event_hash}));
      await db.batch([
        db.prepare("INSERT INTO certificate_event VALUES (?,?,?,?,?,?,?,?,?,?,?)").bind(eventId,cert.id,body.eventType,new Date().toISOString(),body.quantityMwh||cert.available_mwh,cert.owner_id,owner,body.transactionId||null,RULE,prev?.event_hash??null,h),
        db.prepare("UPDATE green_certificate SET status=?,owner_id=? WHERE id=?").bind(next,owner,cert.id),
      ]);
    } else if(body.action==="add_project") {
      const x=body.input; await db.prepare("INSERT INTO renewable_project VALUES (?,?,?,?,?,?,?,?,?,?,?)").bind(x.id,1,x.name,x.energyType,x.province,x.capacityMw,x.gridDate,x.meterPointId,x.externalId||null,x.sourceType||"SIMULATED","2026-08-20").run();
    } else if(body.action==="add_contract") {
      const x=body.input; const h=await sha(JSON.stringify(x)); await db.prepare("INSERT INTO green_power_contract VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)").bind(x.id,1,x.name,"EFFECTIVE",x.productType,x.sellerId,x.buyerId,x.startDate,x.endDate,x.energyMwh,x.energyPrice,x.attributePrice,x.region,"MONTHLY",h).run();
    } else if(body.action==="add_delivery") {
      const x=body.input; const con=await db.prepare("SELECT * FROM green_power_contract WHERE id=? ORDER BY version DESC LIMIT 1").bind(x.contractId).first<Record<string,any>>(); if(!con) throw new Error("合同不存在"); const m=deliveryMetrics(x.scheduledMwh,x.meteredMwh,x.settledMwh,con.energy_price,con.attribute_price);
      await db.prepare("INSERT INTO contract_delivery VALUES (?,?,?,?,?,?,?,?,?,?,?)").bind(`SIM-DEL-${Date.now()}`,x.contractId,x.intervalStart,x.scheduledMwh,x.meteredMwh,x.settledMwh,m.shortfall,m.energyCost,m.attributeCost,m.deviationFee,1).run();
    } else throw new Error("未知操作");
    return Response.json({ok:true,data:await queryAll()});
  } catch(error) { return Response.json({error:error instanceof Error?error.message:"请求失败"},{status:400}); }
}
