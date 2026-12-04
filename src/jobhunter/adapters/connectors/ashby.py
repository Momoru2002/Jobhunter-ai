"""Connector Ashby Job Board API (publik). Endpoint: GET https://api.ashbyhq.com/posting-api/job-board/{board}.

Per perusahaan (board token = nama di jobs.ashbyhq.com/<board>). Format respons belum diverifikasi
terhadap API produksi; field dibaca defensif.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from datetime import datetime

import httpx

from jobhunter.adapters.connectors._http import get_json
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

log = logging.getLogger("jobhunter.connectors.ashby")
BASE_URL = "https://api.ashbyhq.com/posting-api/job-board"


class AshbyConnector(JobSourceConnector):
    name = "ashby"

    def __init__(self, boards: list[str] | None = None, timeout: float = 15.0, max_retries: int = 3,
                 min_interval: float = 1.0, transport: httpx.AsyncBaseTransport | None = None,
                 sleep=asyncio.sleep) -> None:
        self.boards = [b.strip() for b in (boards or []) if b.strip()]
        self.timeout, self.max_retries, self.min_interval = timeout, max_retries, min_interval
        self._transport, self._sleep = transport, sleep

    def capabilities(self) -> Capabilities:
        return Capabilities(access_method="public_api", supports_status_check=True, auto_submit=False)

    async def discover(self, query: SearchQuery) -> AsyncIterator[dict]:
        if not self.boards:
            raise ConnectorError("Belum ada board Ashby. Tambahkan: jobhunter sumber pasang ashby <board>")
        kw = [w for w in query.keywords.lower().split() if w]
        count = 0
        headers = {"User-Agent": "jobhunter-ai/0.4 (personal job search)"}
        async with httpx.AsyncClient(timeout=self.timeout, transport=self._transport,
                                     headers=headers) as client:
            for i, board in enumerate(self.boards):
                if i:
                    await self._sleep(self.min_interval)
                try:
                    data = await get_json(client, f"{BASE_URL}/{board}", label="Ashby",
                                          max_retries=self.max_retries, sleep=self._sleep,
                                          params={"includeCompensation": "true"})
                except ConnectorError as exc:
                    yield {"_error": str(exc), "_board": board}
                    continue
                jobs = data.get("jobs", []) if isinstance(data, dict) else []
                for job in jobs:
                    if not isinstance(job, dict) or job.get("isListed") is False:
                        continue
                    hay = f"{job.get('title', '')} {job.get('location', '')} {job.get('team', '')}".lower()
                    if kw and not all(w in hay for w in kw):
                        continue
                    job["_board"] = board
                    yield job
                    count += 1
                    if count >= query.limit:
                        return

    def normalize(self, raw: dict) -> JobListing:
        board = raw.get("_board", "")
        description = strip_html(raw.get("descriptionHtml") or raw.get("descriptionPlain") or "")
        required, preferred = skills_from_description(description)
        location = str(raw.get("location") or "")
        remote = bool(raw.get("isRemote")) or "remote" in location.lower()
        published = None
        if raw.get("publishedAt"):
            try:
                published = datetime.fromisoformat(str(raw["publishedAt"]).replace("Z", "+00:00"))
            except ValueError:
                published = None
        url = raw.get("jobUrl", "")
        return JobListing(
            source=f"ashby:{board}", external_id=str(raw.get("id") or url), title=raw.get("title", ""),
            company_name=board, description=description, application_url=raw.get("applyUrl") or url,
            canonical_url=url, required_skills=required, preferred_skills=preferred,
            employment_type=str(raw.get("employmentType") or "").lower(),
            work_arrangement=WorkArrangement.REMOTE if remote else WorkArrangement.UNKNOWN,
            location=location, published_at=published, status=JobStatus.ACTIVE,
            verification_status=VerificationStatus.SOURCE_CONFIRMED,
            verification_evidence={"via": "ashby_job_board_api", "board": board},
        )
