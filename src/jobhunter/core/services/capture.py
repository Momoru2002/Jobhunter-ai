"""Menangkap lowongan dari URL yang dibuka PENGGUNA (atau dimasukkan manual).

Bukan crawler: satu URL per perintah, satu permintaan HTTP, tanpa login, tanpa bypass anti-bot.
Bila situs memblokir atau halaman dirender JavaScript, pengguna bisa memasukkan data manual.
"""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import re
import socket
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from jobhunter.core.domain.jsonld import find_job_postings, posting_to_listing
from jobhunter.core.domain.models import (
    JobListing,
    JobStatus,
    VerificationStatus,
    WorkArrangement,
)
from jobhunter.core.domain.normalize import canonical_url, strip_html
from jobhunter.core.domain.skills_vocab import skills_from_description
from jobhunter.core.services.store import Store

MAX_BYTES = 2_000_000
MAX_POSTINGS = 50
_META = r'<meta[^>]+(?:property|name)=["\']{k}["\'][^>]+content=["\']([^"\']*)["\']'
_BLOCKED_HOSTS = ("localhost",)
_BLOCKED_SUFFIXES = (".local", ".internal", ".localhost")


class CaptureError(Exception):
    """Kegagalan yang dapat ditampilkan ke pengguna."""


@dataclass
class Captured:
    ref: str
    is_new: bool
    job: JobListing
    structured: bool  # True bila dari JSON-LD JobPosting (data lengkap), False bila fallback


def validate_url(url: str, resolve: bool = True) -> None:
    """Tolak skema non-http dan alamat lokal/privat (cegah agen menyuruh membaca jaringan internal)."""
    p = urlsplit(url)
    host = (p.hostname or "").lower()
    if p.scheme not in ("http", "https") or not host:
        raise CaptureError("URL harus diawali http:// atau https://")
    if host in _BLOCKED_HOSTS or host.endswith(_BLOCKED_SUFFIXES):
        raise CaptureError("Alamat lokal tidak diizinkan")
    try:
        ips = [ipaddress.ip_address(host)]
    except ValueError:
        ips = []
        if resolve:
            try:
                ips = [ipaddress.ip_address(i[4][0]) for i in socket.getaddrinfo(host, None)]
            except socket.gaierror as exc:
                raise CaptureError(f"Domain tidak ditemukan: {host}") from exc
    for ip in ips:
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                or ip.is_multicast or ip.is_unspecified):
            raise CaptureError("Alamat jaringan privat/lokal tidak diizinkan")


async def _fetch(url: str, transport: httpx.AsyncBaseTransport | None, timeout: float) -> tuple[str, str]:
    headers = {"User-Agent": "jobhunter-ai/0.4 (pengguna membuka URL ini sendiri)",
               "Accept": "text/html,application/xhtml+xml"}
    resolve = transport is None

    async def guard(request: httpx.Request) -> None:
        # Dijalankan SEBELUM tiap permintaan, termasuk tiap hop redirect (permintaan ke alamat
        # privat tidak pernah dikirim). Catatan: DNS-rebinding belum ditangani.
        validate_url(str(request.url), resolve=resolve)

    try:
        async with httpx.AsyncClient(timeout=timeout, transport=transport, headers=headers,
                                     follow_redirects=True, max_redirects=5,
                                     event_hooks={"request": [guard]}) as client:
            resp = await client.get(url)
    except httpx.HTTPError as exc:
        raise CaptureError(f"Tidak dapat membuka halaman: {exc}") from exc
    validate_url(str(resp.url), resolve=transport is None)  # cek ulang setelah redirect
    if resp.status_code >= 400:
        raise CaptureError(
            f"Halaman membalas HTTP {resp.status_code}. Situs ini mungkin memblokir akses otomatis "
            "atau butuh login. Alternatif: jobhunter tambah <url> --judul ... --perusahaan ... "
            "--teks deskripsi.txt")
    return str(resp.url), resp.text[:MAX_BYTES]


def _fallback(html_text: str, url: str, source: str) -> JobListing | None:
    def meta(key: str) -> str:
        m = re.search(_META.format(k=re.escape(key)), html_text, re.I)
        return strip_html(m.group(1)) if m else ""

    t = re.search(r"<title[^>]*>(.*?)</title>", html_text, re.I | re.S)
    title = meta("og:title") or (strip_html(t.group(1)) if t else "")
    if not title:
        return None
    body = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", html_text, flags=re.I | re.S)
    description = strip_html(body)[:20_000] or meta("og:description")
    required, preferred = skills_from_description(description)
    return JobListing(
        source=source, external_id=hashlib.sha1(canonical_url(url).encode()).hexdigest()[:16],
        title=title, company_name=meta("og:site_name") or source.split(":")[-1],
        description=description, application_url=url, canonical_url=canonical_url(url),
        required_skills=required, preferred_skills=preferred, status=JobStatus.ACTIVE,
        verification_status=VerificationStatus.URL_ALIVE,
        verification_evidence={"via": "user_url_fallback", "page": url},
    )


def capture_url(url: str, store: Store, transport: httpx.AsyncBaseTransport | None = None,
                timeout: float = 15.0) -> list[Captured]:
    validate_url(url, resolve=transport is None)
    final_url, text = asyncio.run(_fetch(url, transport, timeout))
    source = f"web:{(urlsplit(final_url).hostname or 'unknown').removeprefix('www.')}"
    postings = find_job_postings(text)[:MAX_POSTINGS]
    listings = [(posting_to_listing(p, final_url, source), True) for p in postings if p.get("title")]
    if not listings:
        fb = _fallback(text, final_url, source)
        if fb is None:
            raise CaptureError(
                "Tidak ada data lowongan di halaman ini. Gunakan input manual (--judul/--perusahaan).")
        listings = [(fb, False)]
    out = []
    for job, structured in listings:
        ref, is_new = store.upsert_job(job)
        out.append(Captured(ref, is_new, job, structured))
    return out


def add_manual(store: Store, *, title: str, company: str, url: str = "", description: str = "",
               location: str = "", employment_type: str = "", remote: bool = False,
               country: str = "") -> Captured:
    """Simpan lowongan yang dimasukkan manual (atau oleh agen yang menemukannya di web)."""
    if url:
        validate_url(url, resolve=False)
    required, preferred = skills_from_description(description)
    key = canonical_url(url) if url else f"{title}|{company}"
    job = JobListing(
        source="manual", external_id=hashlib.sha1(key.encode()).hexdigest()[:16], title=title,
        company_name=company, description=description, application_url=url,
        canonical_url=canonical_url(url) if url else "", required_skills=required,
        preferred_skills=preferred, employment_type=employment_type, location=location, country=country,
        work_arrangement=WorkArrangement.REMOTE if remote else WorkArrangement.UNKNOWN,
        status=JobStatus.ACTIVE, verification_status=VerificationStatus.UNVERIFIED,
        verification_evidence={"via": "manual_entry"},
    )
    ref, is_new = store.upsert_job(job)
    return Captured(ref, is_new, job, structured=False)
