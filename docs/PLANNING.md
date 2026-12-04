# JobHunter AI — Dokumen Perencanaan (Fase 0)

> Dokumen perencanaan awal (Fase 0). Beberapa keputusan berubah saat implementasi; untuk kondisi terkini lihat [ARCHITECTURE.md](ARCHITECTURE.md) dan [DEVELOPMENT_STATUS.md](../DEVELOPMENT_STATUS.md).

Status: DRAFT untuk persetujuan. Belum ada kode implementasi. Semua angka target adalah target desain, bukan hasil pengukuran.

Isi:
1. Product Requirements Document (PRD)
2. System Architecture
3. Architecture Diagram
4. Database Schema
5. Plugin Architecture
6. Repository Structure
7. API Design
8. CLI Command Specification
9. MCP Tool Specification
10. Milestone Development Plan
11. Risk & Compliance Assessment
12. Rekomendasi MVP

---

## 1. Product Requirements Document

### 1.1 Ringkasan
JobHunter AI adalah toolkit personal (bukan job portal) yang menjalankan alur: **Find → Verify → Understand → Match → Prepare → Approve → Apply → Track**. Satu core engine dipakai oleh CLI, MCP server, browser extension, background agent, dan REST API lokal.

### 1.2 Masalah
Lowongan tersebar, banyak duplikat dan kedaluwarsa, CV harus disesuaikan manual, formulir diisi berulang, dan riwayat lamaran sulit dilacak.

### 1.3 Pengguna & Persona
| Persona | Kebutuhan utama |
|---|---|
| Fresh graduate / mahasiswa akhir | Menemukan posisi junior/magang, tahu skill yang kurang |
| Job seeker umum | Satu tempat memantau lowongan + status lamaran |
| Remote / internasional | Filter visa sponsorship, bahasa, work authorization |
| Developer / power user | Integrasi lewat MCP, plugin sendiri |

### 1.4 Prinsip Produk (non-negotiable)
1. **Human-in-the-loop**: submit lamaran selalu melewati approval gate, kecuali Authorized Automation Mode yang diaktifkan eksplisit per-platform.
2. **Tidak mengarang data**: CV hasil tailoring hanya boleh menyusun ulang/menonjolkan fakta yang ada di master profile.
3. **Status verifikasi eksplisit**: URL ada ≠ terverifikasi.
4. **Transparan**: match score dapat dijelaskan per komponen, bukan probabilitas diterima.
5. **Patuh**: tanpa bypass CAPTCHA/auth/anti-bot; hormati ToS, robots, dan API resmi.
6. **Local-first**: data CV tersimpan di mesin pengguna secara default.

### 1.5 Functional Requirements
| ID | Kebutuhan | Prioritas |
|---|---|---|
| FR-01 | Connector per sumber lowongan via plugin, dengan rate limit, retry, timeout | P0 |
| FR-02 | Normalisasi ke skema `JobListing` standar + catat sumber & waktu ambil | P0 |
| FR-03 | Deduplikasi (exact key + fuzzy/embedding) | P0 |
| FR-04 | Deteksi expired & broken link; verification status eksplisit | P0 |
| FR-05 | Import & parsing CV (PDF/DOCX) ke master profile yang bisa diedit | P0 |
| FR-06 | Match scoring transparan & configurable (rule + semantik + LLM opsional) | P0 |
| FR-07 | Tailoring CV + cover letter dengan guardrail anti-fabrikasi + diff untuk review | P1 |
| FR-08 | Application preparation + approval workflow + tracker | P1 |
| FR-09 | Form filling assisted (Playwright) tanpa auto-submit | P1 |
| FR-10 | MCP server dengan approval gate untuk aksi submit | P1 |
| FR-11 | Browser extension (capture, match, save, status) | P2 |
| FR-12 | Background agent: jadwal, refresh, notifikasi, reminder | P2 |
| FR-13 | Authorized Automation Mode (hanya platform yang mengizinkan) | P3 |
| FR-14 | Export PDF/DOCX/Markdown, laporan statistik & conversion rate | P1 |

