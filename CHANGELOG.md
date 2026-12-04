# Changelog

Format mengikuti [Keep a Changelog](https://keepachangelog.com/id/1.1.0/) dan [SemVer](https://semver.org/lang/id/).

## [0.4.0] — 2026-12-04 (alpha)

### Ditambahkan
- `jobhunter tambah <url>`: tangkap lowongan dari URL yang dibuka pengguna (JSON-LD `JobPosting`, fallback judul/teks) atau manual (`--judul --perusahaan --teks`). Satu permintaan, tanpa login/bypass.
- Parser JSON-LD `JobPosting` (gaji, lokasi, remote, tipe kerja, kedaluwarsa via `validThrough`).
- Connector **Ashby** dan **Workable**; `sumber pasang <ats> <token>` untuk perusahaan buatan sendiri.
- `cari --negara`.
- **Server MCP** (`jobhunter mcp`, extra `mcp`): 9 alat; tanpa alat approve/mark-applied; profil hanya ringkasan; URL privat ditolak.
- docs/MCP.md dan docs/PRO_PLAN.md (rencana paket berbayar; belum ada kode penagihan).
- 34 test baru (total 147).

### Keamanan
- Pengambilan URL memvalidasi setiap hop redirect sebelum permintaan dikirim (cegah SSRF ke alamat lokal/privat). DNS-rebinding belum ditangani.

### Catatan
- Connector Ashby/Workable dan penangkap URL belum diuji ke situs sungguhan; hanya dengan respons tiruan dan smoke test MCP stdio.

## [0.3.0] — 2026-12-04 (alpha)

### Ditambahkan
- Perintah sederhana: `mulai` (wizard), `cari` (cari + verifikasi + cocokkan, filter `--remote`/`--magang`), `lamar` (prepare → tinjau → setujui → catat dalam satu alur, approval tetap lewat jawaban langsung pengguna), `lacak`.
- `sumber`: katalog perusahaan bawaan (Greenhouse/Lever) per tag/id, `sumber cek` untuk tes token langsung.
- Connector **Remotive** (feed remote publik) dengan atribusi dan satu permintaan per pencarian.
- 10 test baru (total 113).

### Catatan
- Katalog perusahaan dan connector Remotive belum diuji ke API sungguhan.

## [0.2.0] — 2026-12-04 (alpha)

### Ditambahkan
- Connector **Lever** (Postings API publik): retry + backoff, rate limit, isolasi galat per site, filter kata kunci lokal, normalisasi gaji/negara/tipe kerja. Opsional: aktif setelah `jobhunter plugin set-lever <site>`.
- Ekspor dokumen ke **DOCX**: `jobhunter application export JOB-001 ./out --format docx` (butuh extra `docs`).
- **Audit log** aktif: setiap peristiwa lamaran (disetujui, terkirim, status berubah, dokumen disunting) dicatat ke tabel `audit_logs`; token persetujuan tidak pernah dicatat.
- 11 test baru (total 103).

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
Lihat bagian *Keterbatasan* di [README](README.md) dan [SECURITY.md](SECURITY.md). Highlight: connector belum diuji ke API sungguhan, data tidak dienkripsi, plugin tidak di-sandbox, belum ada MCP/API/extension/mode otomatis.
