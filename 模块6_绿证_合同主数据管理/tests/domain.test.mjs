import assert from "node:assert/strict";
import test from "node:test";
import { assertTransition, certificateValidUntil, certificatesFromEnergy, deliveryMetrics, deterministicDeviation, simulateGeneration, validateRetirement } from "../lib/domain.mjs";

test("绿证按1000kWh核发且余量结转",()=>{
  assert.deepEqual(certificatesFromEnergy(2850,375),{certificates:3,carryKwh:225});
  assert.deepEqual(certificatesFromEnergy(999.5,0),{certificates:0,carryKwh:999.5});
});

test("有效期到生产月第24月末",()=>assert.equal(certificateValidUntil("2026-02-01"),"2028-02-29"));

test("状态机阻止冻结证书转让",()=>{
  assert.equal(assertTransition("HELD","FREEZE"),"FROZEN");
  assert.throws(()=>assertTransition("FROZEN","TRANSFER"),/不允许/);
  assert.equal(assertTransition("FROZEN","UNFREEZE"),"HELD");
});

test("合同履约与金额可以复算",()=>{
  const m=deliveryMetrics(1000,970,950,350,5.8);
  assert.equal(m.shortfall,50); assert.equal(m.performanceRate,.95);
  assert.equal(m.energyCost,332500); assert.equal(m.attributeCost,5510);
  assert.equal(m.deviationFee,1890); assert.equal(m.totalCost,339900);
});

test("核销校验覆盖生产年、所有权、地区、用电量与重复声明",()=>{
  const base={status:"HELD",ownerId:"A",subjectId:"A",generationYear:"2026",claimYear:"2026",attributeProvince:"北京",claimProvince:"北京",quantityMwh:500,availableMwh:600,actualConsumptionMwh:800,duplicate:false,validUntil:"2028-01-31",retirementDate:"2026-08-20"};
  assert.deepEqual(validateRetirement(base),{ok:true,errors:[]});
  const bad=validateRetirement({...base,claimYear:"2027",quantityMwh:900,duplicate:true});
  assert.equal(bad.ok,false); assert.equal(bad.errors.length,4);
});

test("仿真发电与偏差在固定输入下可重复",()=>{
  assert.equal(simulateGeneration(40,"SOLAR",6,31),5955.257);
  assert.equal(deterministicDeviation(3),deterministicDeviation(3));
});