### 1.5 Non-Functional Requirements
- Python 3.12+, type-checked (mypy/pyright), coverage inti ≥ 80% (target).
- CI tidak boleh menyentuh internet: semua connector diuji dengan fixture rekaman.
- Data sensitif terenkripsi at-rest; secret tidak pernah di DB plaintext.
- Provider LLM/embedding dapat diganti; opsi model lokal (Ollama/sentence-transformers).
- Observabilitas: structured logging (JSON), audit log untuk aksi sensitif.

### 1.6 Di Luar Lingkup (v1)
Web portal, aplikasi mobile, scraping LinkedIn/Indeed/Glassdoor tanpa izin, pengiriman lamaran massal, bypass anti-bot, penyimpanan password portal kerja.

### 1.7 Metrik Keberhasilan (ukuran proses, bukan klaim hasil kerja)
- Persentase hasil tanpa duplikat setelah dedup (diukur di dataset uji).
- Presisi expired-detection pada sampel berlabel manual.
- Waktu dari "pilih lowongan" ke "dokumen siap review".
- Jumlah koreksi manual pengguna per CV hasil tailoring (indikator kualitas).

---

## 2. System Architecture

### 2.1 Gaya
Modular monolith dengan **ports & adapters (hexagonal)**. Core domain tidak mengenal plugin konkret; semua I/O lewat interface.

### 2.2 Lapisan
| Lapisan | Tanggung jawab |
|---|---|
| Interfaces | CLI (Typer), REST (FastAPI), MCP server, Extension bridge, Scheduler |
| Application services | `SearchService`, `MatchService`, `DocumentService`, `ApplicationService`, `TrackerService`, `ReportService` |
| Domain | Model Pydantic, aturan scoring, state machine lamaran, guardrail |
| Ports | `JobSourceConnector`, `LLMProvider`, `EmbeddingProvider`, `DocumentParser`, `FormAutomationHandler`, `NotificationProvider`, `ExportProvider` |
| Infrastructure | SQLAlchemy repos, pgvector/SQLite, Redis/queue, plugin loader + sandbox, secret store, logging |

### 2.3 Keputusan Arsitektur Utama
| Keputusan | Pilihan | Alasan |
|---|---|---|
| Database | PostgreSQL + pgvector (mode penuh); **SQLite + sqlite-vec/embedding in-process (mode lite)** | Stack rekomendasi dijaga, tetapi pengguna personal tidak wajib menjalankan Postgres |
| Queue/cache | Redis opsional; default APScheduler + in-process queue | Kurangi beban instalasi MVP |
| Core ↔ Interface | Semua interface memanggil application services (library `jobhunter.core`) atau REST lokal | Satu engine, tidak ada logika ganda |
| Plugin | Entry points + manifest + permission; proses terpisah untuk plugin pihak ketiga | Isolasi dan kontrol izin |
| Scoring | Komponen deterministik berbobot; LLM hanya memberi penjelasan/ekstraksi, bukan menentukan angka sendirian | Transparan dan dapat diaudit |
| Approval gate | State machine: `prepared → approved → submitted`, token persetujuan sekali pakai | Mencegah submit tanpa izin, termasuk dari MCP |
| Secret | OS keyring + env var; enkripsi field sensitif (AES-GCM, key dari keyring) | Tidak ada plaintext |

### 2.4 Pipeline Pencarian
1. `SearchConfig` → pilih connector aktif + cek izin/rate limit.
2. Fetch via connector (HTTPX/feeds/API; Playwright hanya bila connector mendeklarasikan dan diizinkan).
3. Normalisasi → `JobListing`.
4. Dedup: kunci eksak (sumber+ID, hash URL kanonik) → fuzzy (judul+perusahaan+lokasi) → kemiripan embedding.
5. Verifikasi: cek URL (HEAD/GET sopan), deteksi tanda expired, validasi domain perusahaan; simpan `verification_status` + bukti.
6. Simpan + hitung freshness score.
7. (Opsional) Match terhadap profil aktif.

