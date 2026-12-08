# Changelog

Format mengikuti [Keep a Changelog](https://keepachangelog.com/id/1.1.0/) dan [SemVer](https://semver.org/lang/id/).

## [Unreleased] — penguatan Core Engine

### Keamanan
- **SafeFetcher** (`infra/security/safe_http.py`): satu-satunya jalur HTTP untuk URL eksternal, dipakai bersama oleh `capture` dan `verify` (sebelumnya `verify` tidak punya perlindungan SSRF sama sekali). Menolak skema/port/kredensial terlarang, IP non-publik (termasuk IPv4-mapped, NAT64, 6to4, Teredo, metadata cloud, bentuk IP desimal/heksa), jawaban DNS campuran, dan redirect ke alamat privat. **Anti DNS-rebinding**: host di-resolve sekali per hop lalu koneksi di-pin ke IP tervalidasi (Host/SNI/verifikasi sertifikat tetap memakai nama asli).
- **Batas unduhan keras**: body di-stream dengan batas byte pada ukuran terdekompresi (bom gzip tidak dapat membengkak), validasi content-type/encoding, batas waktu total.
- **Guardrail dokumen** kini mengekstrak klaim dari TEKS dokumen (perusahaan, jabatan, periode, pendidikan, sertifikasi, metrik angka, klaim kerja dalam prosa) dan mencocokkannya dengan profil. Klaim tak pasti → `review_required` (fail closed), dapat di-attest eksplisit (`update-doc --attest`, tercatat di audit); klaim yang bertentangan dengan profil tidak bisa di-attest. Laporan memuat rujukan bukti.
- **Izin kerja ≠ preferensi negara ≠ remote.** Wizard `mulai` tidak lagi mengisi `work_authorizations` dari negara tujuan. Remote tidak lagi melewati cek izin kerja. Status eksplisit: `eligible`, `ineligible`, `employer_confirmation_required`, `unknown`.

- **Isolasi proses plugin (M8)**: connector plugin kini berjalan di subproses (`infra/plugins/isolated.py`), tidak lagi in-process. `python -I`, env bersih (hanya `secrets` yang dideklarasikan manifest), cwd sementara, plugin dijalankan dari salinan yang checksum-nya diverifikasi (tanpa TOCTOU), `RLIMIT_AS/CPU/NOFILE/FSIZE/CORE`, timeout dinding, batas baris/total byte/jumlah item, protokol JSON-lines dengan skema ketat (`infra/plugins/protocol.py`). Keluaran plugin = data tidak tepercaya: `source` dipaksa ke id plugin, status verifikasi direset (plugin tidak bisa mengaku `source_confirmed`), URL non-http(s) dibuang, teks dipotong.
- **Sandbox OS hanya diklaim bila terbukti saat runtime** (`infra/plugins/sandbox.py`): `unshare` memutus jaringan (diuji dengan koneksi nyata), `bwrap` memberi filesystem minimal (diuji dengan berkas kanari). `jobhunter plugin trust` menampilkan kontrol yang aktif dan peringatan jujur bila tidak ada sandbox OS.

### Ditambahkan
- Migrasi database **Alembic** (`infra/db/migrations`): baseline 0001 (skema 0.4.0), 0002 (kunci blocking dedup). DB 0.4.0 lama diadopsi otomatis; **backup otomatis** (`jobhunter.db.bak-<waktu>-<revisi>`) sebelum migrasi pada DB berisi; galat migrasi menyebut lokasi backup.
- `Store.list_jobs(limit, offset)`, `count_jobs`, `list_job_refs`; filter, penyembunyian duplikat, dan pagination dijalankan di SQL.
- Validasi `scoring_weights` (kunci dikenal, angka hingga ≥ 0, total > 0) dengan pesan yang dapat ditindaklanjuti.
- `MatchResult.eligibility` / `eligibility_note`; tampil di `cari`, `jobs match --explain`, dan MCP.
- CI: matrix Python 3.12/3.13 × extras `docs,dev` / `docs,dev,mcp` (job `mcp` mewajibkan SDK), job `pip-audit`.

### Diubah
- Dedup memakai **blocking key** (`company_key`, `url_key`) dan menggabungkan SEMUA grup yang dijembatani sebuah lowongan. 2000 lowongan: 49,3 dtk → 1,9 dtk (linear).
- Kelayakan kerja dilaporkan terpisah dari skor relevansi; bobot `work_authorization` pada konfigurasi lama diabaikan (tidak error).
- `update-doc`: status turun ke `preparing` bila hasil suntingan melanggar guardrail dan kembali `ready_to_apply` setelah diperbaiki.
- `verify`: URL yang diblokir kebijakan keamanan dicatat sebagai bukti (`blocked_by_policy`), BUKAN ditandai rusak.

### Catatan upgrade
- **Plugin kini berjalan di subproses.** `plugin sources` menandai plugin rusak sebagai `rusak` alih-alih gagal. Plugin yang mengandalkan env var tertentu harus mendeklarasikannya di `[permissions] secrets`. Di POSIX saja; di Windows plugin ditolak (fail closed). Setiap pencarian menambah ±0,3–0,5 dtk per plugin untuk memulai proses.
- **Periksa `work_authorizations` di profil Anda.** Profil dari wizard lama berisi negara tujuan yang diasumsikan sebagai izin kerja. Kosongkan/perbaiki bila bukan izin kerja legal Anda; nilai kosong berarti `unknown`, bukan ditolak.
- Dependensi baru: `alembic`.
- `capture_url` / `verify_jobs` menerima `resolver=` (injeksi DNS untuk tes). Injeksi `transport=` tidak lagi melewati pemeriksaan DNS.

### Belum selesai
- Pembatasan jaringan per host (allowlist) untuk plugin: belum ada; hanya "putus total" atau "tidak dibatasi".
- Jalur `bwrap` belum teruji di mesin pengembangan (tidak terpasang); aktif hanya bila probe runtime lulus.
- Landlock belum diimplementasikan.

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
