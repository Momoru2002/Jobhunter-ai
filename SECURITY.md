# Keamanan

JobHunter AI menangani data pribadi (CV, kontak, riwayat lamaran). Dokumen ini menjelaskan apa yang **sudah** dilindungi, apa yang **belum**, dan cara melapor.

## Yang sudah ada (v0.1.0)

| Kontrol | Detail |
|---|---|
| Approval gate | `applied` hanya dari `approved`; persetujuan = token acak 192-bit, hanya hash SHA-256 yang disimpan, dibandingkan `hmac.compare_digest`, sekali pakai. Agen tidak dapat menyetujui (`actor != "user"` ditolak). |
| Anti-fabrikasi | Guardrail memeriksa skill, perusahaan, sertifikasi terhadap profil; klaim tak didukung memblokir persetujuan. |
| Validasi file CV | Whitelist ekstensi, batas 10 MB, pengecekan *magic bytes* PDF/DOCX. Teks diproses lokal. |
| Validasi input | Model Pydantic untuk profil/lowongan/manifest; YAML dimuat dengan `safe_load`. |
| Plugin | Manifest tervalidasi; wajib disetujui pengguna; persetujuan terikat checksum isi (dijalankan dari salinan yang diverifikasi); dijalankan di subproses terisolasi (M8). |
| Jaringan | Hanya ke sumber yang diaktifkan; timeout, retry terbatas, rate limit antar board, `User-Agent` jujur. Tidak ada bypass CAPTCHA/login/anti-bot. |
| Rahasia | Tidak ada kredensial portal kerja yang disimpan. Token persetujuan hanya disimpan sebagai hash. |
| Folder data | Dibuat dengan izin `0700` (di sistem yang mendukung). |
| Penghapusan | `jobhunter data-delete` menghapus seluruh data dengan konfirmasi eksplisit. |
| Test keamanan | Test memastikan lamaran tak bisa dicatat tanpa persetujuan, token salah/ulang ditolak, dan plugin termodifikasi ditolak. |

## Yang belum ada — baca sebelum memakai

- **Tidak ada enkripsi at-rest.** Profil, dokumen, dan lowongan tersimpan sebagai teks biasa di SQLite (`~/.jobhunter/jobhunter.db`). Lindungi dengan enkripsi disk sistem operasi; jangan pakai di komputer bersama.
- **Pengambilan URL**: semua fetch eksternal lewat `SafeFetcher` (IP publik saja, pin IP anti DNS-rebinding, redirect divalidasi per hop, batas byte terdekompresi). Connector bawaan hanya menghubungi host API tetap; plugin yang membuat klien HTTP sendiri TIDAK dilindungi.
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
| Plugin berbahaya | Persetujuan + checksum (salinan terverifikasi) + subproses (env bersih, rlimit, timeout) + validasi keluaran; sandbox OS bila tersedia | **Sedang** dengan `bwrap`; **Tinggi** tanpa sandbox OS (plugin dapat membaca file pengguna) |
| Kebocoran data lokal | Izin folder | **Sedang**: data tidak terenkripsi |
| Sumber mengubah format / menyajikan data buruk | Validasi model, galat per item, circuit via `plugin disable` | Rendah |

## Melaporkan kerentanan

Jangan membuka issue publik untuk kerentanan. Laporkan secara privat lewat fitur **Security Advisories** di repositori GitHub proyek (tab *Security → Report a vulnerability*). Sertakan langkah reproduksi, versi, dan dampak. Mohon beri waktu wajar untuk perbaikan sebelum pengungkapan publik.