### 2.5 Match Scoring (desain awal, configurable via YAML)
Skor = jumlah berbobot dari komponen 0–1 → 0–100:
`skills`, `semantic_similarity`, `experience`, `education`, `location/work_arrangement`, `salary`, `language`, `work_authorization`.
- Bobot default ada di `scoring.yaml`; pengguna dapat mengubah.
- **Hard filter** (mis. work authorization tidak cocok) menghasilkan flag "blocker", bukan hanya pengurangan skor.
- Output selalu menyertakan rincian per komponen + alasan + data yang hilang ("salary: tidak dicantumkan → komponen dikecualikan, bobot dinormalisasi ulang").
- Label wajib: "Skor kecocokan, bukan prediksi diterima."

### 2.6 Guardrail Dokumen
- Setiap klaim di CV/cover letter hasil generate dipetakan ke `source_fact_id` di master profile.
- Klaim tanpa sumber → ditandai `UNSUPPORTED` dan memblokir approval sampai pengguna menghapus/mengonfirmasi.
- Skill yang tidak ada di profil tidak boleh muncul; sistem hanya menyarankan "skill gap" terpisah.
- Semua versi disimpan dengan diff.

### 2.7 Mode Aplikasi
| Mode | Perilaku | Gate |
|---|---|---|
| Manual | Menyiapkan dokumen & jawaban | Pengguna submit sendiri |
| Assisted | Mengisi form di browser terlihat | Wajib konfirmasi UI sebelum submit |
| Authorized Automation | Submit otomatis | Hanya connector dengan `permissions.auto_submit=true` + izin pengguna per-platform + batas harian + cek duplikasi |

---

## 3. Architecture Diagram

```mermaid
flowchart TB
  subgraph Interfaces
    CLI[CLI Typer]
    API[REST API FastAPI localhost]
    MCP[MCP Server]
    EXT[Browser Extension]
    BG[Background Agent]
  end

  subgraph Core[Core Engine - jobhunter.core]
    SS[SearchService]
    MS[MatchService]
    DS[DocumentService]
    AS[ApplicationService + Approval Gate]
    TS[TrackerService]
    RS[ReportService]
  end

  subgraph Ports
    P1[JobSourceConnector]
    P2[LLMProvider]
    P3[EmbeddingProvider]
    P4[DocumentParser]
    P5[FormAutomationHandler]
    P6[NotificationProvider]
    P7[ExportProvider]
  end

  subgraph Infra
    PL[Plugin Loader + Permission + Sandbox]
    DB[(PostgreSQL+pgvector / SQLite)]
    Q[(Redis / in-proc queue)]
    SEC[Secret Store + Encryption]
    LOG[Structured Logs + Audit]
  end

  CLI --> Core
  API --> Core
  MCP --> Core
  EXT --> API
  BG --> Core
  Core --> Ports
  Ports --> PL
  Core --> DB
  Core --> Q
  Core --> SEC
  Core --> LOG
```

```mermaid
stateDiagram-v2
  [*] --> Saved
  Saved --> Interested
  Interested --> Preparing
  Preparing --> ReadyToApply: dokumen lolos guardrail
  ReadyToApply --> Approved: persetujuan pengguna
  Approved --> Applied: submit (manual/assisted/authorized)
  Applied --> Assessment
  Assessment --> Interview
  Interview --> Offer
  Offer --> Accepted
  Applied --> Rejected
  Assessment --> Rejected
  Interview --> Rejected
  Saved --> Withdrawn
  Applied --> Withdrawn
```

---

## 4. Database Schema

Konvensi: semua tabel punya `id UUID PK`, `created_at`, `updated_at` (timestamptz). Migrasi: Alembic. FK `ON DELETE` dijelaskan; data pribadi mendukung hard delete (hak penghapusan).

