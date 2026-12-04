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
