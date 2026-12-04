# Roadmap

Urutan di bawah adalah rencana, bukan janji tanggal. Setiap butir dianggap selesai hanya bila berfungsi **dan** teruji.

## Sudah dikerjakan (v0.1.0)
Fondasi, CLI, connector Greenhouse, normalisasi, dedup, verifikasi URL, parser CV, skor transparan, dokumen + guardrail, approval gate, tracker, sistem plugin. Lihat [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md).

## Berikutnya — v0.2: Discovery lebih luas (patuh ketentuan)
- [ ] Verifikasi uji nyata connector Greenhouse terhadap API sungguhan dan perbaikan bila perlu
- [x] Connector Lever (Postings API publik) — v0.2.0
- [x] Feed remote Remotive (v0.3.0); We Work Remotely belum
- [x] Parser JSON-LD (v0.4.0) `JobPosting` untuk halaman karier perusahaan (penangkap URL v0.4.0 berbasis satu URL yang dibuka pengguna; pengecekan robots.txt belum ada)
- [ ] Tinjauan ToS/API portal Indonesia (JobStreet, Glints, Kalibrr, Karir.com, Dealls); connector hanya jika ada jalur resmi
- [ ] Alembic untuk migrasi skema

## v0.3: Dokumen & kecerdasan opsional
- [x] Ekspor DOCX (v0.2.0)
- [ ] Ekspor PDF
- [ ] Port `LLMProvider` + `EmbeddingProvider` (opt-in; dukungan model lokal)
- [ ] Skor semantik berbasis embedding multibahasa (ID/EN), dievaluasi pada sampel berlabel
- [ ] Pemeriksaan kesesuaian ATS
- [ ] Parser pengalaman kerja dari CV (dengan review pengguna)

## v0.4: Agen & integrasi
- [x] MCP server (v0.4.0) (`search_jobs`, `get_job_details`, `match_candidate`, `prepare_*`, …) dengan approval gate di luar kanal agen
- [ ] REST API lokal (127.0.0.1, token) — spesifikasi di [docs/API_MCP_SPEC.md](docs/API_MCP_SPEC.md)
- [ ] Background agent: pencarian terjadwal, refresh, pengingat tindak lanjut, notifikasi
- [ ] Mode **Assisted**: pengisian formulir via Playwright di browser terlihat, tanpa submit otomatis

## v0.5: Browser extension
- [ ] Extension Manifest V3 untuk *user-initiated capture* halaman yang sedang dibuka pengguna

## v1.0: Produksi
- [ ] Enkripsi data at-rest + keyring OS
- [ ] Plugin di subprocess dengan allowlist jaringan
- [x] Audit log aktif (v0.2.0)
- [ ] tinjauan keamanan, PostgreSQL/pgvector (opsional), Docker, rilis paket
- [ ] **Authorized Automation Mode** hanya untuk platform yang secara eksplisit mengizinkan, dengan batas harian dan pengecekan duplikasi

## Tidak akan dikerjakan
Pengiriman lamaran massal, identitas palsu, bypass anti-bot/CAPTCHA, dan menyimpan kata sandi portal kerja.
