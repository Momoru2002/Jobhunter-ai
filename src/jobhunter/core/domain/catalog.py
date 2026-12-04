"""Daftar perusahaan bawaan (kurasi) agar pengguna tidak perlu mencari token ATS sendiri.

PENTING: daftar ini ditulis dari pengetahuan umum dan BELUM diverifikasi terhadap API sungguhan.
Perusahaan dapat mengganti token atau menutup board kapan saja. Jalankan ``jobhunter sumber cek``
untuk mengetes token yang Anda pilih; entri yang gagal bisa dihapus dengan ``sumber hapus``.
Tag ``intern`` berarti perusahaan itu umumnya membuka program magang, bukan jaminan ada lowongan
magang saat ini (filter ``--magang`` memeriksa judul lowongan yang sebenarnya).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CatalogEntry:
    id: str
    name: str
    ats: str  # greenhouse | lever
    token: str
    tags: tuple[str, ...] = ()


CATALOG: tuple[CatalogEntry, ...] = (
    CatalogEntry("gitlab", "GitLab", "greenhouse", "gitlab", ("remote", "tech")),
    CatalogEntry("cloudflare", "Cloudflare", "greenhouse", "cloudflare", ("remote", "intern", "tech")),
    CatalogEntry("stripe", "Stripe", "greenhouse", "stripe", ("intern", "tech", "fintech")),
    CatalogEntry("airbnb", "Airbnb", "greenhouse", "airbnb", ("intern", "tech")),
    CatalogEntry("discord", "Discord", "greenhouse", "discord", ("remote", "tech")),
    CatalogEntry("figma", "Figma", "greenhouse", "figma", ("intern", "tech", "design")),
    CatalogEntry("databricks", "Databricks", "greenhouse", "databricks", ("intern", "tech", "data")),
    CatalogEntry("reddit", "Reddit", "greenhouse", "reddit", ("remote", "intern", "tech")),
    CatalogEntry("pinterest", "Pinterest", "greenhouse", "pinterest", ("intern", "tech")),
    CatalogEntry("dropbox", "Dropbox", "greenhouse", "dropbox", ("remote", "intern", "tech")),
    CatalogEntry("coinbase", "Coinbase", "greenhouse", "coinbase", ("remote", "intern", "fintech")),
    CatalogEntry("asana", "Asana", "greenhouse", "asana", ("remote", "intern", "tech")),
    CatalogEntry("spotify", "Spotify", "lever", "spotify", ("remote", "intern", "tech")),
    CatalogEntry("palantir", "Palantir", "lever", "palantir", ("intern", "tech", "data")),
)

SPECIAL_SOURCES = ("remotive",)  # feed remote; diaktifkan lewat `sumber tambah remotive`


def select(keys: list[str]) -> list[CatalogEntry]:
    """Pilih entri berdasarkan id perusahaan, tag, atau 'semua'."""
    wanted = {k.strip().lower() for k in keys if k.strip()}
    if "semua" in wanted:
        return list(CATALOG)
    return [e for e in CATALOG if e.id in wanted or wanted & set(e.tags)]
