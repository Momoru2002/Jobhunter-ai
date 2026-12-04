"""Connector feed lowongan remote Remotive (API publik).

Endpoint: GET https://remotive.com/api/remote-jobs?search=...&limit=...
Ketentuan yang harus dipatuhi (baca di https://remotive.com/api-documentation): tautkan balik ke URL
Remotive pada tiap lowongan, sebutkan Remotive sebagai sumber, dan jangan memanggil API terlalu sering
(data diperbarui beberapa kali sehari). Connector ini hanya melakukan SATU permintaan per pencarian.
"""

from __future__ import annotations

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

log = logging.getLogger("jobhunter.connectors.remotive")

API_URL = "https://remotive.com/api/remote-jobs"
ATTRIBUTION = "Lowongan remote dari Remotive (https://remotive.com)"


class RemotiveConnector(JobSourceConnector):
    name = "remotive"

    def __init__(self, timeout: float = 15.0, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.timeout = timeout
        self._transport = transport

    def capabilities(self) -> Capabilities:
        return Capabilities(access_method="public_api", supports_status_check=False, auto_submit=False)

    async def discover(self, query: SearchQuery) -> AsyncIterator[dict]:
        params: dict[str, str | int] = {"limit": max(1, min(query.limit, 100))}
        if query.keywords.strip():
            params["search"] = query.keywords.strip()
        headers = {"User-Agent": "jobhunter-ai/0.3 (personal job search)"}
        try:
            async with httpx.AsyncClient(timeout=self.timeout, transport=self._transport,
                                         headers=headers) as client:
                resp = await client.get(API_URL, params=params)
        except httpx.HTTPError as exc:
            raise ConnectorError(f"Remotive tidak dapat dihubungi: {exc}") from exc
        if resp.status_code >= 400:
            raise ConnectorError(f"Remotive membalas HTTP {resp.status_code}")
        try:
            jobs = resp.json().get("jobs", [])
        except (ValueError, AttributeError) as exc:
            raise ConnectorError("Respons Remotive bukan JSON valid") from exc
        for job in jobs[: query.limit]:
            if isinstance(job, dict):
                yield job

    def normalize(self, raw: dict) -> JobListing:
        description = strip_html(raw.get("description") or "")
        required, preferred = skills_from_description(description)
        published = None
        if raw.get("publication_date"):
            try:
                published = datetime.fromisoformat(str(raw["publication_date"]).replace("Z", "+00:00"))
            except ValueError:
                published = None
        job_type = str(raw.get("job_type") or "").replace("_", " ")
        url = raw.get("url", "")
        return JobListing(
            source="remotive",
            external_id=str(raw["id"]),
            title=raw.get("title", ""),
            company_name=raw.get("company_name", ""),
            description=description,
            application_url=url,
            canonical_url=url,
            required_skills=required,
            preferred_skills=preferred,
            employment_type=job_type,
            work_arrangement=WorkArrangement.REMOTE,
            location=raw.get("candidate_required_location") or "Worldwide",
            published_at=published,
            status=JobStatus.ACTIVE,
            # Feed tidak menjamin lowongan masih terbuka: biarkan `jobs verify` yang memeriksa.
            verification_status=VerificationStatus.UNVERIFIED,
            verification_evidence={"via": "remotive_api"},
        )
