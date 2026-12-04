"""Pengelolaan sumber lowongan: memilih dari katalog dan mengecek token secara langsung."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

import httpx

from jobhunter.config import Settings
from jobhunter.core.domain.catalog import CATALOG, SPECIAL_SOURCES, CatalogEntry, select

_CONFIG_KEY = {
    "greenhouse": ("greenhouse", "boards"), "lever": ("lever", "sites"),
    "ashby": ("ashby", "boards"), "workable": ("workable", "accounts"),
}
_CHECK_URL = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{t}/jobs",
    "lever": "https://api.lever.co/v0/postings/{t}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{t}",
    "workable": "https://apply.workable.com/api/v1/widget/accounts/{t}",
}


def selected_tokens(settings: Settings, ats: str) -> list[str]:
    section, key = _CONFIG_KEY[ats]
    return list(settings.plugin_config.get(section, {}).get(key, []))


def add_sources(settings: Settings, keys: list[str]) -> tuple[list[CatalogEntry], bool]:
    """Tambahkan entri katalog (dan/atau 'remotive'). Mengembalikan (entri, remotive_aktif)."""
    entries = select([k for k in keys if k.lower() not in SPECIAL_SOURCES])
    for e in entries:
        section, key = _CONFIG_KEY[e.ats]
        tokens = settings.plugin_config.setdefault(section, {}).setdefault(key, [])
        if e.token not in tokens:
            tokens.append(e.token)
    remotive = any(k.lower() in SPECIAL_SOURCES for k in keys)
    if remotive:
        settings.plugin_config.setdefault("remotive", {})["enabled"] = True
    settings.save()
    return entries, remotive


def add_tokens(settings: Settings, ats: str, tokens: list[str]) -> list[str]:
    """Pasang token perusahaan buatan sendiri (di luar katalog) untuk ATS yang didukung."""
    if ats not in _CONFIG_KEY:
        raise ValueError(f"ATS tidak didukung: {ats}. Pilihan: {', '.join(_CONFIG_KEY)}")
    section, key = _CONFIG_KEY[ats]
    current = settings.plugin_config.setdefault(section, {}).setdefault(key, [])
    added = [t for t in (x.strip() for x in tokens) if t and t not in current]
    current.extend(added)
    settings.save()
    return added


def remove_sources(settings: Settings, keys: list[str]) -> list[str]:
    removed = []
    for k in (x.lower() for x in keys):
        if k == "remotive":
            settings.plugin_config.setdefault("remotive", {})["enabled"] = False
            removed.append(k)
            continue
        for e in CATALOG:
            if k in (e.id, e.token):
                section, key = _CONFIG_KEY[e.ats]
                tokens = settings.plugin_config.get(section, {}).get(key, [])
                if e.token in tokens:
                    tokens.remove(e.token)
                    removed.append(e.id)
    settings.save()
    return removed


@dataclass
class CheckResult:
    ats: str
    token: str
    ok: bool
    detail: str


def check_sources(settings: Settings, transport: httpx.AsyncBaseTransport | None = None,
                  delay: float = 0.5) -> list[CheckResult]:
    """Tes langsung setiap token terpilih. Gagal jaringan dilaporkan apa adanya (bukan 'mati')."""

    async def _go() -> list[CheckResult]:
        out: list[CheckResult] = []
        headers = {"User-Agent": "jobhunter-ai/0.3 (personal job search)"}
        async with httpx.AsyncClient(timeout=15, transport=transport, headers=headers) as client:
            first = True
            for ats in _CONFIG_KEY:
                for token in selected_tokens(settings, ats):
                    if not first:
                        await asyncio.sleep(delay)
                    first = False
                    try:
                        resp = await client.get(_CHECK_URL[ats].format(t=token))
                    except httpx.HTTPError as exc:
                        out.append(CheckResult(ats, token, False, f"tidak dapat dihubungi ({exc})"))
                        continue
                    if resp.status_code == 404:
                        out.append(CheckResult(ats, token, False, "tidak ditemukan (token salah/ditutup)"))
                    elif resp.status_code >= 400:
                        out.append(CheckResult(ats, token, False, f"HTTP {resp.status_code}"))
                    else:
                        out.append(CheckResult(ats, token, True, "ok"))
        return out

    return asyncio.run(_go())
