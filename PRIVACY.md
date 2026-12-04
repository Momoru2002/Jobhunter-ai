# Privasi

Ringkas: **data Anda tetap di komputer Anda.** Versi 0.1.0 tidak memiliki server, akun, telemetri, atau integrasi layanan AI.

## Data apa yang disimpan

| Data | Di mana | Isi |
|---|---|---|
| Profil kandidat | SQLite lokal | Nama, email, skill, pendidikan, pengalaman, bahasa, preferensi, harapan gaji, izin kerja |
| Lowongan | SQLite lokal | Data publik dari sumber, status verifikasi, bukti cek URL |
| Lamaran & dokumen | SQLite lokal | Status, catatan, versi CV/cover letter, riwayat kejadian |
| Konfigurasi | `config.yaml` | Waktu persetujuan, sumber dinonaktifkan, board yang dipantau, plugin yang disetujui |
| File CV asli | **Tidak disalin** | Hanya teks yang diekstrak yang diproses; berkas Anda tidak dipindahkan |

Lokasi default: `~/.jobhunter` (atau `$JOBHUNTER_HOME`).

## Data apa yang dikirim keluar

- **CV dan profil Anda tidak dikirim ke mana pun.** Tidak ada penyedia LLM/embedding di versi ini.
- Permintaan jaringan hanya: (a) ke API sumber lowongan yang Anda aktifkan (mis. `boards-api.greenhouse.io`), berisi nama board dan parameter standar — **bukan** data pribadi; (b) ke URL lamaran lowongan saat Anda menjalankan `jobs verify`.
- Server sumber tentu dapat melihat alamat IP Anda dan `User-Agent: jobhunter-ai/0.1`.
- Plugin pihak ketiga yang Anda setujui dapat melakukan permintaan jaringan lain. Baca izinnya sebelum menyetujui.

## Hak Anda atas data

- **Lihat/ekspor:** `jobhunter profile export`, `jobhunter application export`.
- **Koreksi:** edit YAML lalu `profile load`; dokumen lewat `application update-doc`.
- **Hapus:** `jobhunter data-delete` menghapus seluruh folder data secara permanen.

## Catatan penting

- Data **tidak dienkripsi** di disk; gunakan enkripsi disk sistem operasi (lihat [SECURITY.md](SECURITY.md)).
- Saat integrasi LLM ditambahkan nanti, mengirim CV ke penyedia pihak ketiga akan menjadi **opt-in** dengan peringatan eksplisit, dan opsi model lokal akan didukung.
- Bila Anda menggunakan alat ini untuk data pribadi pihak lain atau memproses data warga negara dengan hukum pelindungan data tertentu (mis. UU PDP Indonesia, GDPR), Anda bertanggung jawab atas kepatuhannya. Dokumen ini bukan nasihat hukum.
