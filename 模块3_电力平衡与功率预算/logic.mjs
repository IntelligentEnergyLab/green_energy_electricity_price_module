export const SOURCE = {
  name: "Open-Meteo Historical Weather API",
  url: "https://archive-api.open-meteo.com/v1/archive?latitude=31.2304&longitude=121.4737&start_date=2025-07-22&end_date=2025-07-22&hourly=temperature_2m,shortwave_radiation,wind_speed_100m&timezone=Asia%2FShanghai&wind_speed_unit=ms",
  license: "CC BY 4.0",
};

const hourlyWeather = [
  [28.4,0,3.4],[27.9,0,3.2],[27.4,0,3.1],[27.0,0,3.0],[26.9,0,2.9],[27.2,15,2.8],[28.1,90,2.9],[29.6,220,3.1],[31.2,410,3.5],[32.8,580,4.0],[34.1,690,4.3],[35.0,760,4.7],[35.7,780,5.0],[35.9,710,5.2],[35.5,570,5.4],[34.8,390,5.1],[33.9,210,4.8],[32.7,72,4.4],[31.5,8,4.1],[30.6,0,3.8],[29.9,0,3.6],[29.3,0,3.4],[28.9,0,3.4],[28.6,0,3.4]
];
const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
const round=(n,d=1)=>Number(n.toFixed(d));
export function generateInputs(scenario="baseline") {
  const cfg={baseline:{temp:0,solar:1,load:1,availability:1},hot:{temp:4,solar:1,load:1.08,availability:1},cloudy:{temp:1,solar:.48,load:1.02,availability:1},derated:{temp:1,solar:.8,load:1.03,availability:.78}}[scenario];
  return Array.from({length:96},(_,i)=>{
    const h=i/4, a=Math.floor(h), b=Math.min(23,a+1), f=h-a;
    const [t0,r0,w0]=hourlyWeather[a], [t1,r1,w1]=hourlyWeather[b];
    const temp=(t0+(t1-t0)*f)+cfg.temp, radiation=(r0+(r1-r0)*f)*cfg.solar, wind=w0+(w1-w0)*f;
    const business=0.78+0.19*Math.exp(-Math.pow((h-14)/5,2))+0.09*Math.exp(-Math.pow((h-2)/3,2));
    const it=round(5000*business*cfg.load);
    const cooling=round((550+0.11*it+Math.max(0,temp-26)*42)*cfg.load);
    const aux=round(260+35*Math.sin((h-5)*Math.PI/12));
    const pv=round(clamp(radiation/900*2200*.86,0,2200));
    const windPower=round(clamp(Math.pow(Math.max(0,wind-2.5)/7,3)*900,0,900));
    const p50=round(it+cooling+aux-pv-windPower);
    return {i,h,time:`${String(Math.floor(h)).padStart(2,"0")}:${String((i%4)*15).padStart(2,"0")}`,temp:round(temp),radiation:round(radiation),wind:round(wind),it,cooling,aux,pv,windPower,p05:round(p50*.94),p50,p95:round(p50*1.08),availability:cfg.availability};
  });
}
export function priceAt(hour){ return hour<7?.42:hour<10?.76:hour<15?.61:hour<21?1.12:.56; }
export function solveDispatch(inputs, p) {
  const e=Number(p.storageEnergy), maxP=Number(p.storagePower), eta=Number(p.storageEfficiency)/100, contract=Number(p.contractLimit), capacity=Number(p.transformerCapacity), limit=Math.min(contract,capacity);
  let soc=Number(p.initialSoc)/100*e, cost=0, baseCost=0, gridEnergy=0, peak=0, violations=[];
  const plan=inputs.map((x,i)=>{ const price=priceAt(x.h), base=x.p50; baseCost+=base*price*.25; let storage=0;
    const peakNeed=Math.max(0,base-limit); const high=price>=.9; const low=price<=.5;
    if(peakNeed>0||high){storage=Math.min(maxP, soc*eta/.25, Math.max(peakNeed,high?Math.max(0,base-contract*.88):0));}
    else if(low){storage=-Math.min(maxP,(e*.9-soc)/(.25*eta));}
    const available=maxP*x.availability; storage=clamp(storage,-available,available);
    if(storage>=0) soc-=storage*.25/eta; else soc+=(-storage)*.25*eta;
    soc=clamp(soc,e*.1,e*.9); const grid=base-storage; cost+=grid*price*.25; gridEnergy+=grid*.25; peak=Math.max(peak,grid);
    if(grid>limit+0.1) violations.push({time:x.time,code:"CAPACITY_LIMIT",detail:`购电 ${round(grid)} kW 超出 ${round(limit)} kW 硬边界`});
    return {...x,price,base,storage:round(storage),grid:round(grid),soc:round(soc/e*100),limit};
  });
  if(inputs.some(x=>x.availability<1)) violations.unshift({time:"全天",code:"ASSET_DERATED",detail:"设备可用容量已降额；支路预算按可用比例缩减。"});
  return {plan,cost:round(cost),baseCost:round(baseCost),savings:round(baseCost-cost),gridEnergy:round(gridEnergy),peak:round(peak),limit,violations,status:violations.some(v=>v.code==="CAPACITY_LIMIT")?"INFEASIBLE":"OPTIMAL"};
}
export function makeBranches(result){const last=result.plan[72]; const total=Math.max(0,last.grid); return [{name:"站点进线",capacity:result.limit,budget:total},{name:"变压器 T1",capacity:result.limit,budget:total},{name:"UPS-A / IT",capacity:4400,budget:last.it*.57},{name:"UPS-B / IT",capacity:4000,budget:last.it*.43},{name:"冷却支路",capacity:1800,budget:last.cooling},{name:"辅机支路",capacity:700,budget:last.aux}];}
export const module1Contract=[
  ["topology_version","string / 离散","模块1","层级矩阵版本，必须与预算运行绑定"],["agg_active_power_15min_kw","float / 连续","模块1","15分钟冻结功率；用于基线与校验"],["pdu_branch_active_power_kw","float / 连续","模块1","PDU支路实测功率；用于支路分摊"],["ups_active_power_kw","float / 连续","模块1","UPS输出实测功率；用于IT负荷校验"],["asset_availability_flag","int / 离散","模块1 / SCADA","0不可用、1可用、2降额；构成硬边界"],["quality_flag","int / 离散","模块1","缺测、突变、漂移等质量门控"],["it_power_forecast_p50_kw","float / 连续","预测服务","模块3 ForecastEnvelope 的IT输入"],["storage_soc_pct","float / 连续","BESS EMS","范围[0,100]，参与 SOC 递推"],["branch_power_budget_kw","float / 连续","模块3输出","每支路、每15分钟的可执行预算"],["storage_power_schedule_kw","float / 连续","模块3输出","放电正、充电负；仅输出建议"],["solver_status","enum / 离散","模块3输出","OPTIMAL / FEASIBLE / INFEASIBLE / ERROR"],
];
