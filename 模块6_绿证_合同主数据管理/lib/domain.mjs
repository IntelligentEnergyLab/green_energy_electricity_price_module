export const EVENT_TRANSITIONS = {
  ISSUE: [null, "ISSUED"],
  HOLD: ["ISSUED", "HELD"],
  TRANSFER: ["HELD", "TRANSFERRED"],
  FREEZE: ["HELD", "FROZEN"],
  UNFREEZE: ["FROZEN", "HELD"],
  RETIRE: ["HELD", "RETIRED"],
  CANCEL: ["ISSUED", "CANCELLED"],
  CORRECT: ["*", "*"],
};

export function certificatesFromEnergy(energyKwh, carryKwh = 0) {
  const total = Math.max(0, Number(energyKwh)) + Math.max(0, Number(carryKwh));
  return { certificates: Math.floor(total / 1000), carryKwh: Number((total % 1000).toFixed(3)) };
}

export function certificateValidUntil(generationPeriod) {
  const [year, month] = generationPeriod.slice(0, 7).split("-").map(Number);
  return new Date(Date.UTC(year, month + 24, 0)).toISOString().slice(0, 10);
}

export function assertTransition(currentStatus, eventType) {
  const transition = EVENT_TRANSITIONS[eventType];
  if (!transition) throw new Error(`未知事件类型：${eventType}`);
  if (transition[0] !== "*" && transition[0] !== currentStatus) {
    throw new Error(`${currentStatus ?? "空状态"} 不允许执行 ${eventType}`);
  }
  return transition[1] === "*" ? currentStatus : transition[1];
}

export function deliveryMetrics(scheduled, metered, settled, energyPrice, attributePrice, deviationRate = 0.18) {
  const plan = Number(scheduled);
  const actual = Number(metered);
  const final = Number(settled);
  const shortfall = Math.max(plan - final, 0);
  const overDelivery = Math.max(final - plan, 0);
  const performanceRate = plan > 0 ? final / plan : 0;
  const energyCost = final * Number(energyPrice);
  const attributeCost = final * Number(attributePrice);
  const deviationFee = Math.abs(actual - plan) * Number(energyPrice) * Number(deviationRate);
  return { shortfall, overDelivery, performanceRate, energyCost, attributeCost, deviationFee, totalCost: energyCost + attributeCost + deviationFee };
}

export function validateRetirement(input) {
  const errors = [];
  if (input.status !== "HELD") errors.push("只有 HELD 状态的绿证可以核销");
  if (input.ownerId !== input.subjectId) errors.push("核销主体不是当前持有人");
  if (input.generationYear !== input.claimYear) errors.push("2026年起生产年必须与消费年一致");
  if (input.attributeProvince !== input.claimProvince) errors.push("环境权益归属省份与声明地点不一致");
  if (Number(input.quantityMwh) > Number(input.availableMwh)) errors.push("核销量超过可用权益余额");
  if (Number(input.quantityMwh) > Number(input.actualConsumptionMwh)) errors.push("核销量超过场景实际用电量");
  if (input.duplicate) errors.push("证书已被分配或声明，存在重复权益风险");
  if (input.validUntil && input.retirementDate > input.validUntil) errors.push("证书已超过有效期");
  return { ok: errors.length === 0, errors };
}

export function simulateGeneration(capacityMw, energyType, monthIndex, days = 30) {
  const baseFactors = { SOLAR: 0.176, WIND: 0.312, HYDRO: 0.42, BIOMASS: 0.68 };
  const seasonal = energyType === "SOLAR"
    ? [0.72,0.79,0.93,1.04,1.14,1.2,1.19,1.13,1.03,0.91,0.77,0.69][monthIndex]
    : energyType === "WIND"
      ? [1.16,1.09,1.02,0.96,0.9,0.84,0.79,0.82,0.94,1.03,1.12,1.19][monthIndex]
      : 1;
  return Number((capacityMw * 24 * days * (baseFactors[energyType] ?? 0.25) * seasonal * 0.97 * 0.985).toFixed(3));
}

export function deterministicDeviation(index) {
  return Number((Math.sin((index + 1) * 1.618) * 0.045 + Math.cos((index + 2) * 0.77) * 0.018).toFixed(6));
}
