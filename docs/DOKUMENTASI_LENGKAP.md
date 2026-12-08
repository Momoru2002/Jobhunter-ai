# JobHunter AI — Dokumentasi Lengkap (gabungan)

Satu file berisi seluruh dokumen `.md` proyek. Versi terpisah ada di repositori.

## Isi

1. `README.md`
2. `docs/PLANNING.md`
3. `docs/ARCHITECTURE.md`
4. `docs/CLI_GUIDE.md`
5. `docs/PLUGIN_DEVELOPMENT.md`
6. `docs/API_MCP_SPEC.md`
7. `ROADMAP.md`
8. `DEVELOPMENT_STATUS.md`
9. `CHANGELOG.md`
10. `SECURITY.md`
11. `PRIVACY.md`
12. `CONTRIBUTING.md`


---

<!-- ===== README.md ===== -->

# JobHunter AI

**Toolkit personal untuk mencari, memverifikasi, mencocokkan, dan melacak lamaran kerja — dari terminal, dengan kendali penuh di tangan Anda.**

[![Python](https://img.shields.io/badge/python-3.12%2B-blue)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Status](https://img.shields.io/badge/status-alpha%20v0.1.0-orange)](DEVELOPMENT_STATUS.md)

JobHunter AI **bukan** job portal dan bukan aplikasi web. Ini alat command-line yang berjalan di komputer Anda, menyimpan data secara lokal, dan mengikuti satu alur kerja:

```
Find → Verify → Understand → Match → Prepare → Approve → Apply → Track
```

> **Status: alpha (v0.1.0).** Inti alur sudah berfungsi dan teruji (lihat [apa yang sudah ada](#status-fitur)), tetapi banyak fitur dari visi produk **belum dibangun**. README ini sengaja memisahkan keduanya dengan jelas.

---

## Daftar Isi

- [Masalah yang diselesaikan](#masalah-yang-diselesaikan)
- [Prinsip desain](#prinsip-desain)
- [Status fitur](#status-fitur)
- [Instalasi](#instalasi)
- [Mulai cepat](#mulai-cepat)
- [Contoh perintah](#contoh-perintah)
- [Cara kerja skor kecocokan](#cara-kerja-skor-kecocokan)
- [Arsitektur](#arsitektur)
- [Pengembangan plugin](#pengembangan-plugin)
- [Keterbatasan](#keterbatasan)
- [Roadmap](#roadmap)
- [Dokumentasi lain](#dokumentasi-lain)
- [Kontribusi dan lisensi](#kontribusi-dan-lisensi)

---

## Masalah yang diselesaikan

Mencari kerja hari ini berarti membuka banyak situs satu per satu, menemui lowongan yang sama berulang kali, tidak tahu mana yang sudah kedaluwarsa, menyesuaikan CV secara manual untuk tiap posisi, dan kehilangan jejak lamaran yang sudah dikirim. JobHunter AI menyatukan langkah-langkah itu dalam satu alat yang transparan: Anda selalu bisa melihat **mengapa** sebuah lowongan mendapat skor tertentu, **apa** yang akan dikirim, dan **kapan** Anda menyetujuinya.

## Prinsip desain

| Prinsip | Wujud di kode |
|---|---|
| **Anda yang memutuskan** | Lamaran tidak pernah terkirim otomatis. Dokumen harus Anda setujui dengan token sekali pakai sebelum bisa dicatat sebagai terkirim. |
| **Tidak mengarang data** | CV dan cover letter hanya memuat fakta dari profil Anda. Guardrail menandai skill, perusahaan, atau sertifikasi yang tidak ada di profil dan memblokir persetujuan. |
| **Verifikasi yang jujur** | Status `url_alive` (URL merespons) dibedakan dari `source_confirmed` (sumber resmi menyatakan terbuka). Gagal jaringan tidak pernah dianggap "lowongan mati". |
| **Skor yang bisa diaudit** | Skor adalah rata-rata berbobot dari komponen yang terlihat. Data yang tidak ada **dikecualikan**, bukan diisi tebakan. Skor bukan prediksi diterima kerja. |
| **Patuh pada sumber** | Hanya memakai API publik/resmi. Tidak ada bypass CAPTCHA, login, atau anti-bot. Sumber bermasalah bisa dinonaktifkan. |
| **Local-first** | Semua data tersimpan di komputer Anda. Versi ini tidak mengirim CV ke layanan AI mana pun. |

## Status fitur

**Sudah berfungsi (diuji otomatis, 92 test):**

- CLI lengkap: `init`, `profile`, `search`, `jobs`, `match`, `application`, `plugin`, `report`, `data-delete`
- Connector **Greenhouse** (API Job Board publik) dengan rate limit, retry + backoff, timeout, dan isolasi error per board
- Normalisasi ke model lowongan standar, deteksi **duplikat** (kunci eksak, URL kanonik, kemiripan fuzzy lintas sumber)
- **Verifikasi URL** dengan bukti tersimpan, deteksi teks "lowongan ditutup", skor kesegaran
- Parser CV (PDF, DOCX, TXT, MD) → draf profil yang bisa Anda sunting
- **Skor kecocokan transparan** dan dapat dikonfigurasi, dengan *blocker* untuk izin kerja
- Pembuat CV & cover letter berbasis template + **guardrail anti-fabrikasi**, dengan riwayat versi
- **Approval gate** + state machine lamaran + tracker + statistik
- Sistem **plugin** (manifest, izin, persetujuan terikat checksum) dengan plugin contoh

**Belum dibangun** (lihat [ROADMAP](ROADMAP.md)): mode Assisted/Authorized (pengisian form otomatis), MCP server, REST API, browser extension, background agent & notifikasi, integrasi LLM/embedding, ekspor PDF/DOCX, connector Lever / feed remote / JSON-LD, connector portal Indonesia, enkripsi data at-rest, migrasi Alembic, PostgreSQL/pgvector, Docker.

## Instalasi

Butuh **Python 3.12+**.

```bash
git clone https://github.com/Momoru2002/Jobhunter-ai.git
cd Jobhunter-ai
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[docs]"           # [docs] = dukungan CV PDF & DOCX
jobhunter --help
```

Untuk pengembangan: `pip install -e ".[docs,dev]"` lalu `pytest` dan `ruff check .`.

Data disimpan di `~/.jobhunter` (ubah dengan variabel lingkungan `JOBHUNTER_HOME`).

## Mulai cepat

```bash
# 1. Inisialisasi dan setujui kebijakan privasi
jobhunter init

# 2. Impor CV, lalu lengkapi profil (pengalaman, posisi yang dicari, izin kerja, dsb.)
jobhunter profile import cv.pdf
jobhunter profile export profile.yaml      # edit file ini
jobhunter profile load profile.yaml

# 3. Pilih perusahaan yang dipantau (board token Greenhouse, mis. dari URL boards.greenhouse.io/<token>)
jobhunter plugin set-boards gitlab cloudflare

# 4. Cari, verifikasi, dan cocokkan
jobhunter search --role "python developer" --remote
jobhunter jobs verify
jobhunter match --explain

# 5. Siapkan lamaran
jobhunter application prepare JOB-001
jobhunter application review JOB-001
jobhunter application approve JOB-001      # menghasilkan token sekali pakai

# 6. Kirim lamaran SENDIRI lewat URL lowongan, lalu catat
jobhunter application mark-applied JOB-001 --token <token>
jobhunter application set-status JOB-001 interview
jobhunter report
```

## Contoh perintah

```text
$ jobhunter match --explain
JOBHUNTER AI — KECOCOKAN  (skor kecocokan, bukan prediksi diterima)
JOB-001   82.4  Junior Python Developer — Acme
      skills               1.00  (bobot 0.35)  3/3 skill wajib, 0/1 preferred
      title_relevance      1.00  (bobot 0.15)  Kesamaan kata judul vs posisi dicari: 100%
      experience           1.00  (bobot 0.15)  Pengalaman 1 th >= syarat 1 th
      salary                n/a  (bobot 0.05)  Data gaji tidak lengkap
      ...
```

> Cuplikan di atas hanya ilustrasi format keluaran, bukan hasil pencarian nyata.

Panduan lengkap setiap perintah: [docs/CLI_GUIDE.md](docs/CLI_GUIDE.md).

## Cara kerja skor kecocokan

Skor = rata-rata berbobot dari komponen bernilai 0–1 **yang datanya tersedia**, dikali 100.

| Komponen | Bobot default | Dasar penilaian |
|---|---|---|
| `skills` | 0.35 | Irisan skill profil dengan skill lowongan (wajib berbobot 2× preferred) |
| `title_relevance` | 0.15 | Tumpang tindih kata judul dengan posisi yang dicari |
| `experience` | 0.15 | Total tahun pengalaman vs syarat minimum |
| `location` | 0.10 | Remote/negara/kota vs preferensi, dan kesediaan relokasi |
| `work_authorization` | 0.10 | Izin kerja di negara lowongan; sponsor visa melunakkan |
| `education` | 0.05 | Tingkat gelar vs syarat |
| `salary` | 0.05 | Gaji atas vs harapan (tidak dikonversi antar mata uang) |
| `language` | 0.05 | Bahasa yang disyaratkan vs dikuasai |

Komponen tanpa data dikecualikan dan bobotnya dinormalisasi ulang. Ketiadaan izin kerja memunculkan **blocker** terpisah, tidak hanya mengurangi angka. Bobot dapat diubah lewat `scoring_weights` di `config.yaml`.

**Skor ini bukan probabilitas diterima kerja.** Skill lowongan diperkirakan dari teks deskripsi dengan kosakata terbatas, jadi perlakukan hasilnya sebagai bantuan memilah, bukan kebenaran.

## Arsitektur

Modular monolith bergaya *ports & adapters*. Core tidak mengenal plugin konkret.

```
interfaces/cli ─┐
(MCP, API: rencana) ─┼─▶ core/services ─▶ core/domain  (model, scoring, dedup, state machine, guardrail)
                ┘          │                  ▲
                           ▼                  │
                    core/ports  ◀── adapters/ (greenhouse, cv_parser)  ◀── plugin (infra/plugins)
                           │
                    infra/db (SQLAlchemy + SQLite)
```

Detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Rencana lengkap awal: [docs/PLANNING.md](docs/PLANNING.md).

## Pengembangan plugin

Menambah sumber lowongan tidak perlu mengubah core: buat folder berisi `plugin.toml` (manifest, izin, deklarasi kepatuhan) dan satu kelas turunan `JobSourceConnector`. Mulai dari contoh di [`examples/plugins/jsonfeed`](examples/plugins/jsonfeed).

```bash
jobhunter plugin check examples/plugins/jsonfeed    # validasi manifest
jobhunter plugin trust examples/plugins/jsonfeed    # tinjau izin lalu setujui
```

Panduan: [docs/PLUGIN_DEVELOPMENT.md](docs/PLUGIN_DEVELOPMENT.md).

> **Penting:** plugin berjalan di **subproses terpisah** (env bersih, batas sumber daya, hasil divalidasi), tetapi **bukan sandbox penuh** kecuali OS menyediakannya (`jobhunter plugin trust` menunjukkan apa yang aktif di mesin Anda). Tanpa sandbox OS, plugin tetap dapat membaca file Anda. Setujui hanya plugin yang kodenya Anda percayai. Lihat [SECURITY.md](SECURITY.md).

## Keterbatasan

Dinyatakan terbuka agar tidak ada kejutan:

- **Connector Greenhouse belum diuji ke API sungguhan**; pengujian memakai respons rekaman. API-nya bersifat per-perusahaan (butuh board token), bukan pencarian global.
- **Tidak ada integrasi** LinkedIn, Indeed, Glassdoor, JobStreet, Glints, dan portal serupa. Ketentuan layanan mereka umumnya melarang otomatisasi; integrasi hanya akan dibuat bila ada jalur resmi.
- **Pengiriman lamaran selalu manual.** `mark-applied` hanya mencatat bahwa *Anda* sudah mengirim.
- **Data tidak dienkripsi** di database lokal (hanya izin folder `0700`). Jangan pakai di komputer bersama.
- Parser CV berbasis heuristik: pengalaman kerja tidak diekstrak otomatis; PDF hasil scan (tanpa teks) tidak didukung.
- Cover letter berbasis template dengan satu bagian yang **sengaja dikosongkan** untuk Anda isi (alasan pribadi), dan wajib diisi sebelum bisa disetujui.
- Status "kedaluwarsa" hanya dari kode HTTP, pola teks halaman, dan `expires_at`; bisa meleset.
- Skema database dibuat otomatis tanpa sistem migrasi; upgrade antar versi mungkin butuh mengulang dari awal selama masa alpha.

## Roadmap

Ringkasan (rincian di [ROADMAP.md](ROADMAP.md)): connector tambahan yang patuh ketentuan → ekspor PDF/DOCX → provider LLM/embedding opsional → MCP server dengan approval gate → mode Assisted → browser extension → background agent → hardening keamanan & Docker.

## Dokumentasi lain

| Dokumen | Isi |
|---|---|
| [docs/CLI_GUIDE.md](docs/CLI_GUIDE.md) | Panduan semua perintah |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Desain dan keputusan teknis |
| [docs/PLUGIN_DEVELOPMENT.md](docs/PLUGIN_DEVELOPMENT.md) | Membuat connector/plugin |
| [docs/API_MCP_SPEC.md](docs/API_MCP_SPEC.md) | Spesifikasi REST API & MCP (**rencana**, belum diimplementasikan) |
| [docs/PLANNING.md](docs/PLANNING.md) | Dokumen perencanaan awal (PRD, skema, risiko) |
| [PRIVACY.md](PRIVACY.md) | Data apa yang disimpan dan dikirim |
| [SECURITY.md](SECURITY.md) | Model ancaman dan pelaporan kerentanan |
| [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md) | Status tiap milestone |
| [CHANGELOG.md](CHANGELOG.md) | Riwayat perubahan |

## Kontribusi dan lisensi

Kontribusi disambut; baca [CONTRIBUTING.md](CONTRIBUTING.md). Dirilis di bawah [lisensi MIT](LICENSE).


---

<!-- ===== docs/PLANNING.md ===== -->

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


---

<!-- ===== docs/ARCHITECTURE.md ===== -->

# Arsitektur

Dokumen ini menjelaskan apa yang **sudah ada di kode (v0.1.0)**. Desain target yang lebih luas ada di [PLANNING.md](PLANNING.md).

## Gaya

Modular monolith dengan pola *ports & adapters*. Logika bisnis (`core`) tidak mengimpor adapter atau plugin konkret; semua I/O melewati interface.

```
src/jobhunter/
├── config.py                  Settings (YAML di $JOBHUNTER_HOME)
├── logging_setup.py           Log JSON terstruktur ke stderr
├── core/
│   ├── domain/                Murni logika, tanpa I/O
│   │   ├── models.py          JobListing, CandidateProfile, MatchResult, enum status
│   │   ├── normalize.py       HTML→teks, alias skill, URL kanonik
│   │   ├── dedup.py           Kunci eksak, URL, kemiripan fuzzy
│   │   ├── scoring.py         Skor transparan berbobot
│   │   ├── verification.py    Hasil cek URL, deteksi expired, freshness
│   │   ├── guardrails.py      Pemeriksaan klaim tak didukung
│   │   ├── states.py          State machine lamaran + token persetujuan
│   │   └── skills_vocab.py    Kosakata skill & heuristik wajib/preferred
│   ├── ports/connector.py     JobSourceConnector (ABC), SearchQuery, Capabilities
│   └── services/              Orkestrasi: store, search, applications, documents
├── adapters/
│   ├── connectors/greenhouse.py
│   └── parsers/cv_parser.py
├── infra/
│   ├── db/                    SQLAlchemy models + session (SQLite)
│   └── plugins/               manifest + loader (+ checksum/trust)
└── interfaces/cli/            Typer: app, context, *_cmd
```

Aturan ketergantungan: `interfaces → core.services → core.domain`; `adapters`/`infra` mengimplementasikan `core.ports`. `core.domain` tidak mengimpor apa pun dari lapisan lain.

## Alur data pencarian

1. `search` membangun connector aktif (bawaan + plugin tepercaya yang tidak dinonaktifkan).
2. Tiap connector dijalankan paralel (`asyncio.gather`); `discover()` menghasilkan data mentah, kegagalan per board dilaporkan sebagai item `_error`, bukan exception.
3. `normalize()` → `JobListing`. Data yang gagal dinormalisasi dicatat sebagai galat; sisanya lanjut.
4. `Store.upsert_job` menyimpan (kunci unik `source + external_id`), memberi ref `JOB-001`, dan mengelompokkan duplikat lintas sumber (`dedup_group_id`).
5. `verify` terpisah dari `search`: cek URL, simpan bukti dan `last_checked_at`.

## Keputusan penting

| Keputusan | Alasan |
|---|---|
| Skor deterministik, tanpa LLM | Dapat diaudit dan diuji; komponen tanpa data dikecualikan, bukan ditebak. |
| Komponen "semantik" diganti `title_relevance` (tumpang tindih kata) | Embedding belum diimplementasikan; tidak ingin menamai heuristik sederhana sebagai "semantik". |
| Dokumen berbasis template | Tidak ada teks karangan sehingga tidak ada risiko fabrikasi; guardrail tetap dijalankan sebagai pagar bagi LLM di masa depan. |
| Persetujuan = token acak sekali pakai, hanya hash yang disimpan | Memisahkan tindakan pengguna dari kanal agen; `approve(actor="agent")` selalu ditolak. |
| Mengubah dokumen membatalkan persetujuan | Yang disetujui harus persis yang akan dikirim. |
| `UNIQUE(job_id, profile_id)` pada lamaran | Mencegah lamaran ganda untuk lowongan yang sama. |
| SQLite + `create_all` | Pemasangan tanpa dependensi server; **belum ada migrasi** (Alembic masuk roadmap). |
| Kolom `data` JSON berisi model Pydantic | Fleksibel selama alpha; kolom yang sering difilter dipisah (status, negara, ref). |

## State machine lamaran

```
saved → interested → preparing → ready_to_apply → approved → applied → assessment → interview → offer → accepted
                                                                  └──────────────→ rejected / withdrawn (dari status aktif)
```

`applied` hanya dapat dicapai dari `approved`, dan `approved` hanya lewat `ApplicationService.approve` (dokumen lolos guardrail, tanpa placeholder). `set_status` menolak kedua status itu.

## Batasan yang diketahui

- Tabel `audit_logs` didefinisikan tetapi **belum ditulis** oleh kode; yang aktif adalah `application_events` (tidak ada jalur UPDATE/DELETE di kode aplikasi).
- Tidak ada enkripsi kolom; lihat [SECURITY.md](../SECURITY.md).
- `list_jobs`/dedup memuat semua baris ke memori; cukup untuk ratusan–ribuan lowongan, bukan jutaan.


---

<!-- ===== docs/CLI_GUIDE.md ===== -->

# Panduan CLI

Semua perintah mendukung `--help`. Opsi global: `--verbose/-v` menampilkan log JSON terstruktur ke stderr.

Data disimpan di `~/.jobhunter` atau folder dari variabel lingkungan `JOBHUNTER_HOME`.

## Alur umum

```
init → profile import → profile export/load → plugin set-boards → search → jobs verify → match
     → application prepare → review → (edit) → approve → [kirim sendiri] → mark-applied → set-status
```

## Perintah

### `jobhunter init [--yes]`
Menampilkan ringkasan privasi, meminta persetujuan, membuat folder data (izin `0700`) dan database. `--yes` melewati prompt (untuk skrip).

### `jobhunter profile …`
| Perintah | Fungsi |
|---|---|
| `import FILE` | Baca CV (`.pdf`, `.docx`, `.txt`, `.md`; maks 10 MB) menjadi **draf** profil. Mengambil nama, email, skill (dari kosakata bawaan), gelar sederhana, dan bahasa. Tidak menebak pengalaman kerja. |
| `show` | Ringkasan profil aktif. |
| `export [PATH]` | Tulis profil ke YAML (default `profile.yaml`) untuk disunting. |
| `load PATH` | Muat YAML hasil suntingan; divalidasi, galat ditampilkan ramah. |

Field penting untuk skor: `desired_roles`, `preferred_countries`, `work_arrangements` (`remote`/`hybrid`/`onsite`), `salary_min` + `currency`, `work_authorizations` (nama negara huruf kecil, mis. `indonesia`), `experiences`, `languages`.

### `jobhunter search [opsi]`
Mencari ke semua sumber aktif lalu menyimpan hasil.

| Opsi | Arti |
|---|---|
| `--role TEXT` | Kata kunci judul (semua kata harus ada) |
| `--country TEXT` | Filter tampilan berdasarkan teks lokasi/negara |
| `--remote` | Hanya lowongan remote |
| `--visa-sponsorship` | Hanya yang menyatakan sponsor visa (kebanyakan sumber tidak menyediakan datanya) |
| `--source NAME` | Batasi ke satu sumber |
| `--limit N` | Maksimum hasil (1–500, default 50) |

Ringkasan menampilkan: ditemukan, baru, diperbarui, ditampilkan, dan jumlah yang dikonfirmasi sumber. Kegagalan satu sumber/board tampil sebagai peringatan tanpa menghentikan yang lain.

### `jobhunter jobs …`
| Perintah | Fungsi |
|---|---|
| `list [--saved] [--show-duplicates]` | Daftar lowongan; duplikat lintas sumber disembunyikan secara default. |
| `inspect JOB-001` | Detail, status verifikasi, bukti, perkiraan skill, URL lamaran, skor. |
| `save JOB-001` | Tandai tersimpan. |
| `verify [JOB-001 …]` | Cek URL lamaran (HTTP + teks "lowongan ditutup"), simpan bukti. Tanpa argumen = semua. |

Arti status verifikasi: `unverified` (belum dicek) · `url_alive` (URL merespons; **belum** jaminan masih dibuka) · `source_confirmed` (sumber resmi menyatakan terbuka saat diambil) · `broken` (URL gagal/404) · `expired` (teks/tanggal menunjukkan ditutup).

### `jobhunter match [--job REF] [--min-score N] [--explain]`
Hitung dan urutkan skor kecocokan. `--explain` menampilkan setiap komponen, skill yang belum dimiliki, dan *blocker*.

### `jobhunter application …`
| Perintah | Fungsi |
|---|---|
| `prepare REF` | Buat CV + cover letter (Markdown) dari profil, jalankan guardrail, simpan sebagai versi baru. |
| `review REF` | Tampilkan dokumen versi terbaru. |
| `export REF [DIR]` | Tulis dokumen ke file `.md` untuk disunting. |
| `update-doc REF cv\|cover_letter FILE` | Simpan suntingan Anda sebagai versi baru; guardrail diulang; persetujuan lama **dibatalkan**. |
| `approve REF [--yes]` | Setujui dokumen terbaru (ketik `SETUJU`). Menghasilkan token sekali pakai. |
| `mark-applied REF --token T [--method M]` | Catat bahwa **Anda** sudah mengirim lamaran. JobHunter tidak mengirim apa pun. |
| `set-status REF STATUS [--note T]` | Ubah status tracker (`interview`, `offer`, `rejected`, …). `approved`/`applied` tidak bisa diatur di sini. |
| `status REF` | Status, versi dokumen, dan riwayat kejadian. |

`approve` ditolak bila: status bukan `ready_to_apply`, guardrail menemukan klaim tidak didukung, atau cover letter masih berisi placeholder `[Tambahkan …]`.

Mode `--mode assisted|authorized` pada `prepare` saat ini ditolak dengan pesan "belum diimplementasikan".

### `jobhunter plugin …`
| Perintah | Fungsi |
|---|---|
| `sources` | Daftar sumber aktif dan nonaktif. |
| `disable NAME` / `enable NAME` | Nonaktifkan/aktifkan sumber bermasalah. |
| `set-boards TOKEN …` | Atur board token Greenhouse yang dipantau. |
| `check DIR` | Validasi manifest plugin tanpa menjalankannya. |
| `trust DIR` | Tampilkan izin plugin, minta persetujuan, simpan checksum. |

### `jobhunter report`
Jumlah lamaran per status dan *response rate* (lamaran yang maju ke assessment/interview/offer dibagi semua yang terkirim). Menampilkan "belum ada lamaran terkirim" bila data kosong, bukan angka karangan.

### `jobhunter data-delete [--yes]`
Menghapus **seluruh** folder data (profil, lowongan, lamaran, konfigurasi). Perlu mengetik `HAPUS`.

## Kode keluar
`0` sukses · `1` galat yang dapat ditangani (pesan ramah ditampilkan, tanpa traceback).


---

<!-- ===== docs/PLUGIN_DEVELOPMENT.md ===== -->

# Pengembangan Plugin

Plugin menambah sumber lowongan tanpa mengubah core. Saat ini yang didukung dimuat oleh loader hanyalah jenis **`job_source`**; jenis lain (`ai_provider`, `embedding`, `document_parser`, `browser_handler`, `notification`, `export`) sudah dikenali manifest tetapi belum punya port di core (lihat [ROADMAP](../ROADMAP.md)).

## Struktur

```
plugin-saya/
├── plugin.toml
└── plugin_saya.py        # modul yang ditunjuk entry_point
```

Contoh lengkap: [`examples/plugins/jsonfeed`](../examples/plugins/jsonfeed).

## Manifest (`plugin.toml`)

```toml
[plugin]
id = "plugin-saya"                 # unik
name = "Plugin Saya"
version = "0.1.0"
kind = "job_source"
api_version = "1"                  # harus "1"
entry_point = "plugin_saya:KelasConnector"
docs = "README.md"

[compliance]                       # WAJIB untuk job_source
access_method = "public_api"       # public_api | rss | partner_api | authorized_browser
terms_url = "https://..."          # tautan ketentuan layanan sumber
robots_respected = true
auto_submit = false

[permissions]                      # jujur; ditampilkan saat pengguna menyetujui
network = ["api.contoh.com"]
filesystem = []
secrets = []
browser = false

[dependencies]
python = ">=3.12"
packages = ["httpx>=0.27"]

[config_schema]
type = "object"
```

## Kelas connector

```python
from jobhunter.core.ports.connector import (
    Capabilities, ConnectorError, JobSourceConnector, SearchQuery)
from jobhunter.core.domain.models import JobListing

class KelasConnector(JobSourceConnector):
    name = "plugin-saya"

    def __init__(self, **config): ...          # config dari plugin_config.<id> di config.yaml

    def capabilities(self) -> Capabilities:
        return Capabilities(access_method="public_api")

    async def discover(self, query: SearchQuery):   # async generator
        ...                                          # yield dict mentah; raise ConnectorError bila gagal

    def normalize(self, raw: dict) -> JobListing:
        ...
```

## Aturan yang ditegakkan loader

1. Manifest valid, `api_version` didukung, `job_source` punya `[compliance]`.
2. Plugin **harus disetujui** pengguna (`jobhunter plugin trust`); persetujuan terikat pada **checksum seluruh isi folder**. Mengubah satu byte membuat plugin ditolak sampai disetujui ulang.
3. Kelas harus turunan `JobSourceConnector`.
4. `capabilities().auto_submit=True` ditolak kecuali manifest juga mendeklarasikannya.
5. Error saat memuat/menjalankan plugin ditangkap di batas core; satu plugin rusak tidak menjatuhkan pencarian lain.

## Kewajiban Anda sebagai pembuat connector

- **Patuhi ketentuan layanan dan robots sumber.** Utamakan API resmi/feeds publik. Jangan menembus CAPTCHA, login, atau anti-bot.
- Terapkan rate limit, timeout, dan retry dengan backoff (lihat `GreenhouseConnector` sebagai acuan).
- Jangan mengklaim `verification_status=source_confirmed` kecuali sumber benar-benar menyatakan lowongan terbuka.
- **Tulis test tanpa jaringan**: gunakan `httpx.MockTransport` dan fixture JSON (lihat `tests/test_connectors.py`, `tests/test_plugins.py`).

## Keterbatasan keamanan

Plugin dijalankan **di proses yang sama**. Izin di manifest adalah pernyataan yang ditinjau pengguna, bukan batasan yang dipaksakan sistem operasi. Pengguna sebaiknya hanya menyetujui plugin yang kodenya sudah dibaca. Isolasi subprocess + allowlist jaringan ada di [ROADMAP](../ROADMAP.md).


---

<!-- ===== docs/API_MCP_SPEC.md ===== -->

# Spesifikasi REST API & MCP

> **STATUS: RENCANA — BELUM DIIMPLEMENTASIKAN.** Dokumen ini adalah spesifikasi desain dari tahap perencanaan. Versi 0.1.0 tidak memiliki REST API maupun MCP server. Lihat [ROADMAP](../ROADMAP.md) (v0.4).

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

<!-- ===== ROADMAP.md ===== -->

# Roadmap

Urutan di bawah adalah rencana, bukan janji tanggal. Setiap butir dianggap selesai hanya bila berfungsi **dan** teruji.

## Sudah dikerjakan (v0.1.0)
Fondasi, CLI, connector Greenhouse, normalisasi, dedup, verifikasi URL, parser CV, skor transparan, dokumen + guardrail, approval gate, tracker, sistem plugin. Lihat [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md).

## Berikutnya — v0.2: Discovery lebih luas (patuh ketentuan)
- [ ] Verifikasi uji nyata connector Greenhouse terhadap API sungguhan dan perbaikan bila perlu
- [ ] Connector Lever (Postings API publik)
- [ ] Connector satu feed remote (Remotive / We Work Remotely) setelah ketentuannya ditinjau
- [ ] Parser JSON-LD `JobPosting` untuk halaman karier perusahaan (dengan pengecekan robots)
- [ ] Tinjauan ToS/API portal Indonesia (JobStreet, Glints, Kalibrr, Karir.com, Dealls); connector hanya jika ada jalur resmi
- [ ] Alembic untuk migrasi skema

## v0.3: Dokumen & kecerdasan opsional
- [ ] Ekspor CV/cover letter ke DOCX dan PDF
- [ ] Port `LLMProvider` + `EmbeddingProvider` (opt-in; dukungan model lokal)
- [ ] Skor semantik berbasis embedding multibahasa (ID/EN), dievaluasi pada sampel berlabel
- [ ] Pemeriksaan kesesuaian ATS
- [ ] Parser pengalaman kerja dari CV (dengan review pengguna)

## v0.4: Agen & integrasi
- [ ] MCP server (`search_jobs`, `get_job_details`, `match_candidate`, `prepare_*`, …) dengan approval gate di luar kanal agen
- [ ] REST API lokal (127.0.0.1, token) — spesifikasi di [docs/API_MCP_SPEC.md](docs/API_MCP_SPEC.md)
- [ ] Background agent: pencarian terjadwal, refresh, pengingat tindak lanjut, notifikasi
- [ ] Mode **Assisted**: pengisian formulir via Playwright di browser terlihat, tanpa submit otomatis

## v0.5: Browser extension
- [ ] Extension Manifest V3 untuk *user-initiated capture* halaman yang sedang dibuka pengguna

## v1.0: Produksi
- [ ] Enkripsi data at-rest + keyring OS
- [ ] Plugin di subprocess dengan allowlist jaringan
- [ ] Audit log aktif, tinjauan keamanan, PostgreSQL/pgvector (opsional), Docker, rilis paket
- [ ] **Authorized Automation Mode** hanya untuk platform yang secara eksplisit mengizinkan, dengan batas harian dan pengecekan duplikasi

## Tidak akan dikerjakan
Pengiriman lamaran massal, identitas palsu, bypass anti-bot/CAPTCHA, dan menyimpan kata sandi portal kerja.


---

<!-- ===== DEVELOPMENT_STATUS.md ===== -->

# Status Pengembangan

Terakhir diperbarui: 2026-12-04 · Versi: 0.1.0 (alpha)

Legenda: ✅ berfungsi dan teruji · 🟡 sebagian · ❌ belum dibangun

## Milestone

| Milestone | Status | Catatan |
|---|---|---|
| M1 Foundation | ✅ | Struktur repo, config, DB SQLite, logging, CLI, interface plugin, CI. **Belum:** Alembic. |
| M2 Job Discovery | 🟡 | 1 connector (Greenhouse, teruji dengan fixture saja). Normalisasi, dedup, verifikasi URL ✅. **Belum:** connector ke-2–5. |
| M3 AI Intelligence | 🟡 | Parser CV heuristik dan skor transparan ✅. **Belum:** embedding/LLM, parser pengalaman kerja. |
| M4 Application Assistant | 🟡 | Dokumen template, guardrail, approval, tracker ✅ (mode manual). **Belum:** ekspor PDF/DOCX, ATS check, mode Assisted/Authorized. |
| M5 MCP & Extension | ❌ | Belum dimulai. |
| M6 Production | ❌ | Belum: enkripsi, sandbox plugin, Docker, tinjauan keamanan, packaging rilis. |

## Cakupan test (92 test, semua offline)

| Area | File | Yang diuji |
|---|---|---|
| Domain | `tests/test_domain.py` | Normalisasi, dedup, skor, verifikasi, state machine, token, guardrail |
| Connector | `tests/test_connectors.py` | Normalisasi, filter, limit, retry 429/5xx, 404, JSON rusak, isolasi board, penyimpanan, dedup lintas sumber, verifikasi URL |
| Plugin | `tests/test_plugins.py` | Manifest, persetujuan, checksum berubah, kode rusak, subclass wajib |
| Parser CV | `tests/test_cv_parser.py` | Ekstraksi, tanpa mengarang, ekstensi/magic bytes/ukuran, DOCX |
| Lamaran | `tests/test_applications.py` | Seluruh approval gate, versi, pembatalan persetujuan, statistik |
| CLI | `tests/test_cli.py` | Alur end-to-end init → … → report, penghapusan data, trust plugin |

## Belum terverifikasi

- Connector Greenhouse terhadap **API produksi sungguhan** (jaringan lingkungan pengembangan memblokir; hanya respons rekaman yang diuji).
- Alur CI GitHub Actions (`ci.yml` ditulis tetapi belum dijalankan di GitHub).
- Perilaku pada Windows/macOS (dikembangkan dan diuji di Linux).
- Parser PDF terhadap CV nyata beragam; yang diuji adalah TXT dan DOCX buatan.

## Utang teknis

- Skema tanpa migrasi; `audit_logs` belum ditulis; `list_jobs`/dedup memuat semua baris ke memori.
- Kosakata skill terbatas (±100 istilah) dan hanya bahasa Inggris/teknis.


---

<!-- ===== CHANGELOG.md ===== -->

# Changelog

Format mengikuti [Keep a Changelog](https://keepachangelog.com/id/1.1.0/) dan [SemVer](https://semver.org/lang/id/).

## [0.1.0] — 2026-12-04 (alpha)

### Ditambahkan
- CLI (`jobhunter`): `init`, `profile`, `search`, `jobs`, `match`, `application`, `plugin`, `report`, `data-delete`, `version`.
- Connector Greenhouse (API Job Board publik): rate limit, retry + backoff, timeout, isolasi galat per board.
- Model lowongan standar, normalisasi HTML/URL/skill, deteksi duplikat (kunci eksak, URL kanonik, fuzzy lintas sumber).
- Verifikasi lowongan dengan status eksplisit (`unverified`, `url_alive`, `source_confirmed`, `broken`, `expired`), bukti tersimpan, skor kesegaran.
- Parser CV (PDF, DOCX, TXT, MD) menjadi draf profil, dengan validasi tipe/ukuran/magic bytes.
- Skor kecocokan transparan dan dapat dikonfigurasi, komponen tanpa data dikecualikan, *blocker* izin kerja.
- Pembuat CV & cover letter berbasis template, guardrail anti-fabrikasi, riwayat versi.
- State machine lamaran, approval gate dengan token sekali pakai, tracker, laporan statistik.
- Sistem plugin: manifest `plugin.toml`, persetujuan terikat checksum, plugin contoh `jsonfeed`.
- Database SQLite (SQLAlchemy 2), log JSON terstruktur, CI GitHub Actions.
- 92 test otomatis (offline).

### Keterbatasan diketahui
Lihat bagian *Keterbatasan* di [README](README.md) dan [SECURITY.md](SECURITY.md). Highlight: connector belum diuji ke API sungguhan, data tidak dienkripsi, plugin hanya terisolasi sebatas proses kecuali OS menyediakan sandbox, belum ada MCP/API/extension/mode otomatis.


---

<!-- ===== SECURITY.md ===== -->

# Keamanan

JobHunter AI menangani data pribadi (CV, kontak, riwayat lamaran). Dokumen ini menjelaskan apa yang **sudah** dilindungi, apa yang **belum**, dan cara melapor.

## Yang sudah ada (v0.1.0)

| Kontrol | Detail |
|---|---|
| Approval gate | `applied` hanya dari `approved`; persetujuan = token acak 192-bit, hanya hash SHA-256 yang disimpan, dibandingkan `hmac.compare_digest`, sekali pakai. Agen tidak dapat menyetujui (`actor != "user"` ditolak). |
| Anti-fabrikasi | Guardrail memeriksa skill, perusahaan, sertifikasi terhadap profil; klaim tak didukung memblokir persetujuan. |
| Validasi file CV | Whitelist ekstensi, batas 10 MB, pengecekan *magic bytes* PDF/DOCX. Teks diproses lokal. |
| Validasi input | Model Pydantic untuk profil/lowongan/manifest; YAML dimuat dengan `safe_load`. |
| Plugin | Manifest tervalidasi; wajib disetujui pengguna; persetujuan terikat checksum isi; error plugin dibatasi di batas core. |
| Jaringan | Hanya ke sumber yang diaktifkan; timeout, retry terbatas, rate limit antar board, `User-Agent` jujur. Tidak ada bypass CAPTCHA/login/anti-bot. |
| Rahasia | Tidak ada kredensial portal kerja yang disimpan. Token persetujuan hanya disimpan sebagai hash. |
| Folder data | Dibuat dengan izin `0700` (di sistem yang mendukung). |
| Penghapusan | `jobhunter data-delete` menghapus seluruh data dengan konfirmasi eksplisit. |
| Test keamanan | Test memastikan lamaran tak bisa dicatat tanpa persetujuan, token salah/ulang ditolak, dan plugin termodifikasi ditolak. |

## Yang belum ada — baca sebelum memakai

- **Tidak ada enkripsi at-rest.** Profil, dokumen, dan lowongan tersimpan sebagai teks biasa di SQLite (`~/.jobhunter/jobhunter.db`). Lindungi dengan enkripsi disk sistem operasi; jangan pakai di komputer bersama.
- **Plugin berjalan di subproses terisolasi, tetapi BUKAN sandbox penuh kecuali OS menyediakannya.** Selalu dipaksakan: `python -I`, env bersih (tanpa secret kecuali yang dideklarasikan di manifest dan Anda setujui), folder kerja sementara, batas memori/CPU/berkas/waktu, batas baris/total/jumlah item, hasil divalidasi sebagai data tidak tepercaya. Dipaksakan HANYA bila terdeteksi dan lulus uji saat runtime (lihat `jobhunter plugin trust`): pemutusan jaringan (`unshare`/`bwrap`, untuk plugin yang tidak mendeklarasikan jaringan) dan filesystem minimal (`bwrap`). Tanpa itu, plugin tetap berjalan sebagai Anda dan dapat membaca file Anda: itu batas kepercayaan, bukan kontrol keamanan. Daftar host jaringan di manifest TIDAK dipaksakan per host. Setujui hanya plugin yang kodenya Anda baca.
- **Audit log belum aktif.** Tabel ada, tetapi belum ditulis; riwayat lamaran tersimpan di `application_events`.
- **Belum ada keyring OS** untuk rahasia (belum ada fitur yang memerlukannya).
- **Belum ada REST API/MCP**, sehingga belum ada autentikasi API. Saat dibangun, API harus terikat ke `127.0.0.1` dan memakai token lokal (lihat [docs/API_MCP_SPEC.md](docs/API_MCP_SPEC.md)).
- Konten lowongan dari web diperlakukan sebagai data, tetapi **mitigasi prompt-injection** baru relevan setelah LLM diintegrasikan.

## Model ancaman singkat

| Ancaman | Mitigasi saat ini | Sisa risiko |
|---|---|---|
| Lamaran terkirim tanpa niat pengguna | Tidak ada pengiriman otomatis sama sekali; gate persetujuan untuk pencatatan | Rendah |
| CV berisi klaim palsu | Template hanya fakta profil + guardrail | Pengguna bisa mengetik klaim sendiri di profil/dokumen; itu tanggung jawab pengguna |
| Plugin berbahaya | Persetujuan + checksum + peringatan jelas | **Tinggi** bila pengguna menyetujui plugin tak tepercaya |
| Kebocoran data lokal | Izin folder | **Sedang**: data tidak terenkripsi |
| Sumber mengubah format / menyajikan data buruk | Validasi model, galat per item, circuit via `plugin disable` | Rendah |

## Melaporkan kerentanan

Jangan membuka issue publik untuk kerentanan. Laporkan secara privat lewat fitur **Security Advisories** di repositori GitHub proyek (tab *Security → Report a vulnerability*). Sertakan langkah reproduksi, versi, dan dampak. Mohon beri waktu wajar untuk perbaikan sebelum pengungkapan publik.


---

<!-- ===== PRIVACY.md ===== -->

# Privasi

Ringkas: **data Anda tetap di komputer Anda.** Versi 0.1.0 tidak memiliki server, akun, telemetri, atau integrasi layanan AI.

## Data apa yang disimpan

| Data | Di mana | Isi |
|---|---|---|
| Profil kandidat | SQLite lokal | Nama, email, skill, pendidikan, pengalaman, bahasa, preferensi, harapan gaji, izin kerja |
| Lowongan | SQLite lokal | Data publik dari sumber, status verifikasi, bukti cek URL |
| Lamaran & dokumen | SQLite lokal | Status, catatan, versi CV/cover letter, riwayat kejadian |
| Konfigurasi | `config.yaml` | Waktu persetujuan, sumber dinonaktifkan, board yang dipantau, plugin yang disetujui |
| File CV asli | **Tidak disalin** | Hanya teks yang diekstrak yang diproses; berkas Anda tidak dipindahkan |

Lokasi default: `~/.jobhunter` (atau `$JOBHUNTER_HOME`).

## Data apa yang dikirim keluar

- **CV dan profil Anda tidak dikirim ke mana pun.** Tidak ada penyedia LLM/embedding di versi ini.
- Permintaan jaringan hanya: (a) ke API sumber lowongan yang Anda aktifkan (mis. `boards-api.greenhouse.io`), berisi nama board dan parameter standar — **bukan** data pribadi; (b) ke URL lamaran lowongan saat Anda menjalankan `jobs verify`.
- Server sumber tentu dapat melihat alamat IP Anda dan `User-Agent: jobhunter-ai/0.1`.
- Plugin pihak ketiga yang Anda setujui dapat melakukan permintaan jaringan lain. Baca izinnya sebelum menyetujui.

## Hak Anda atas data

- **Lihat/ekspor:** `jobhunter profile export`, `jobhunter application export`.
- **Koreksi:** edit YAML lalu `profile load`; dokumen lewat `application update-doc`.
- **Hapus:** `jobhunter data-delete` menghapus seluruh folder data secara permanen.

## Catatan penting

- Data **tidak dienkripsi** di disk; gunakan enkripsi disk sistem operasi (lihat [SECURITY.md](SECURITY.md)).
- Saat integrasi LLM ditambahkan nanti, mengirim CV ke penyedia pihak ketiga akan menjadi **opt-in** dengan peringatan eksplisit, dan opsi model lokal akan didukung.
- Bila Anda menggunakan alat ini untuk data pribadi pihak lain atau memproses data warga negara dengan hukum pelindungan data tertentu (mis. UU PDP Indonesia, GDPR), Anda bertanggung jawab atas kepatuhannya. Dokumen ini bukan nasihat hukum.


---

<!-- ===== CONTRIBUTING.md ===== -->

# Berkontribusi

Terima kasih sudah tertarik! Proyek ini memprioritaskan **kejujuran fitur**, **kepatuhan terhadap sumber data**, dan **kontrol pengguna**.

## Menyiapkan lingkungan

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[docs,dev]"
pytest          # semua test berjalan offline
ruff check .
```

## Aturan yang tidak bisa ditawar

1. **Test tidak boleh memakai jaringan eksternal.** Gunakan `httpx.MockTransport` dan fixture di `tests/fixtures/`.
2. **Test tidak boleh mengirim lamaran sungguhan.**
3. **Jangan menambah scraper untuk situs yang ketentuannya melarang otomatisasi**, dan jangan menambah bypass CAPTCHA/login/anti-bot. Connector baru wajib mencantumkan `terms_url` dan `access_method` yang jujur.
4. **Jangan melemahkan approval gate** atau guardrail. Perubahan di `core/domain/states.py` dan `guardrails.py` wajib disertai test yang membuktikan lamaran tidak bisa lolos tanpa persetujuan.
5. **Jangan mengklaim fitur selesai** di README/docs jika belum berfungsi dan teruji. Perbarui `DEVELOPMENT_STATUS.md` dan `CHANGELOG.md` dalam PR yang sama.
6. Jangan menambahkan data lowongan fiktif sebagai hasil pencarian. Fixture uji harus jelas bertanda fixture.
7. Skor harus tetap dapat dijelaskan per komponen; komponen tanpa data dikecualikan, bukan ditebak.

## Alur PR

- Cabang dari `main`, perubahan kecil dan terfokus.
- Tambahkan/ubah test untuk setiap perilaku baru; `pytest` dan `ruff check .` harus hijau.
- Jelaskan *mengapa*, bukan hanya *apa*, di deskripsi PR.

## Menulis connector

Ikuti [docs/PLUGIN_DEVELOPMENT.md](docs/PLUGIN_DEVELOPMENT.md) dan contoh di `examples/plugins/jsonfeed`. Sertakan test offline dengan respons rekaman.

## Gaya kode

Python 3.12+, type hints, `ruff` (lihat `pyproject.toml`). Pesan untuk pengguna ditulis dalam Bahasa Indonesia, jelas, dan menyarankan langkah perbaikan.
