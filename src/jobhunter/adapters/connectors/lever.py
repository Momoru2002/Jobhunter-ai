"""Connector Lever Postings API (publik, tanpa autentikasi untuk GET).

Dokumentasi resmi: https://github.com/lever/postings-api
Endpoint: GET https://api.lever.co/v0/postings/{site}?mode=json

Seperti Greenhouse, API ini per-perusahaan (site token). Filter kata kunci dilakukan lokal.
Ketentuan penggunaan sumber tetap harus dibaca pengguna sebelum dipakai.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import httpx

from jobhunter.core.domain.models import (
    JobListing,
    JobStatus,
    VerificationStatus,
    WorkArrangement,
)
from jobhunter.core.domain.normalize import strip_html
from jobhunter.core.domain.skills_vocab import skills_from_description
from jobhunter.core.ports.connector import (
    Capabilities,
    ConnectorError,
    JobSourceConnector,
    SearchQuery,
)

log = logging.getLogger("jobhunter.connectors.lever")

BASE_URL = "https://api.lever.co/v0/postings"
RETRY_STATUS = {429, 500, 502, 503, 504}
_WORKPLACE = {
    "remote": WorkArrangement.REMOTE,
    "hybrid": WorkArrangement.HYBRID,
    "on-site": WorkArrangement.ONSITE,
    "onsite": WorkArrangement.ONSITE,
}


class LeverConnector(JobSourceConnector):
    name = "lever"

    def __init__(
        self,
        sites: list[str] | None = None,
        timeout: float = 15.0,
        max_retries: int = 3,
        min_interval: float = 1.0,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep=asyncio.sleep,
    ) -> None:
        self.sites = [s.strip() for s in (sites or []) if s.strip()]
        self.timeout = timeout
        self.max_retries = max_retries
        self.min_interval = min_interval
        self._transport = transport
        self._sleep = sleep

    def capabilities(self) -> Capabilities:
        return Capabilities(access_method="public_api", supports_status_check=True, auto_submit=False)

    async def _get_json(self, client: httpx.AsyncClient, url: str) -> list:
        last: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = await client.get(url, params={"mode": "json"})
            except httpx.HTTPError as exc:
                last = exc
            else:
                if resp.status_code == 404:
                    raise ConnectorError(f"Site Lever tidak ditemukan: {url}")
                if resp.status_code not in RETRY_STATUS:
                    if resp.status_code >= 400:
                        raise ConnectorError(f"Lever membalas HTTP {resp.status_code} untuk {url}")
                    try:
                        data = resp.json()
                    except ValueError as exc:
                        raise ConnectorError(f"Respons bukan JSON valid dari {url}") from exc
                    if not isinstance(data, list):
                        raise ConnectorError(f"Format respons Lever tidak dikenali dari {url}")
                    return data
                last = ConnectorError(f"HTTP {resp.status_code}")
                retry_after = resp.headers.get("Retry-After")
                if retry_after and retry_after.isdigit():
                    await self._sleep(min(int(retry_after), 30))
                    continue
            if attempt < self.max_retries:
                await self._sleep(min(2**attempt, 20))
        raise ConnectorError(f"Gagal mengambil {url} setelah {self.max_retries + 1} percobaan: {last}")

    async def discover(self, query: SearchQuery) -> AsyncIterator[dict]:
        if not self.sites:
            raise ConnectorError(
                "Belum ada site Lever. Tambahkan dengan: jobhunter plugin set-lever <site-perusahaan>"
            )
        kw = [w for w in query.keywords.lower().split() if w]
        count = 0
        headers = {"User-Agent": "jobhunter-ai/0.2 (personal job search)"}
        async with httpx.AsyncClient(timeout=self.timeout, transport=self._transport,
                                     headers=headers) as client:
            for i, site in enumerate(self.sites):
                if i:
                    await self._sleep(self.min_interval)
                try:
                    postings = await self._get_json(client, f"{BASE_URL}/{site}")
                except ConnectorError as exc:
                    log.warning("site dilewati", extra={"site": site, "error": str(exc)})
                    yield {"_error": str(exc), "_board": site}
                    continue
                for job in postings:
                    if not isinstance(job, dict):
                        continue
                    cats = job.get("categories") or {}
                    haystack = " ".join(
                        str(x) for x in (job.get("text"), cats.get("location"), cats.get("team")) if x
                    ).lower()
                    if kw and not all(w in haystack for w in kw):
                        continue
                    job["_board"] = site
                    yield job
                    count += 1
                    if count >= query.limit:
                        return

    def normalize(self, raw: dict) -> JobListing:
        site = raw.get("_board", "")
        cats = raw.get("categories") or {}
        description = strip_html(raw.get("description") or "") or (raw.get("descriptionPlain") or "")
        for block in raw.get("lists") or []:
            description += "\n" + strip_html(f"{block.get('text', '')} {block.get('content', '')}")
        description = description.strip()
        required, preferred = skills_from_description(description)
        location = cats.get("location") or ""
        arrangement = _WORKPLACE.get(str(raw.get("workplaceType", "")).lower(), WorkArrangement.UNKNOWN)
        if arrangement is WorkArrangement.UNKNOWN and "remote" in location.lower():
            arrangement = WorkArrangement.REMOTE
        published = None
        created = raw.get("createdAt")
        if isinstance(created, int | float):
            try:
                published = datetime.fromtimestamp(created / 1000, tz=UTC)
            except (OverflowError, OSError, ValueError):
                published = None
        salary = raw.get("salaryRange") or {}
        url = raw.get("hostedUrl", "")
        return JobListing(
            source=f"lever:{site}",
            external_id=str(raw["id"]),
            title=raw.get("text", ""),
            company_name=site,
            description=description,
            application_url=raw.get("applyUrl") or url,
            canonical_url=url,
            required_skills=required,
            preferred_skills=preferred,
            employment_type=cats.get("commitment") or "",
            work_arrangement=arrangement,
            location=location,
            country=(raw.get("country") or "").upper(),
            salary_min=salary.get("min"),
            salary_max=salary.get("max"),
            currency=salary.get("currency") or "",
            published_at=published,
            status=JobStatus.ACTIVE,
            verification_status=VerificationStatus.SOURCE_CONFIRMED,
            verification_evidence={"via": "lever_postings_api", "site": site},
        )