```sql
-- Identitas & profil
users(id, email UNIQUE, display_name, consent_version, consent_at)
candidate_profiles(id, user_id FK→users CASCADE, headline, summary_enc, desired_roles text[],
  preferred_locations text[], work_arrangements text[], employment_types text[],
  salary_min, salary_max, salary_currency, relocation_ok bool,
  work_authorizations jsonb, languages jsonb, is_active bool)
resumes(id, profile_id FK CASCADE, file_name, mime, storage_path_enc, sha256 UNIQUE(profile_id,sha256),
  parsed_json_enc, parser_plugin, parsed_at)
skills(id, profile_id FK, name, normalized_name, level, years numeric, source_fact_id,
  UNIQUE(profile_id, normalized_name))
experiences(id, profile_id FK, company, title, start_date, end_date, description_enc, source_resume_id)
education(id, profile_id FK, institution, degree, field, start_date, end_date, gpa_enc)
certifications(id, profile_id FK, name, issuer, issued_at, expires_at, credential_url)

-- Sumber & lowongan
job_sources(id, plugin_id FK→plugin_registry, name UNIQUE, base_url, enabled bool,
  disabled_reason, rate_limit_per_min, last_success_at, last_error_at, health_status)
job_listings(id, source_id FK, external_id, canonical_url, title, company_name, company_website,
  description, employment_type, work_arrangement, location, country,
  salary_min, salary_max, currency, experience_req, education_req, language_req jsonb,
  visa_sponsorship ENUM(yes,no,unknown), application_url,
  published_at, expires_at, first_seen_at, last_checked_at,
  status ENUM(active,expired,unknown,removed),
  verification_status ENUM(unverified,url_alive,source_confirmed,company_confirmed,broken,expired),
  verification_evidence jsonb, freshness_score numeric, dedup_group_id UUID NULL,
  content_hash, embedding vector(N),
  UNIQUE(source_id, external_id))
  -- INDEX: (country, status), (dedup_group_id), (published_at DESC), GIN(title trgm), ivfflat/hnsw(embedding)
job_skills(id, job_id FK CASCADE, skill_name, normalized_name, kind ENUM(required,preferred),
  UNIQUE(job_id, normalized_name, kind))
job_match_results(id, job_id FK, profile_id FK, score_total, components jsonb, blockers jsonb,
  reasons_apply jsonb, reasons_low jsonb, missing_skills jsonb, scoring_config_hash, llm_used bool,
  UNIQUE(job_id, profile_id, scoring_config_hash))

-- Lamaran
applications(id, job_id FK, profile_id FK, status ENUM(saved,interested,preparing,ready_to_apply,
  approved,applied,assessment,interview,rejected,offer,accepted,withdrawn),
  mode ENUM(manual,assisted,authorized), applied_at, follow_up_at, submission_method, notes,
  approval_token_hash, approved_at,
  UNIQUE(job_id, profile_id))        -- cegah lamaran ganda
application_documents(id, application_id FK, kind ENUM(cv,cover_letter,answers), version int,
  format, storage_path_enc, content_sha256, diff_from_version, guardrail_report jsonb,
  UNIQUE(application_id, kind, version))
application_events(id, application_id FK, event_type, actor ENUM(user,system,plugin,mcp_client),
  payload jsonb, occurred_at)       -- append-only

-- Sistem
plugin_registry(id, name UNIQUE, version, kind, manifest jsonb, permissions_granted jsonb,
  enabled bool, checksum, installed_at)
search_configs(id, profile_id FK, name, query jsonb, sources text[], schedule_cron, enabled, last_run_at)
notifications(id, profile_id FK, kind, payload jsonb, channel, sent_at, read_at)
audit_logs(id, actor, action, entity_type, entity_id, details jsonb, ip_or_client, occurred_at)  -- append-only
```

Catatan keamanan: kolom `*_enc` memakai enkripsi aplikasi; `audit_logs` dan `application_events` tidak punya jalur UPDATE/DELETE di kode aplikasi (kecuali proses penghapusan data pengguna yang terdokumentasi).

---

## 5. Plugin Architecture

### 5.1 Jenis & interface (ABC)
| Jenis | Interface inti |
|---|---|
| Job source | `async discover(query) -> AsyncIterator[RawJob]`, `normalize(raw) -> JobListing`, `check_status(url) -> StatusResult`, `capabilities()` |
| AI provider | `complete(messages, schema?)`, `stream(...)` |
| Embedding | `embed(texts) -> list[vector]`, `dimension` |
| Document parser | `can_parse(mime)`, `parse(file) -> ParsedResume` |
| Browser automation handler | `detect_form(page)`, `fill(page, data)`; **tidak punya method `submit` kecuali dideklarasikan izin** |
| Notification | `send(notification)` |
| Export | `export(document, format)` |

