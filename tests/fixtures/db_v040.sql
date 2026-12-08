BEGIN TRANSACTION;
CREATE TABLE application_documents (
	id VARCHAR(36) NOT NULL, 
	application_id VARCHAR(36) NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	version INTEGER NOT NULL, 
	content TEXT NOT NULL, 
	guardrail JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_doc_version UNIQUE (application_id, kind, version), 
	FOREIGN KEY(application_id) REFERENCES applications (id) ON DELETE CASCADE
);
INSERT INTO "application_documents" VALUES('66a13267-9c2f-4360-8314-14aafb94d7b5','2ab208a3-0265-4690-b5bb-4df8919d99ce','cv',1,'# Budi Santoso

## Keterampilan
python, sql

## Pengalaman
### Intern — Acme (2024–2025)
','{"ok": true, "unsupported_skills": [], "unsupported_companies": [], "unsupported_certifications": [], "unsupported_titles": [], "unsupported_periods": [], "unsupported_education": [], "unsupported_metrics": [], "review_required": [], "attested_claims": [], "evidence": {"company:acme": "experiences[0]"}}','2026-12-08 04:51:23.507011','2026-12-08 04:51:23.507013');
INSERT INTO "application_documents" VALUES('6cda46f5-6a44-466b-b25c-9f6b7486aacc','2ab208a3-0265-4690-b5bb-4df8919d99ce','cover_letter',1,'Kepada Tim Rekrutmen Acme,

Saya tertarik pada posisi Python Developer di Acme.
Keterampilan saya yang relevan dengan posisi ini: python.
Saat ini/terakhir saya bekerja sebagai Intern di Acme.

[Tambahkan alasan pribadi Anda tertarik pada perusahaan ini — bagian ini sengaja dikosongkan agar tidak dikarang.]

Hormat saya,
Budi Santoso
','{"ok": true, "unsupported_skills": [], "unsupported_companies": [], "unsupported_certifications": [], "unsupported_titles": [], "unsupported_periods": [], "unsupported_education": [], "unsupported_metrics": [], "review_required": [], "attested_claims": [], "evidence": {"company:acme": "experiences[0]"}}','2026-12-08 04:51:23.507017','2026-12-08 04:51:23.507017');
CREATE TABLE application_events (
	id VARCHAR(36) NOT NULL, 
	application_id VARCHAR(36) NOT NULL, 
	event_type VARCHAR(50) NOT NULL, 
	actor VARCHAR(20) NOT NULL, 
	payload JSON NOT NULL, 
	occurred_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(application_id) REFERENCES applications (id) ON DELETE CASCADE
);
INSERT INTO "application_events" VALUES('906c5728-39de-48cb-b704-5b7be4a964d9','2ab208a3-0265-4690-b5bb-4df8919d99ce','created','user','{"mode": "manual"}','2026-12-08 04:51:23.498051');
INSERT INTO "application_events" VALUES('9ae83e9d-d53b-4eb4-9f4a-8e70ba60f8da','2ab208a3-0265-4690-b5bb-4df8919d99ce','documents_prepared','system','{"version": 1, "guardrail_ok": true}','2026-12-08 04:51:23.508263');
CREATE TABLE applications (
	id VARCHAR(36) NOT NULL, 
	job_id VARCHAR(36) NOT NULL, 
	profile_id VARCHAR(36) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	mode VARCHAR(20) NOT NULL, 
	submission_method VARCHAR(100) NOT NULL, 
	applied_at DATETIME, 
	follow_up_at DATETIME, 
	notes TEXT NOT NULL, 
	approval_token_hash VARCHAR(64), 
	approved_at DATETIME, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_application_job_profile UNIQUE (job_id, profile_id), 
	FOREIGN KEY(job_id) REFERENCES job_listings (id) ON DELETE CASCADE, 
	FOREIGN KEY(profile_id) REFERENCES candidate_profiles (id) ON DELETE CASCADE
);
INSERT INTO "applications" VALUES('2ab208a3-0265-4690-b5bb-4df8919d99ce','2358e298-c042-4901-b7df-1618aa9da592','02b21722-482f-4aa0-8961-c3ed61e40d9b','ready_to_apply','manual','',NULL,NULL,'',NULL,NULL,'2026-12-08 04:51:23.495653','2026-12-08 04:51:23.506424');
CREATE TABLE audit_logs (
	id VARCHAR(36) NOT NULL, 
	actor VARCHAR(50) NOT NULL, 
	action VARCHAR(100) NOT NULL, 
	entity VARCHAR(100) NOT NULL, 
	details JSON NOT NULL, 
	occurred_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);
INSERT INTO "audit_logs" VALUES('ce7e37c3-ef6b-4c95-9b07-e462dc4b101c','user','created','application:2ab208a3-0265-4690-b5bb-4df8919d99ce','{"mode": "manual"}','2026-12-08 04:51:23.497537');
INSERT INTO "audit_logs" VALUES('5dd2a869-15ae-413e-94f0-f1eecb646aa3','system','documents_prepared','application:2ab208a3-0265-4690-b5bb-4df8919d99ce','{"version": 1, "guardrail_ok": true}','2026-12-08 04:51:23.508106');
CREATE TABLE candidate_profiles (
	id VARCHAR(36) NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	data JSON NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);
INSERT INTO "candidate_profiles" VALUES('02b21722-482f-4aa0-8961-c3ed61e40d9b','Budi Santoso','{"name": "Budi Santoso", "email": "", "headline": "", "summary": "", "skills": ["python", "sql"], "experiences": [{"company": "Acme", "title": "Intern", "start_year": 2024, "end_year": 2025, "description": "", "skills": []}], "education": [], "certifications": [], "languages": [], "desired_roles": [], "preferred_locations": [], "preferred_countries": [], "work_arrangements": [], "salary_min": null, "currency": "", "residence_country": "", "work_authorizations": ["indonesia"], "relocation_ok": false}',1,'2026-12-08 04:51:23.481625','2026-12-08 04:51:23.481630');
CREATE TABLE job_listings (
	id VARCHAR(36) NOT NULL, 
	ref VARCHAR(20) NOT NULL, 
	source VARCHAR(100) NOT NULL, 
	external_id VARCHAR(200) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	company_name VARCHAR(300) NOT NULL, 
	country VARCHAR(100) NOT NULL, 
	application_url TEXT NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	verification_status VARCHAR(30) NOT NULL, 
	dedup_group_id VARCHAR(36), 
	freshness_score FLOAT, 
	first_seen_at DATETIME NOT NULL, 
	last_checked_at DATETIME, 
	data JSON NOT NULL, 
	saved BOOLEAN NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_job_source_external UNIQUE (source, external_id), 
	UNIQUE (ref)
);
INSERT INTO "job_listings" VALUES('2358e298-c042-4901-b7df-1618aa9da592','JOB-001','greenhouse:acme','0','Python Developer','Acme','','https://x.example/0','unknown','unverified','09b1432f-8b90-4534-a764-07fb650e1d8e',NULL,'2026-12-08 04:51:23.485413',NULL,'{"source": "greenhouse:acme", "external_id": "0", "title": "Python Developer", "company_name": "Acme", "description": "", "application_url": "https://x.example/0", "canonical_url": "", "company_website": "", "required_skills": ["python"], "preferred_skills": [], "employment_type": "", "work_arrangement": "unknown", "location": "", "country": "", "salary_min": null, "salary_max": null, "currency": "", "min_experience_years": null, "education_requirement": "", "language_requirement": [], "visa_sponsorship": "unknown", "published_at": null, "expires_at": null, "fetched_at": "2026-12-08T04:51:23.482817Z", "last_checked_at": null, "status": "unknown", "verification_status": "unverified", "verification_evidence": {}, "freshness_score": null}',0,'2026-12-08 04:51:23.486012','2026-12-08 04:51:23.489857');
INSERT INTO "job_listings" VALUES('fbd43817-41c6-4e6f-a77a-cc8d8d83e2e0','JOB-002','lever:acme','1','Python Developer','Acme Inc','','https://x.example/1','unknown','unverified','09b1432f-8b90-4534-a764-07fb650e1d8e',NULL,'2026-12-08 04:51:23.488824',NULL,'{"source": "lever:acme", "external_id": "1", "title": "Python Developer", "company_name": "Acme Inc", "description": "", "application_url": "https://x.example/1", "canonical_url": "", "company_website": "", "required_skills": ["python"], "preferred_skills": [], "employment_type": "", "work_arrangement": "unknown", "location": "", "country": "", "salary_min": null, "salary_max": null, "currency": "", "min_experience_years": null, "education_requirement": "", "language_requirement": [], "visa_sponsorship": "unknown", "published_at": null, "expires_at": null, "fetched_at": "2026-12-08T04:51:23.488060Z", "last_checked_at": null, "status": "unknown", "verification_status": "unverified", "verification_evidence": {}, "freshness_score": null}',0,'2026-12-08 04:51:23.488958','2026-12-08 04:51:23.489859');
INSERT INTO "job_listings" VALUES('53fa8d5f-febd-403b-8542-61248e8c81ea','JOB-003','remotive','2','Data Analyst','Foo','','https://x.example/2','unknown','unverified',NULL,NULL,'2026-12-08 04:51:23.491358',NULL,'{"source": "remotive", "external_id": "2", "title": "Data Analyst", "company_name": "Foo", "description": "", "application_url": "https://x.example/2", "canonical_url": "", "company_website": "", "required_skills": ["python"], "preferred_skills": [], "employment_type": "", "work_arrangement": "unknown", "location": "", "country": "", "salary_min": null, "salary_max": null, "currency": "", "min_experience_years": null, "education_requirement": "", "language_requirement": [], "visa_sponsorship": "unknown", "published_at": null, "expires_at": null, "fetched_at": "2026-12-08T04:51:23.490794Z", "last_checked_at": null, "status": "unknown", "verification_status": "unverified", "verification_evidence": {}, "freshness_score": null}',0,'2026-12-08 04:51:23.491489','2026-12-08 04:51:23.491490');
CREATE TABLE job_match_results (
	id VARCHAR(36) NOT NULL, 
	job_id VARCHAR(36) NOT NULL, 
	profile_id VARCHAR(36) NOT NULL, 
	score_total FLOAT NOT NULL, 
	data JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_match_job_profile UNIQUE (job_id, profile_id), 
	FOREIGN KEY(job_id) REFERENCES job_listings (id) ON DELETE CASCADE, 
	FOREIGN KEY(profile_id) REFERENCES candidate_profiles (id) ON DELETE CASCADE
);
CREATE TABLE plugin_registry (
	id VARCHAR(36) NOT NULL, 
	plugin_id VARCHAR(100) NOT NULL, 
	version VARCHAR(50) NOT NULL, 
	kind VARCHAR(50) NOT NULL, 
	path TEXT NOT NULL, 
	checksum VARCHAR(64) NOT NULL, 
	permissions JSON NOT NULL, 
	enabled BOOLEAN NOT NULL, 
	disabled_reason TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (plugin_id)
);
CREATE INDEX ix_job_dedup_group ON job_listings (dedup_group_id);
CREATE INDEX ix_job_status ON job_listings (status);
CREATE INDEX ix_job_country ON job_listings (country);
COMMIT;
