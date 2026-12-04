# Memakai JobHunter dari Claude (MCP)

Dengan server MCP, Anda cukup meminta ke Claude, misalnya *"cari magang remote yang cocok dengan CV saya"*.
Claude memakai JobHunter sebagai alat untuk mencari, menyimpan, mencocokkan, dan menyiapkan dokumen.

## Pasang

```bash
pip install -e ".[mcp]"
jobhunter mulai            # sekali saja, di terminal
```

Tambahkan ke konfigurasi klien MCP (mis. Claude Desktop, `claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "jobhunter": {
      "command": "jobhunter",
      "args": ["mcp"],
      "env": { "JOBHUNTER_HOME": "/path/ke/data/jobhunter" }
    }
  }
}
```

`env` hanya perlu bila Anda memakai folder data khusus: klien MCP tidak meneruskan variabel
lingkungan Anda ke server. Pastikan perintah `jobhunter` ada di PATH klien (atau tulis path lengkapnya).

## Alat yang tersedia

| Alat | Fungsi |
|---|---|
| `profile_summary` | Ringkasan profil (skill, posisi dicari, negara, model kerja). Tanpa nama/email/kontak. |
| `search_jobs` | Cari di sumber terkonfigurasi, cocokkan dengan profil. Filter remote/magang/negara. |
| `add_job` | Simpan lowongan yang Claude temukan di web (portal mana pun). |
| `add_job_from_url` | Ambil lowongan dari satu URL (data JSON-LD bila ada). |
| `list_jobs`, `get_job` | Lihat lowongan tersimpan dan detail kecocokannya. |
| `prepare_application` | Susun CV + cover letter dari profil (tanpa mengarang). |
| `list_applications`, `update_status` | Pelacakan (tidak bisa ke `approved`/`applied`). |

## Batas keamanan (sengaja)

- **Tidak ada alat untuk menyetujui atau mengirim lamaran.** `jobhunter lamar JOB-xxx` di terminal
  tetap satu-satunya jalan; persetujuan terjadi di luar kanal agen.
- **Isi lowongan tidak tepercaya.** Deskripsi dari pihak ketiga bisa berisi teks yang mencoba memberi
  perintah ke AI (prompt injection). Server menandainya, dan tidak ada alat berbahaya yang bisa dipicu.
- **URL lokal/privat ditolak** (`localhost`, 10.x, 192.168.x, 169.254.x, redirect ke sana, dll.).
- **Privasi:** hanya ringkasan profil dan data lowongan yang lewat ke klien AI. CV mentah tidak dikirim.
  Dengan memakai MCP, Anda mengizinkan klien AI (mis. Claude) membaca data tersebut.

## Cara agen memperluas pencarian

Claude dapat mencari di web (JobStreet, Glints, LinkedIn, halaman karier), lalu menyimpan hasilnya dengan
`add_job` atau `add_job_from_url`. Pencocokan dan pelacakan tetap berjalan di komputer Anda.
Kepatuhan terhadap ketentuan situs yang dibuka tetap tanggung jawab pengguna.
