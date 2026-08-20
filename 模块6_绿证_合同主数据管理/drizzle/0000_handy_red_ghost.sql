CREATE TABLE `certificate_event` (
	`id` text PRIMARY KEY NOT NULL,
	`certificate_id` text NOT NULL,
	`type` text NOT NULL,
	`event_time` text NOT NULL,
	`quantity_mwh` real NOT NULL,
	`from_owner_id` text,
	`to_owner_id` text,
	`transaction_id` text,
	`rule_version` text NOT NULL,
	`previous_hash` text,
	`event_hash` text NOT NULL
);
--> statement-breakpoint
CREATE INDEX `idx_event_certificate_time` ON `certificate_event` (`certificate_id`,`event_time`);--> statement-breakpoint
CREATE TABLE `green_certificate` (
	`id` text PRIMARY KEY NOT NULL,
	`project_id` text NOT NULL,
	`type` text NOT NULL,
	`quantity_mwh` real NOT NULL,
	`generation_start` text NOT NULL,
	`generation_end` text NOT NULL,
	`issue_date` text NOT NULL,
	`valid_until` text NOT NULL,
	`status` text NOT NULL,
	`owner_id` text NOT NULL,
	`attribute_province` text NOT NULL,
	`available_mwh` real NOT NULL
);
--> statement-breakpoint
CREATE INDEX `idx_certificate_owner_status` ON `green_certificate` (`owner_id`,`status`);--> statement-breakpoint
CREATE INDEX `idx_certificate_project` ON `green_certificate` (`project_id`);--> statement-breakpoint
CREATE TABLE `green_power_contract` (
	`id` text NOT NULL,
	`version` integer NOT NULL,
	`name` text NOT NULL,
	`status` text NOT NULL,
	`product_type` text NOT NULL,
	`seller_id` text NOT NULL,
	`buyer_id` text NOT NULL,
	`start_date` text NOT NULL,
	`end_date` text NOT NULL,
	`energy_mwh` real NOT NULL,
	`energy_price` real NOT NULL,
	`attribute_price` real NOT NULL,
	`region` text NOT NULL,
	`settlement_method` text NOT NULL,
	`source_hash` text NOT NULL
);
--> statement-breakpoint
CREATE UNIQUE INDEX `uq_contract_version` ON `green_power_contract` (`id`,`version`);--> statement-breakpoint
CREATE INDEX `idx_contract_status_period` ON `green_power_contract` (`status`,`start_date`);--> statement-breakpoint
CREATE TABLE `contract_delivery` (
	`id` text PRIMARY KEY NOT NULL,
	`contract_id` text NOT NULL,
	`interval_start` text NOT NULL,
	`scheduled_mwh` real NOT NULL,
	`metered_mwh` real NOT NULL,
	`settled_mwh` real NOT NULL,
	`shortfall_mwh` real NOT NULL,
	`energy_cost` real NOT NULL,
	`attribute_cost` real NOT NULL,
	`deviation_fee` real NOT NULL,
	`settlement_version` integer NOT NULL
);
--> statement-breakpoint
CREATE UNIQUE INDEX `uq_delivery_contract_interval` ON `contract_delivery` (`contract_id`,`interval_start`);--> statement-breakpoint
CREATE INDEX `idx_delivery_contract` ON `contract_delivery` (`contract_id`);--> statement-breakpoint
CREATE TABLE `evidence_document` (
	`id` text PRIMARY KEY NOT NULL,
	`entity_type` text NOT NULL,
	`entity_id` text NOT NULL,
	`file_name` text NOT NULL,
	`uri` text NOT NULL,
	`sha256` text NOT NULL,
	`source_type` text NOT NULL,
	`created_at` text NOT NULL,
	`version` integer NOT NULL
);
--> statement-breakpoint
CREATE INDEX `idx_evidence_entity` ON `evidence_document` (`entity_type`,`entity_id`);--> statement-breakpoint
CREATE TABLE `market_stat` (
	`month` text PRIMARY KEY NOT NULL,
	`issued_million` real NOT NULL,
	`traded_million` real NOT NULL,
	`green_power_million` real NOT NULL,
	`avg_price` real NOT NULL,
	`source_url` text NOT NULL
);
--> statement-breakpoint
CREATE TABLE `renewable_project` (
	`id` text NOT NULL,
	`version` integer NOT NULL,
	`name` text NOT NULL,
	`energy_type` text NOT NULL,
	`province` text NOT NULL,
	`capacity_mw` real NOT NULL,
	`grid_date` text NOT NULL,
	`meter_point_id` text NOT NULL,
	`external_id` text,
	`source_type` text NOT NULL,
	`valid_from` text NOT NULL
);
--> statement-breakpoint
CREATE UNIQUE INDEX `uq_project_version` ON `renewable_project` (`id`,`version`);--> statement-breakpoint
CREATE INDEX `idx_project_energy_type` ON `renewable_project` (`energy_type`);--> statement-breakpoint
CREATE TABLE `retirement_record` (
	`id` text PRIMARY KEY NOT NULL,
	`certificate_id` text NOT NULL,
	`subject_id` text NOT NULL,
	`retirement_date` text NOT NULL,
	`quantity_mwh` real NOT NULL,
	`claim_start` text NOT NULL,
	`claim_end` text NOT NULL,
	`claim_province` text NOT NULL,
	`consumption_mwh` real NOT NULL,
	`duplicate_flag` integer NOT NULL,
	`status` text NOT NULL,
	`rule_version` text NOT NULL
);
--> statement-breakpoint
CREATE INDEX `idx_retirement_subject_period` ON `retirement_record` (`subject_id`,`claim_start`);--> statement-breakpoint
CREATE INDEX `idx_retirement_certificate` ON `retirement_record` (`certificate_id`);