### 5.2 Manifest (`plugin.toml`)
```toml
[plugin]
id = "example-remotive"
name = "Remotive Connector"
version = "0.1.0"
kind = "job_source"
api_version = "1"
entry_point = "example_remotive.connector:RemotiveConnector"
docs = "README.md"

[compliance]
access_method = "public_api"        # public_api | rss | partner_api | authorized_browser
terms_url = "https://..."
robots_respected = true
auto_submit = false

[permissions]
network = ["remotive.com"]
filesystem = []
secrets = []
browser = false

[dependencies]
python = ">=3.12"
packages = ["httpx>=0.27"]

[config_schema]   # JSON Schema ringkas
type = "object"
properties = { api_key = { type = "string", secret = true } }
```

### 5.3 Pemuatan & isolasi
1. Discovery via entry points `jobhunter.plugins` dan folder `~/.jobhunter/plugins`.
2. Validasi manifest + `api_version` + checksum.
3. Tampilkan izin yang diminta → pengguna menyetujui → simpan di `plugin_registry`.
4. Plugin bawaan berjalan in-process; **plugin pihak ketiga berjalan di subprocess** dengan: allowlist jaringan (via proxy egress), tanpa akses filesystem di luar direktori kerja plugin, secret hanya yang diizinkan, timeout & batas memori.
5. Semua error plugin ditangkap di boundary; connector yang gagal berulang di-*circuit break* dan `enabled=false` dengan alasan.

### 5.4 Plugin referensi
`examples/plugins/remotive_connector/` — membaca API publik/feeds, fixture JSON untuk test, tanpa jaringan di CI. (Dipilih setelah ToS/API sumber diverifikasi pada Milestone 2.)

---

## 6. Repository Structure

```
jobhunter/
├── pyproject.toml
├── docker-compose.yml  Dockerfile
├── alembic.ini
├── README.md ARCHITECTURE.md ROADMAP.md CONTRIBUTING.md SECURITY.md LICENSE
├── CHANGELOG.md DEVELOPMENT_STATUS.md API_REFERENCE.md PLUGIN_DEVELOPMENT.md
├── MCP_INTEGRATION.md CLI_GUIDE.md PRIVACY.md
├── docs/ (prd.md, risk-assessment.md, diagrams/)
├── src/jobhunter/
│   ├── core/
│   │   ├── domain/        (models, enums, scoring rules, state machines, guardrails)
│   │   ├── services/      (search, match, documents, applications, tracker, reports)
│   │   ├── ports/         (abstract interfaces)
│   │   └── config/        (settings, scoring.yaml loader)
│   ├── infra/
│   │   ├── db/ (models, repos, migrations/)
│   │   ├── plugins/ (loader, manifest, sandbox, permissions)
│   │   ├── security/ (secrets, crypto, audit)
│   │   ├── queue/ logging/
│   ├── adapters/          (bawaan: llm/, embedding/, parsers/, exporters/, notifiers/)
│   ├── interfaces/
│   │   ├── cli/ (Typer)
│   │   ├── api/ (FastAPI)
│   │   ├── mcp/ (MCP server)
│   │   └── agent/ (scheduler)
│   └── __main__.py
├── extension/             (TypeScript, Manifest V3)
├── plugins_builtin/       (connector bawaan, satu paket per sumber)
├── examples/plugins/
├── tests/
│   ├── unit/ integration/ e2e/ security/
│   └── fixtures/ (rekaman respons, CV contoh sintetis)
└── .github/workflows/ (ci.yml, security.yml, release.yml)
```

---

## 7. API Design (REST lokal, bind `127.0.0.1` secara default)

Auth: token lokal (bearer) yang dibuat saat `jobhunter init`; extension memakai token terpisah dengan scope terbatas. Prefix `/api/v1`. Semua input divalidasi Pydantic; error format RFC 7807.

