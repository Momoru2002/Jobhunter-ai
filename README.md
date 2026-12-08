# JobHunter AI

**Toolkit personal untuk mencari, memverifikasi, mencocokkan, dan melacak lamaran kerja — dari terminal, dengan kendali penuh di tangan Anda.**

[![Python](https://img.shields.io/badge/python-3.12%2B-blue)](pyproject.toml)
[![License: MIT (core)](https://img.shields.io/badge/license-MIT%20(core)-green)](LICENSE)
[![Status](https://img.shields.io/badge/status-alpha%20v0.4.0-orange)](DEVELOPMENT_STATUS.md)

JobHunter AI **bukan** job portal dan bukan aplikasi web. Ini alat command-line yang berjalan di komputer Anda, menyimpan data secara lokal, dan mengikuti satu alur kerja:

```
Find → Verify → Understand → Match → Prepare → Approve → Apply → Track
```

> **Status: alpha (v0.4.0).** Inti alur sudah berfungsi dan teruji (lihat [apa yang sudah ada](#status-fitur)), tetapi banyak fitur dari visi produk **belum dibangun**. README ini sengaja memisahkan keduanya dengan jelas.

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

**Sudah berfungsi (diuji otomatis, 147 test):**

- CLI lengkap: `init`, `profile`, `search`, `jobs`, `match`, `application`, `plugin`, `report`, `data-delete`
- Connector **Greenhouse** dan **Lever** (API publik) dengan rate limit, retry + backoff, timeout, dan isolasi error per board/site
- Perintah sederhana `mulai`, `cari`, `lamar`, `lacak`, `sumber`; katalog perusahaan bawaan; feed remote **Remotive**
- Ekspor CV & cover letter ke **Markdown dan DOCX**; **audit log** peristiwa lamaran
- Normalisasi ke model lowongan standar, deteksi **duplikat** (kunci eksak, URL kanonik, kemiripan fuzzy lintas sumber)
- **Verifikasi URL** dengan bukti tersimpan, deteksi teks "lowongan ditutup", skor kesegaran
- Parser CV (PDF, DOCX, TXT, MD) → draf profil yang bisa Anda sunting
- **Skor kecocokan transparan** dan dapat dikonfigurasi, dengan *blocker* untuk izin kerja
- Pembuat CV & cover letter berbasis template + **guardrail anti-fabrikasi**, dengan riwayat versi
- **Approval gate** + state machine lamaran + tracker + statistik
- Sistem **plugin** (manifest, izin, persetujuan terikat checksum) dengan plugin contoh

**Belum dibangun** (lihat [ROADMAP](ROADMAP.md)): mode Assisted/Authorized (pengisian form otomatis), REST API, browser extension, background agent & notifikasi, integrasi LLM/embedding, ekspor PDF, connector portal Indonesia, enkripsi data at-rest, migrasi Alembic, PostgreSQL/pgvector, Docker.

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

Lima perintah untuk pemakaian sehari-hari:

```bash
jobhunter mulai                    # sekali saja: tanya-jawab (privasi, CV, posisi, sumber lowongan)
jobhunter cari                     # cari + verifikasi + cocokkan, urut dari yang paling cocok
jobhunter cari "data analyst" --remote      # sesuai pilihan Anda sendiri
jobhunter cari --magang            # hanya magang/internship
jobhunter cari --negara Singapore  # filter negara/lokasi
jobhunter tambah <url>             # lowongan dari portal mana pun yang Anda buka (JobStreet, Glints, LinkedIn, ...)
jobhunter tambah --judul "Data Intern" --perusahaan Foo --teks deskripsi.txt   # manual bila situs memblokir
jobhunter lamar JOB-001            # siapkan dokumen -> tinjau -> setujui -> catat (Anda yang mengirim)
jobhunter lacak                    # semua lamaran; ubah status: jobhunter lacak JOB-001 interview
```

Mengatur sumber lowongan:

```bash
jobhunter sumber                           # daftar perusahaan bawaan dan yang sedang dipantau
jobhunter sumber tambah remote magang remotive   # per tag, per id perusahaan, atau 'semua'
jobhunter sumber pasang ashby notion       # perusahaan buatan sendiri (greenhouse/lever/ashby/workable)
jobhunter sumber cek                       # tes token ke API sungguhan; hapus yang gagal
```

> Daftar perusahaan bawaan **belum diverifikasi** terhadap API sungguhan. Jalankan `jobhunter sumber cek`
> sebelum mengandalkannya. Feed Remotive menampilkan atribusi dan hanya dipanggil sekali per pencarian.

JobHunter tidak pernah mengirim lamaran. `lamar` hanya menyiapkan file (Markdown + DOCX di folder
`dokumen/JOB-xxx`), meminta persetujuan Anda, lalu mencatat setelah Anda mengirim sendiri lewat URL lowongan.

<details>
<summary>Alur lengkap perintah lanjutan (kontrol penuh per langkah)</summary>

```bash
jobhunter init
jobhunter profile import cv.pdf
jobhunter profile export profile.yaml      # edit file ini
jobhunter profile load profile.yaml
jobhunter plugin set-boards gitlab cloudflare
jobhunter plugin set-lever <site-lever>
jobhunter search --role "python developer" --remote
jobhunter jobs verify
jobhunter match --explain
jobhunter application prepare JOB-001
jobhunter application review JOB-001
jobhunter application approve JOB-001      # menghasilkan token sekali pakai
jobhunter application mark-applied JOB-001 --token <token>
jobhunter application set-status JOB-001 interview
jobhunter report
```

</details>

## Pakai lewat Claude (MCP)

`pip install -e ".[mcp]"` lalu `jobhunter mcp`: Claude bisa mencari di web, menyimpan lowongan, mencocokkan
dengan profil, dan menyiapkan dokumen. Claude **tidak bisa** menyetujui atau mengirim lamaran.
Panduan: [docs/MCP.md](docs/MCP.md). Rencana paket berbayar: [docs/PRO_PLAN.md](docs/PRO_PLAN.md).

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

Kontribusi disambut; baca [CONTRIBUTING.md](CONTRIBUTING.md). Inti dirilis di bawah [lisensi MIT](LICENSE) (c) Momoru2002. Fitur **PRO** berbayar (paket terpisah,
repositori privat) memakai [lisensi proprietari](LICENSE-PRO.md); lihat [rencana PRO](docs/PRO_PLAN.md).
