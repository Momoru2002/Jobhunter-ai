# Status Pengembangan

Terakhir diperbarui: 2026-12-04 · Versi: 0.4.0 (alpha)

Legenda: ✅ berfungsi dan teruji · 🟡 sebagian · ❌ belum dibangun

## Milestone

| Milestone | Status | Catatan |
|---|---|---|
| M1 Foundation | ✅ | Struktur repo, config, DB SQLite, logging, CLI, interface plugin, CI. **Belum:** Alembic. |
| M2 Job Discovery | 🟡 | 5 connector (Greenhouse, Lever, Ashby, Workable, Remotive), penangkap URL, dan katalog perusahaan; semuanya baru teruji dengan respons tiruan. Normalisasi, dedup, verifikasi URL ✅. **Belum:** uji ke API/situs sungguhan, portal Indonesia (tanpa API publik), cek robots.txt untuk penangkap URL. |
| M3 AI Intelligence | 🟡 | Parser CV heuristik dan skor transparan ✅. **Belum:** embedding/LLM, parser pengalaman kerja. |
| M4 Application Assistant | 🟡 | Dokumen template, guardrail, approval, tracker ✅ (mode manual). **Belum:** ekspor PDF, ATS check, mode Assisted/Authorized. |
| M5 MCP & Extension | ❌ | Belum dimulai. |
| M6 Production | ❌ | Belum: enkripsi, sandbox plugin, Docker, tinjauan keamanan, packaging rilis. |

## Cakupan test (147 test, semua offline)

| Area | File | Yang diuji |
|---|---|---|
| Domain | `tests/test_domain.py` | Normalisasi, dedup, skor, verifikasi, state machine, token, guardrail |
| Connector | `tests/test_connectors.py` | Normalisasi, filter, limit, retry 429/5xx, 404, JSON rusak, isolasi board, penyimpanan, dedup lintas sumber, verifikasi URL |
| Plugin | `tests/test_plugins.py` | Manifest, persetujuan, checksum berubah, kode rusak, subclass wajib |
| Parser CV | `tests/test_cv_parser.py` | Ekstraksi, tanpa mengarang, ekstensi/magic bytes/ukuran, DOCX |
| Lamaran | `tests/test_applications.py` | Seluruh approval gate, versi, pembatalan persetujuan, statistik |
| Lever | `tests/test_lever.py` | Normalisasi, filter, limit, retry, 404/JSON rusak, idempotensi |
| Ekspor DOCX | `tests/test_docx_export.py` | Konversi Markdown ke DOCX |
| Perintah sederhana | `tests/test_simple_cmd.py` | mulai, cari (filter), lamar, lacak, sumber, Remotive |
| Capture URL / JSON-LD | `tests/test_capture.py` | Parsing, SSRF, redirect, fallback, manual |
| Ashby/Workable | `tests/test_connectors_ats.py` | Normalisasi, retry, isolasi error |
| MCP | `tests/test_mcp.py` | Alat, tanpa approval, ringkasan profil, guard status |
| CLI | `tests/test_cli.py` | Alur end-to-end init → … → report, penghapusan data, trust plugin |

## Belum terverifikasi

- Connector Greenhouse, Lever, Remotive dan token di katalog terhadap **API produksi sungguhan** (jaringan lingkungan pengembangan memblokir; hanya respons rekaman yang diuji).
- Alur CI GitHub Actions (`ci.yml` ditulis tetapi belum dijalankan di GitHub).
- Perilaku pada Windows/macOS (dikembangkan dan diuji di Linux).
- Parser PDF terhadap CV nyata beragam; yang diuji adalah TXT dan DOCX buatan.

## Utang teknis

- Skema tanpa migrasi; `list_jobs`/dedup memuat semua baris ke memori.
- Kosakata skill terbatas (±100 istilah) dan hanya bahasa Inggris/teknis.
