# Plugin contoh: JSON Feed

Referensi minimal untuk developer plugin. Lihat `docs/PLUGIN_DEVELOPMENT.md`.

> Plugin dijalankan di subproses terisolasi: env var induk tidak terlihat kecuali dideklarasikan di `[permissions] secrets`; `print()` diarahkan ke stderr; hasil `normalize()` divalidasi ulang oleh induk (`source`/status verifikasi tidak bisa dipalsukan, URL harus http/https).

```bash
jobhunter plugin check examples/plugins/jsonfeed
jobhunter plugin trust examples/plugins/jsonfeed
```