| Method | Path | Fungsi |
|---|---|---|
| POST | `/profile/import` | Upload CV (validasi tipe/ukuran/magic bytes) |
| GET/PUT | `/profile` | Master profile |
| POST | `/searches` | Jalankan pencarian (async, mengembalikan `search_id`) |
| GET | `/searches/{id}` | Progres + hasil |
| GET | `/jobs` | Filter: q, country, remote, min_score, status, visa |
| GET | `/jobs/{id}` | Detail + verifikasi + evidence |
| POST | `/jobs/capture` | Dari extension (hanya data yang terlihat pengguna) |
| POST | `/jobs/{id}/match` | Hitung/ambil skor + rincian |
| POST | `/applications` | Buat dari job |
| POST | `/applications/{id}/prepare` | Generate CV/cover letter/jawaban + guardrail report |
| GET | `/applications/{id}/documents` | Versi + diff |
| POST | `/applications/{id}/approve` | Persetujuan eksplisit → token sekali pakai |
| POST | `/applications/{id}/submit` | Butuh token approval + mode sesuai |
| PATCH | `/applications/{id}/status` | Update tracker |
| GET | `/reports/summary` | Statistik & conversion rate |
| GET/POST | `/plugins`, `/plugins/{id}/enable` | Kelola plugin + izin |
| DELETE | `/data` | Hapus data pengguna (konfirmasi ganda) |

---

## 8. CLI Command Specification

| Perintah | Deskripsi | Catatan |
|---|---|---|
| `jobhunter init` | Wizard: DB mode, provider AI, kunci, consent | Membuat konfigurasi & token lokal |
| `jobhunter profile import FILE` | Parse CV → tampilkan hasil untuk koreksi | `--edit` membuka review interaktif |
| `jobhunter profile show/edit` | Lihat/ubah master profile | |
| `jobhunter search --role --country --remote --visa-sponsorship --source --limit` | Cari | Progress bar per connector |
| `jobhunter sources list/enable/disable/health` | Kelola connector | |
| `jobhunter match [--job ID] [--min-score N]` | Hitung skor | `--explain` menampilkan komponen |
| `jobhunter jobs list/inspect/save` | Daftar & detail | Menampilkan status verifikasi |
| `jobhunter application prepare ID` | Siapkan dokumen | Menampilkan guardrail report |
| `jobhunter application review ID` | Diff & preview dokumen | |
| `jobhunter application approve ID` | Persetujuan interaktif | Wajib ketik konfirmasi |
| `jobhunter application submit ID [--mode]` | Eksekusi sesuai mode | Ditolak tanpa approval |
| `jobhunter application status ID [--set STATUS]` | Tracker | |
| `jobhunter agent start/stop/status` | Background agent | |
| `jobhunter plugin install/list/permissions` | Kelola plugin | |
| `jobhunter report [--period]` | Statistik | |
| `jobhunter data export/delete` | Hak data pengguna | |
| `jobhunter mcp serve` | Jalankan MCP server | stdio / HTTP lokal |

Prinsip output: ringkas, berwarna (Rich), `--json` untuk skrip, pesan error berisi langkah perbaikan, ringkasan hanya menampilkan angka yang benar-benar dihitung dari data.

---

## 9. MCP Tool Specification

Transport: stdio (default) dan HTTP lokal. Setiap tool punya JSON Schema input, validasi, error terstruktur (`code`, `message`, `hint`). Tool bertanda ⚠ mengubah state; ⛔ tidak pernah mengirim lamaran tanpa gate.

