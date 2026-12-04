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
