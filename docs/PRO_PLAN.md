# Rencana PRO (berbayar)

Status: **rencana, belum ada kode penagihan.** Dokumen ini menjelaskan apa yang realistis dan apa yang
perlu dibangun sebelum ada paket berbayar.

## Prinsip

JobHunter lokal (CLI + MCP) tetap **gratis dan open source (MIT)**. Fitur berbayar tidak boleh dibuat
dengan "kunci" di dalam kode lokal: siapa pun bisa mengubah kode itu. Nilai PRO harus berupa **layanan
yang berjalan di server kita**, yang memang punya biaya operasional.

## Calon fitur PRO (butuh server)

| Fitur | Mengapa berbayar |
|---|---|
| Indeks lowongan terpusat (hasil crawl sumber resmi/API berlisensi) | Biaya server, API berlisensi, dan perawatan |
| Pencarian global cepat tanpa mengatur sumber | Memerlukan indeks di atas |
| Peringatan lowongan baru (email/Telegram) | Perlu penjadwal yang selalu aktif |
| Pencocokan berbasis AI (embedding/LLM) yang dikelola | Biaya inferensi per pengguna |
| Sinkronisasi antar perangkat (terenkripsi) | Penyimpanan |

## Yang harus ada sebelum menarik pembayaran

1. **Backend**: akun, login, API key per pengguna, pembatasan pemakaian.
2. **Pembayaran**: penyedia seperti Midtrans/Xendit (lokal) atau Stripe; langganan, faktur, pajak.
3. **Hukum**: kebijakan privasi dan kepatuhan **UU PDP** (data CV adalah data pribadi), syarat layanan,
   hak hapus data. Perlu ditinjau konsultan hukum.
4. **Hak data**: indeks terpusat hanya dari sumber yang ketentuannya mengizinkan (API resmi/lisensi).
   Scraping portal tanpa izin tidak boleh dijadikan produk berbayar.
5. **Privasi by design**: CV tetap diproses di perangkat pengguna; server hanya menerima kueri, bukan CV.

## Titik sambung di kode saat ini

`JobSourceConnector` (core/ports) sudah menjadi kontrak sumber. Layanan PRO nantinya hanya satu connector
baru (mis. `pro_index`) yang memakai API key pengguna, sehingga alur `cari`/MCP tidak berubah.
