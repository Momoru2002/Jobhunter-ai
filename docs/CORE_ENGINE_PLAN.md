# Core Engine — audit & rencana implementasi

Status per audit teknis (lihat laporan audit). Semua klaim "selesai" di bawah diverifikasi dengan tes yang dijalankan.

## Status item audit

| Item | Status | Bukti |
|---|---|---|
| P1 SSRF verifikasi + capture satu implementasi | Selesai (M2) | `tests/test_safe_http.py`; uji manual TLS lokal: koneksi di-pin, sertifikat divalidasi terhadap nama asli |
| P1 Streaming + batas unduhan keras | Selesai (M2) | bom gzip 50 MB → dipotong 1 MB; body tak berujung berhenti ≈ batas |
| P1 Isolasi proses plugin | Selesai (M8) — sandbox OS bersyarat | `tests/test_plugin_isolation.py` (env secret, crash, timeout, CPU, OOM, output raksasa, spoofing keluaran, jaringan diputus). Tanpa `bwrap`, filesystem TIDAK terisolasi (didokumentasikan) |
| P1 Guardrail klaim dokumen | Selesai (M4) | `tests/test_guardrails_claims.py` |
| P1 Izin kerja vs preferensi | Selesai (M3) | `tests/test_eligibility.py` |
| P1 CI/MCP | Selesai (M1) | matrix extras; `JOBHUNTER_REQUIRE_MCP` |
| P1 Alembic | Selesai (M6) | `tests/test_migrations.py` (baru, adopsi 0.4.0, backup, idempoten, kegagalan, drift) |
| P2 Dedup tanpa scan penuh + merge grup | Selesai (M7) | benchmark 2000: 49,3 → 1,9 dtk |
| P2 Pagination | Selesai di Store (M7); belum dipakai semua perintah CLI | `list_jobs(limit, offset)` |
| P2 Eligibility terpisah dari relevansi | Selesai (M3) | total skor tidak berubah oleh izin kerja |
| P2 Validasi bobot | Selesai (M5) | `tests/test_scoring_weights.py` |
| P2 Parser CV, heuristik verifikasi, monitoring connector, tes performa/integrasi lanjutan | Belum | M9–M11 |

## Temuan arsitektur (terverifikasi di kode)

- `interfaces/mcp/tools.py` mengimpor `available_connectors` dari `interfaces/cli/context.py`: antarmuka MCP bergantung pada modul CLI. Perakitan konteks (settings, DB, connector, plugin) harus pindah ke lapisan netral agar FastAPI/worker memakai jalur yang sama.
- Orkestrasi alur (`cari`, `lamar`, `sumber`) tinggal di `interfaces/cli/simple_cmd.py`; MCP mengulang sebagian alur pencarian. Ini calon duplikasi logika.
- `core/` tidak mengimpor adapter konkret (baik); namun `core/services/{capture,search}` kini mengimpor `infra.security.safe_http`. Ini disengaja (satu jalur keamanan) tetapi sebaiknya lewat port `HttpFetcher` agar `core` murni.

## Milestone berikutnya (urut rekomendasi)

1. ~~**M8 — Isolasi proses plugin.**~~ **Selesai.** (Rencana awal: jalankan connector plugin di subproses (`python -I`, env bersih tanpa secret, cwd sementara, `RLIMIT_AS/CPU/NOFILE`, timeout, protokol JSON-lines). Pembatasan filesystem/jaringan hanya nyata bila ada sandbox OS (bubblewrap/unshare/Landlock); tanpa itu dokumentasikan sebagai batas kepercayaan, bukan kontrol keamanan. Acceptance: plugin uji tidak melihat env secret; crash/timeout/OOM terkurung.)
2. **M9 — Lapisan aplikasi netral.** Pindahkan `build_ctx`/`available_connectors` dan orkestrasi `cari/lamar/sumber` ke `core/app` (fasad `JobHunterApp`); CLI, MCP, kelak FastAPI hanya memanggil fasad. Terapkan pagination di perintah CLI.
3. **M10 — Verifikasi & connector.** Heuristik lowongan kedaluwarsa/mencurigakan, kesehatan sumber (kegagalan beruntun, backoff, status per sumber).
4. **M11 — Parser CV** (skill, pengalaman, pendidikan, sertifikasi) dengan korpus uji; **port AI provider** (tanpa LLM wajib; tanpa kunci → fitur LLM nonaktif).
5. Baru setelah fasad stabil: kontrak REST/API dan desain multi-user (tenant) di atas fasad yang sama.

## Batas yang disengaja
Tidak ada microservices, Kubernetes, vector DB, LLM wajib, atau auto-apply tanpa persetujuan.
