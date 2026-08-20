import { index, integer, real, sqliteTable, text, uniqueIndex } from "drizzle-orm/sqlite-core";

export const projects = sqliteTable("renewable_project", {
  id: text("id").notNull(), version: integer("version").notNull(), name: text("name").notNull(),
  energyType: text("energy_type").notNull(), province: text("province").notNull(), capacityMw: real("capacity_mw").notNull(),
  gridDate: text("grid_date").notNull(), meterPointId: text("meter_point_id").notNull(), externalId: text("external_id"),
  sourceType: text("source_type").notNull(), validFrom: text("valid_from").notNull(),
}, (t) => [uniqueIndex("uq_project_version").on(t.id, t.version), index("idx_project_energy_type").on(t.energyType)]);

export const certificates = sqliteTable("green_certificate", {
  id: text("id").primaryKey(), projectId: text("project_id").notNull(), type: text("type").notNull(),
  quantityMwh: real("quantity_mwh").notNull(), generationStart: text("generation_start").notNull(), generationEnd: text("generation_end").notNull(),
  issueDate: text("issue_date").notNull(), validUntil: text("valid_until").notNull(), status: text("status").notNull(),
  ownerId: text("owner_id").notNull(), attributeProvince: text("attribute_province").notNull(), availableMwh: real("available_mwh").notNull(),
}, (t) => [index("idx_certificate_owner_status").on(t.ownerId, t.status), index("idx_certificate_project").on(t.projectId)]);

export const certificateEvents = sqliteTable("certificate_event", {
  id: text("id").primaryKey(), certificateId: text("certificate_id").notNull(), type: text("type").notNull(),
  eventTime: text("event_time").notNull(), quantityMwh: real("quantity_mwh").notNull(), fromOwnerId: text("from_owner_id"),
  toOwnerId: text("to_owner_id"), transactionId: text("transaction_id"), ruleVersion: text("rule_version").notNull(),
  previousHash: text("previous_hash"), eventHash: text("event_hash").notNull(),
}, (t) => [index("idx_event_certificate_time").on(t.certificateId, t.eventTime)]);

export const contracts = sqliteTable("green_power_contract", {
  id: text("id").notNull(), version: integer("version").notNull(), name: text("name").notNull(), status: text("status").notNull(),
  productType: text("product_type").notNull(), sellerId: text("seller_id").notNull(), buyerId: text("buyer_id").notNull(),
  startDate: text("start_date").notNull(), endDate: text("end_date").notNull(), energyMwh: real("energy_mwh").notNull(),
  energyPrice: real("energy_price").notNull(), attributePrice: real("attribute_price").notNull(), region: text("region").notNull(),
  settlementMethod: text("settlement_method").notNull(), sourceHash: text("source_hash").notNull(),
}, (t) => [uniqueIndex("uq_contract_version").on(t.id, t.version), index("idx_contract_status_period").on(t.status, t.startDate)]);

export const deliveries = sqliteTable("contract_delivery", {
  id: text("id").primaryKey(), contractId: text("contract_id").notNull(), intervalStart: text("interval_start").notNull(),
  scheduledMwh: real("scheduled_mwh").notNull(), meteredMwh: real("metered_mwh").notNull(), settledMwh: real("settled_mwh").notNull(),
  shortfallMwh: real("shortfall_mwh").notNull(), energyCost: real("energy_cost").notNull(), attributeCost: real("attribute_cost").notNull(),
  deviationFee: real("deviation_fee").notNull(), settlementVersion: integer("settlement_version").notNull(),
}, (t) => [uniqueIndex("uq_delivery_contract_interval").on(t.contractId, t.intervalStart), index("idx_delivery_contract").on(t.contractId)]);

export const retirements = sqliteTable("retirement_record", {
  id: text("id").primaryKey(), certificateId: text("certificate_id").notNull(), subjectId: text("subject_id").notNull(),
  retirementDate: text("retirement_date").notNull(), quantityMwh: real("quantity_mwh").notNull(), claimStart: text("claim_start").notNull(),
  claimEnd: text("claim_end").notNull(), claimProvince: text("claim_province").notNull(), consumptionMwh: real("consumption_mwh").notNull(),
  duplicateFlag: integer("duplicate_flag").notNull(), status: text("status").notNull(), ruleVersion: text("rule_version").notNull(),
}, (t) => [index("idx_retirement_subject_period").on(t.subjectId, t.claimStart), index("idx_retirement_certificate").on(t.certificateId)]);

export const evidence = sqliteTable("evidence_document", {
  id: text("id").primaryKey(), entityType: text("entity_type").notNull(), entityId: text("entity_id").notNull(),
  fileName: text("file_name").notNull(), uri: text("uri").notNull(), sha256: text("sha256").notNull(),
  sourceType: text("source_type").notNull(), createdAt: text("created_at").notNull(), version: integer("version").notNull(),
}, (t) => [index("idx_evidence_entity").on(t.entityType, t.entityId)]);

export const marketStats = sqliteTable("market_stat", {
  month: text("month").primaryKey(), issuedMillion: real("issued_million").notNull(), tradedMillion: real("traded_million").notNull(),
  greenPowerMillion: real("green_power_million").notNull(), avgPrice: real("avg_price").notNull(), sourceUrl: text("source_url").notNull(),
});
