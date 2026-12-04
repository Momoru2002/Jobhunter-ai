# Berkontribusi

Terima kasih sudah tertarik! Proyek ini memprioritaskan **kejujuran fitur**, **kepatuhan terhadap sumber data**, dan **kontrol pengguna**.

## Menyiapkan lingkungan

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[docs,dev]"
pytest          # semua test berjalan offline
ruff check .
```

## Aturan yang tidak bisa ditawar

1. **Test tidak boleh memakai jaringan eksternal.** Gunakan `httpx.MockTransport` dan fixture di `tests/fixtures/`.
2. **Test tidak boleh mengirim lamaran sungguhan.**
3. **Jangan menambah scraper untuk situs yang ketentuannya melarang otomatisasi**, dan jangan menambah bypass CAPTCHA/login/anti-bot. Connector baru wajib mencantumkan `terms_url` dan `access_method` yang jujur.
4. **Jangan melemahkan approval gate** atau guardrail. Perubahan di `core/domain/states.py` dan `guardrails.py` wajib disertai test yang membuktikan lamaran tidak bisa lolos tanpa persetujuan.
5. **Jangan mengklaim fitur selesai** di README/docs jika belum berfungsi dan teruji. Perbarui `DEVELOPMENT_STATUS.md` dan `CHANGELOG.md` dalam PR yang sama.
6. Jangan menambahkan data lowongan fiktif sebagai hasil pencarian. Fixture uji harus jelas bertanda fixture.
7. Skor harus tetap dapat dijelaskan per komponen; komponen tanpa data dikecualikan, bukan ditebak.

## Alur PR

- Cabang dari `main`, perubahan kecil dan terfokus.
- Tambahkan/ubah test untuk setiap perilaku baru; `pytest` dan `ruff check .` harus hijau.
- Jelaskan *mengapa*, bukan hanya *apa*, di deskripsi PR.

## Menulis connector

Ikuti [docs/PLUGIN_DEVELOPMENT.md](docs/PLUGIN_DEVELOPMENT.md) dan contoh di `examples/plugins/jsonfeed`. Sertakan test offline dengan respons rekaman.

## Gaya kode

Python 3.12+, type hints, `ruff` (lihat `pyproject.toml`). Pesan untuk pengguna ditulis dalam Bahasa Indonesia, jelas, dan menyarankan langkah perbaikan.


## Lisensi kontribusi

Kontribusi ke inti repositori ini dirilis di bawah lisensi MIT (lihat `LICENSE`). Kode **PRO** berada di
repositori privat terpisah dan tidak menerima kontribusi eksternal (lihat `LICENSE-PRO.md`).
