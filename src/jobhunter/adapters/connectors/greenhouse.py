"""Connector Greenhouse Job Board API (publik, tanpa autentikasi untuk GET).

Dokumentasi resmi: https://developers.greenhouse.io/job-board.html
Endpoint: GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true

Catatan: API ini per-perusahaan (board token), bukan pencarian global. Pengguna menyediakan daftar
board token perusahaan yang ingin dipantau. Filter kata kunci dilakukan lokal.
Ketentuan penggunaan sumber tetap harus dibaca pengguna sebelum dipakai.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from datetime import datetime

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

log = logging.getLogger("jobhunter.connectors.greenhouse")

BASE_URL = "https://boards-api.greenhouse.io/v1/boards"
RETRY_STATUS = {429, 500, 502, 503, 504}


class GreenhouseConnector(JobSourceConnector):
    name = "greenhouse"

    def __init__(
        self,
        boards: list[str] | None = None,
        timeout: float = 15.0,
        max_retries: int = 3,
        min_interval: float = 1.0,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep=asyncio.sleep,
    ) -> None:
        self.boards = [b.strip() for b in (boards or []) if b.strip()]
        self.timeout = timeout
        self.max_retries = max_retries
        self.min_interval = min_interval
        self._transport = transport
        self._sleep = sleep

    def capabilities(self) -> Capabilities:
        return Capabilities(access_method="public_api", supports_status_check=True, auto_submit=False)

    async def _get_json(self, client: httpx.AsyncClient, url: str) -> dict:
        last: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = await client.get(url, params={"content": "true"})
            except httpx.HTTPError as exc:
                last = exc
            else:
                if resp.status_code == 404:
                    raise ConnectorError(f"Board tidak ditemukan: {url}")
                if resp.status_code not in RETRY_STATUS:
                    if resp.status_code >= 400:
                        raise ConnectorError(f"Greenhouse membalas HTTP {resp.status_code} untuk {url}")
                    try:
                        return resp.json()
                    except ValueError as exc:
                        raise ConnectorError(f"Respons bukan JSON valid dari {url}") from exc
                last = ConnectorError(f"HTTP {resp.status_code}")
                retry_after = resp.headers.get("Retry-After")
                if retry_after and retry_after.isdigit():
                    await self._sleep(min(int(retry_after), 30))
                    continue
            if attempt < self.max_retries:
                await self._sleep(min(2 ** attempt, 20))
        raise ConnectorError(f"Gagal mengambil {url} setelah {self.max_retries + 1} percobaan: {last}")

    async def discover(self, query: SearchQuery) -> AsyncIterator[dict]:
        if not self.boards:
            raise ConnectorError(
                "Belum ada board Greenhouse. Tambahkan dengan: jobhunter plugin set-boards <token-perusahaan>"
            )
        kw = [w for w in query.keywords.lower().split() if w]
        count = 0
        headers = {"User-Agent": "jobhunter-ai/0.1 (personal job search)"}
        async with httpx.AsyncClient(timeout=self.timeout, transport=self._transport,
                                     headers=headers) as client:
            for i, board in enumerate(self.boards):
                if i:
                    await self._sleep(self.min_interval)  # rate limit sopan antar board
                try:
                    data = await self._get_json(client, f"{BASE_URL}/{board}/jobs")
                except ConnectorError as exc:
                    log.warning("board dilewati", extra={"board": board, "error": str(exc)})
                    yield {"_error": str(exc), "_board": board}
                    continue
                for job in data.get("jobs", []):
                    haystack = f"{job.get('title', '')} {job.get('location', {}).get('name', '')}".lower()
                    if kw and not all(w in haystack for w in kw):
                        continue
                    job["_board"] = board
                    yield job
                    count += 1
                    if count >= query.limit:
                        return

    def normalize(self, raw: dict) -> JobListing:
        board = raw.get("_board", "")
        description = strip_html(raw.get("content", ""))
        required, preferred = skills_from_description(description)
        location = (raw.get("location") or {}).get("name", "")
        low_loc = location.lower()
        arrangement = (WorkArrangement.REMOTE if "remote" in low_loc
                       else WorkArrangement.HYBRID if "hybrid" in low_loc
                       else WorkArrangement.UNKNOWN)
        updated = raw.get("updated_at")
        published = None
        if updated:
            try:
                published = datetime.fromisoformat(updated.replace("Z", "+00:00"))
            except ValueError:
                published = None
        url = raw.get("absolute_url", "")
        return JobListing(
            source=f"greenhouse:{board}",
            external_id=str(raw["id"]),
            title=raw.get("title", ""),
            company_name=raw.get("company_name") or board,
            description=description,
            application_url=url,
            canonical_url=url,
            required_skills=required,
            preferred_skills=preferred,
            work_arrangement=arrangement,
            location=location,
            published_at=published,  # catatan: ini updated_at; Greenhouse tidak memberi tanggal terbit
            status=JobStatus.ACTIVE,
            # Sumber resmi mencantumkan lowongan ini sebagai terbuka saat pengambilan.
            verification_status=VerificationStatus.SOURCE_CONFIRMED,
            verification_evidence={"via": "greenhouse_job_board_api", "board": board},
        )
