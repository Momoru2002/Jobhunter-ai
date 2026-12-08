# Pengembangan Plugin

Plugin menambah sumber lowongan tanpa mengubah core. Saat ini yang didukung dimuat oleh loader hanyalah jenis **`job_source`**; jenis lain (`ai_provider`, `embedding`, `document_parser`, `browser_handler`, `notification`, `export`) sudah dikenali manifest tetapi belum punya port di core (lihat [ROADMAP](../ROADMAP.md)).

## Struktur

```
plugin-saya/
├── plugin.toml
└── plugin_saya.py        # modul yang ditunjuk entry_point
```

Contoh lengkap: [`examples/plugins/jsonfeed`](../examples/plugins/jsonfeed).

## Manifest (`plugin.toml`)

```toml
[plugin]
id = "plugin-saya"                 # unik
name = "Plugin Saya"
version = "0.1.0"
kind = "job_source"
api_version = "1"                  # harus "1"
entry_point = "plugin_saya:KelasConnector"
docs = "README.md"

[compliance]                       # WAJIB untuk job_source
access_method = "public_api"       # public_api | rss | partner_api | authorized_browser
terms_url = "https://..."          # tautan ketentuan layanan sumber
robots_respected = true
auto_submit = false

[permissions]                      # jujur; ditampilkan saat pengguna menyetujui
network = ["api.contoh.com"]
filesystem = []
secrets = []
browser = false

[dependencies]
python = ">=3.12"
packages = ["httpx>=0.27"]

[config_schema]
type = "object"
```

## Kelas connector

```python
from jobhunter.core.ports.connector import (
    Capabilities, ConnectorError, JobSourceConnector, SearchQuery)
from jobhunter.core.domain.models import JobListing

class KelasConnector(JobSourceConnector):
    name = "plugin-saya"

    def __init__(self, **config): ...          # config dari plugin_config.<id> di config.yaml

    def capabilities(self) -> Capabilities:
        return Capabilities(access_method="public_api")

    async def discover(self, query: SearchQuery):   # async generator
        ...                                          # yield dict mentah; raise ConnectorError bila gagal

    def normalize(self, raw: dict) -> JobListing:
        ...
```

## Aturan yang ditegakkan loader

1. Manifest valid, `api_version` didukung, `job_source` punya `[compliance]`.
2. Plugin **harus disetujui** pengguna (`jobhunter plugin trust`); persetujuan terikat pada **checksum seluruh isi folder**. Mengubah satu byte membuat plugin ditolak sampai disetujui ulang.
3. Kelas harus turunan `JobSourceConnector`.
4. `capabilities().auto_submit=True` ditolak kecuali manifest juga mendeklarasikannya.
5. Error/crash/timeout plugin terkurung di subproses dan dilaporkan sebagai galat sumber; satu plugin rusak tidak menjatuhkan pencarian lain.

## Kewajiban Anda sebagai pembuat connector

- **Patuhi ketentuan layanan dan robots sumber.** Utamakan API resmi/feeds publik. Jangan menembus CAPTCHA, login, atau anti-bot.
- Terapkan rate limit, timeout, dan retry dengan backoff (lihat `GreenhouseConnector` sebagai acuan).
- Jangan mengklaim `verification_status=source_confirmed` kecuali sumber benar-benar menyatakan lowongan terbuka.
- **Tulis test tanpa jaringan**: gunakan `httpx.MockTransport` dan fixture JSON (lihat `tests/test_connectors.py`, `tests/test_plugins.py`).

## Keterbatasan keamanan

Plugin dijalankan di **subproses terisolasi** (bukan in-process). Yang selalu berlaku untuk kode Anda:

- `python -I`; **env bersih** — `os.environ` hanya berisi PATH/HOME/TMPDIR/LANG dan variabel yang Anda deklarasikan di `[permissions] secrets` (disetujui pengguna). Jangan mengandalkan env lain.
- cwd = folder sementara yang dihapus setelah selesai; folder plugin adalah **salinan** (jangan menulis ke sana).
- Batas default: 2 GiB address space, 30 dtk CPU, 60 dtk waktu dinding, 128 file terbuka, berkas ≤ 16 MiB, baris protokol ≤ 1 MiB, total output ≤ 32 MiB, ≤ 1000 item per pencarian.
- `print()` dan stdout diarahkan ke stderr (protokol memakai kanal privat); stdin kosong.
- Hasil `normalize()` divalidasi ulang oleh induk: `source` dipaksa ke id plugin, status verifikasi direset (hanya induk yang memverifikasi), URL harus `http(s)`, `description` dipotong 100.000 karakter.
- Plugin yang tidak mendeklarasikan `network` dijalankan **tanpa jaringan** bila OS menyediakan pemutusan jaringan yang lulus uji (lihat `jobhunter plugin trust`).

Yang TIDAK dijamin: tanpa `bubblewrap`, filesystem tidak terisolasi (plugin berjalan sebagai pengguna dan dapat membaca file Anda), dan host di `permissions.network` tidak dipaksakan per host. Izin di manifest tetap pernyataan yang ditinjau pengguna. Hanya setujui plugin yang kodenya sudah dibaca. Hanya POSIX.