| Tool | Input utama | Output | Catatan |
|---|---|---|---|
| `search_jobs` | role, country?, remote?, visa?, sources?, limit | Daftar ringkas + `search_id` | Read-only |
| `get_job_details` | job_id | Job + verifikasi + evidence | Read-only |
| `match_candidate` | job_id, profile_id? | Skor + komponen + blocker | Read-only |
| `analyze_job_requirements` | job_id | Skill/persyaratan terstruktur | |
| `prepare_cv` ⚠ | job_id | Draft CV + guardrail report | Menyimpan draft, tidak mengirim |
| `generate_cover_letter` ⚠ | job_id, tone? | Draft + guardrail report | |
| `prepare_application` ⚠ | job_id, mode | Application `ready_to_apply` | |
| `request_submission_approval` ⚠ | application_id | Memicu prompt persetujuan ke pengguna (di luar kanal agent) | Agent tidak bisa menyetujui sendiri |
| `submit_application` ⛔ | application_id, approval_token | Hasil submit | Gagal tanpa token valid yang dikeluarkan UI/CLI pengguna |
| `get_application_status` | application_id | Status + event | |
| `list_saved_jobs` | filter? | Daftar | |
| `get_job_report` | period? | Statistik | |

Prinsip: konten pekerjaan dari web diperlakukan sebagai **data tidak tepercaya** (mitigasi prompt injection) — tidak pernah dieksekusi sebagai instruksi oleh LLM internal.

---

## 10. Milestone Development Plan

Estimasi kasar untuk 1 developer paruh waktu; ubah sesuai kapasitas.

| M | Tujuan | Deliverable | Kriteria selesai | Estimasi |
|---|---|---|---|---|
| 1 | Foundation | Repo, config, DB + Alembic, logging, CLI skeleton, interface plugin, CI | `jobhunter init` + `--help` berjalan; test + lint hijau | 1–2 minggu |
| 2 | Job Discovery | Framework connector, 3–5 sumber patuh, normalisasi, dedup, URL check, penyimpanan | Tiap connector punya test fixture offline; dedup & expired teruji | 2–3 minggu |
| 3 | AI Intelligence | Parser CV, master profile, scoring transparan, ranking | Test scoring deterministik; rincian skor tampil | 2 minggu |
| 4 | Application Assistant | Tailoring + guardrail, cover letter, approval workflow, tracker | Test: submit tanpa approval selalu ditolak | 2–3 minggu |
| 5 | MCP & Extension | MCP tools, extension MV3, background agent, notifikasi | Test kontrak MCP; extension capture berfungsi | 3 minggu |
| 6 | Production | Security review, Docker, docs lengkap, packaging, performa | Checklist keamanan lulus; instalasi bersih sesuai README | 2 minggu |

Setiap milestone diakhiri: test, update `CHANGELOG.md` dan `DEVELOPMENT_STATUS.md`, dan demo jalan nyata.

---

## 11. Risk & Compliance Assessment

### 11.1 Risiko Kepatuhan Sumber Data
| Sumber | Risiko | Kebijakan |
|---|---|---|
| LinkedIn, Indeed, Glassdoor | ToS umumnya melarang scraping/otomasi; ada anti-bot | **Tidak di-scrape di MVP.** Hanya lewat API/partner resmi bila tersedia, atau fitur *user-initiated capture* di extension atas halaman yang sedang dibuka pengguna (tanpa crawling) — perlu tinjauan ToS per sumber |
| JobStreet, Glints, Kalibrr, Karir.com, Dealls | ToS/robots berbeda-beda, belum diverifikasi | Status awal: *unverified*; cek ToS/robots/API sebelum connector dibuat; jangan diklaim terintegrasi sebelum diuji |
| Remotive, RemoteOK, We Work Remotely | Menyediakan API/RSS publik dengan syarat atribusi/penggunaan | Kandidat connector awal; baca ketentuan terbaru sebelum implementasi |
| Greenhouse/Lever career pages | Memiliki job board API publik per perusahaan | Kandidat kuat (JSON publik); tetap cek ketentuan |
| Career page perusahaan | Bervariasi; sebagian ada JSON-LD `JobPosting` | Parser JSON-LD + cek robots |

