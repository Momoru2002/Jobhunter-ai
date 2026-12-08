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
│   └── plugins/               manifest + loader (+ checksum/trust) + isolated (subproses) + sandbox + protocol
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
| SQLite + Alembic | Tanpa server DB. Skema dikelola migrasi (`infra/db/migrations`), backup otomatis sebelum upgrade; DB in-memory (tes) memakai `create_all`, dijaga tidak menyimpang oleh test drift. |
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
