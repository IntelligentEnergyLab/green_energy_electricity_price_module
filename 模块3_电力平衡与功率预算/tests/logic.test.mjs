import test from 'node:test';
import assert from 'node:assert/strict';
import { generateInputs, solveDispatch } from '../logic.mjs';
test('基准场景产生完整15分钟输入',()=>{const x=generateInputs();assert.equal(x.length,96);assert.ok(x.every(v=>v.p05<=v.p50&&v.p50<=v.p95));});
test('储能计划保持SOC边界',()=>{const r=solveDispatch(generateInputs(),{contractLimit:7200,transformerCapacity:7600,initialSoc:55,storageEnergy:6000,storagePower:1800,storageEfficiency:92});assert.ok(r.plan.every(v=>v.soc>=10&&v.soc<=90));assert.ok(r.plan.every(v=>Math.abs(v.storage)<=1800));});
test('功率平衡和降额场景可计算',()=>{for(const s of ['baseline','hot','cloudy','derated']){const r=solveDispatch(generateInputs(s),{contractLimit:7200,transformerCapacity:7600,initialSoc:55,storageEnergy:6000,storagePower:1800,storageEfficiency:92});assert.equal(r.plan.length,96);assert.ok(r.plan.every(v=>Math.abs(v.grid-(v.it+v.cooling+v.aux-v.pv-v.windPower-v.storage))<1));}const d=solveDispatch(generateInputs('derated'),{contractLimit:7200,transformerCapacity:7600,initialSoc:55,storageEnergy:6000,storagePower:1800,storageEfficiency:92});assert.ok(d.violations.some(v=>v.code==='ASSET_DERATED'));});