### 11.2 Risiko Teknis
| Risiko | Dampak | Mitigasi |
|---|---|---|
| Struktur situs berubah | Connector rusak | Fixture + contract test, health check, circuit breaker, pesan jelas |
| Deteksi expired keliru | Pengguna melewatkan/melamar lowongan mati | Verifikasi bertingkat, simpan evidence, label "unknown" bila ragu |
| Halusinasi LLM di CV | Informasi palsu terkirim | Pemetaan klaim→fakta, blokir klaim tanpa sumber, review wajib |
| Prompt injection dari deskripsi lowongan | Agent terpengaruh/instruksi berbahaya | Isolasi konten sebagai data, output terstruktur, aksi sensitif perlu approval di luar kanal agent |
| Form otomatis salah isi/submit | Lamaran buruk atau ganda | Preview, validasi, unique constraint, mode Assisted default |
| Plugin berbahaya | Eksfiltrasi data CV | Permission, subprocess sandbox, egress allowlist, checksum |
| Kebocoran data pribadi | Dampak privasi tinggi | Enkripsi, local-first, log tanpa PII, hak hapus |
| Biaya/kualitas LLM bervariasi | Skor tak konsisten | Skor inti deterministik; LLM opsional + cache; provider abstraction |
| Embedding multi-bahasa (ID/EN) | Kecocokan lemah | Pilih model multibahasa; evaluasi pada sampel berlabel |
| Scope terlalu besar | Tidak selesai | Milestone ketat, MVP sempit |

### 11.3 Privasi & Hukum
- Indonesia: UU PDP (UU No. 27/2022) — dasar persetujuan, hak akses/hapus, minimisasi data. Internasional: GDPR bila memproses data warga UE.
- Consent eksplisit saat `init`; `PRIVACY.md` menjelaskan data yang disimpan dan dikirim ke provider LLM (pengguna memilih provider; opsi lokal tersedia).
- Pengiriman CV ke API LLM pihak ketiga = transfer data: tampilkan peringatan dan opsi menyamarkan PII.
- Catatan: ini bukan nasihat hukum; konfirmasi dengan ahli hukum sebelum distribusi publik/komersial.

### 11.4 Etika
Tidak ada lamaran massal, tidak ada identitas palsu, tidak ada klaim palsu, batas harian pada mode otomatis, transparansi penuh atas apa yang akan dikirim.

---

## 12. Rekomendasi MVP yang Realistis

**Cakupan MVP (target ± 8–10 minggu, solo developer):**
1. **CLI + core engine** dengan **SQLite mode lite** (tanpa Docker wajib).
2. **3 connector patuh** (diverifikasi ToS saat implementasi): Greenhouse board API, Lever postings API, dan satu feed remote (mis. Remotive/WWR) — plus parser JSON-LD `JobPosting` untuk career page.
3. Normalisasi, dedup (exact + fuzzy), URL check, status verifikasi eksplisit.
4. Import CV (PDF/DOCX) → master profile yang bisa diedit.
5. **Scoring transparan** (skill, pengalaman, lokasi, bahasa, gaji, work authorization) + embedding multibahasa opsional.
6. Tailoring CV + cover letter dengan guardrail, export DOCX/PDF/MD.
7. **Manual & Assisted mode saja**, tracker lengkap, approval gate, laporan.

**Ditunda ke versi berikutnya:** extension, MCP (setelah core stabil, ±M5), background agent, Authorized Automation Mode, PostgreSQL/pgvector (tetap didukung lewat adapter), connector situs Indonesia (menunggu hasil tinjauan ToS/API).

**Catatan untuk pengguna Indonesia:** karena portal besar Indonesia berisiko ToS, strategi awal yang aman adalah (a) career page perusahaan Indonesia yang memakai Greenhouse/Lever/JSON-LD, dan (b) fitur capture manual di extension pada tahap berikutnya.

### Keputusan yang perlu Anda setujui sebelum implementasi
1. **Database default:** SQLite lite (disarankan) atau langsung PostgreSQL + pgvector?
2. **Provider AI awal:** API (Anthropic/OpenAI/dll.) atau model lokal (Ollama)?
3. **Connector awal:** setuju daftar Greenhouse + Lever + satu feed remote + JSON-LD?
4. **Target OS:** Windows/Linux/macOS (memengaruhi keyring & packaging)?
5. **Lisensi:** MIT/Apache-2.0/lainnya?
6. **Bahasa dokumentasi:** Indonesia, Inggris, atau dwibahasa?

Setelah poin di atas disetujui, langkah berikutnya adalah Milestone 1 (Foundation).
