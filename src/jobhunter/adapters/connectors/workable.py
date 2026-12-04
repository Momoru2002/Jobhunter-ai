"""Connector Workable (widget API publik). Endpoint: GET https://apply.workable.com/api/v1/widget/accounts/{account}.

Account = slug di apply.workable.com/<account>. Format respons belum diverifikasi terhadap API produksi.
"""

from __future__ import annotations

import asyncio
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

BASE_URL = "https://apply.workable.com/api/v1/widget/accounts"


class WorkableConnector(JobSourceConnector):
    name = "workable"

    def __init__(self, accounts: list[str] | None = None, timeout: float = 15.0, max_retries: int = 3,
                 min_interval: float = 1.0, transport: httpx.AsyncBaseTransport | None = None,
                 sleep=asyncio.sleep) -> None:
        self.accounts = [a.strip() for a in (accounts or []) if a.strip()]
        self.timeout, self.max_retries, self.min_interval = timeout, max_retries, min_interval
        self._transport, self._sleep = transport, sleep

    def capabilities(self) -> Capabilities:
        return Capabilities(access_method="public_api", supports_status_check=True, auto_submit=False)

    async def discover(self, query: SearchQuery) -> AsyncIterator[dict]:
        if not self.accounts:
            raise ConnectorError(
                "Belum ada akun Workable. Tambahkan: jobhunter sumber pasang workable <akun>")
        kw = [w for w in query.keywords.lower().split() if w]
        count = 0
        headers = {"User-Agent": "jobhunter-ai/0.4 (personal job search)"}
        async with httpx.AsyncClient(timeout=self.timeout, transport=self._transport,
                                     headers=headers) as client:
            for i, acct in enumerate(self.accounts):
                if i:
                    await self._sleep(self.min_interval)
                try:
                    data = await get_json(client, f"{BASE_URL}/{acct}", label="Workable",
                                          max_retries=self.max_retries, sleep=self._sleep,
                                          params={"details": "true"})
                except ConnectorError as exc:
                    yield {"_error": str(exc), "_board": acct}
                    continue
                for job in (data.get("jobs", []) if isinstance(data, dict) else []):
                    if not isinstance(job, dict):
                        continue
                    hay = f"{job.get('title', '')} {job.get('city', '')} {job.get('country', '')}".lower()
                    if kw and not all(w in hay for w in kw):
                        continue
                    job["_board"], job["_company"] = acct, (data.get("name") or acct)
                    yield job
                    count += 1
                    if count >= query.limit:
                        return

    def normalize(self, raw: dict) -> JobListing:
        acct = raw.get("_board", "")
        description = strip_html(raw.get("description") or "")
        required, preferred = skills_from_description(description)
        location = ", ".join(str(raw[k]) for k in ("city", "state", "country") if raw.get(k))
        published = None
        if raw.get("published_on") or raw.get("created_at"):
            try:
                published = datetime.fromisoformat(str(raw.get("published_on") or raw["created_at"]))
            except ValueError:
                published = None
        url = raw.get("url") or raw.get("shortlink") or ""
        return JobListing(
            source=f"workable:{acct}", external_id=str(raw.get("shortcode") or url),
            title=raw.get("title", ""), company_name=raw.get("_company", acct), description=description,
            application_url=raw.get("application_url") or url, canonical_url=url,
            required_skills=required, preferred_skills=preferred,
            employment_type=str(raw.get("employment_type") or "").lower(),
            work_arrangement=WorkArrangement.REMOTE if raw.get("telecommuting") else WorkArrangement.UNKNOWN,
            location=location, country=str(raw.get("country") or ""), published_at=published,
            status=JobStatus.ACTIVE, verification_status=VerificationStatus.SOURCE_CONFIRMED,
            verification_evidence={"via": "workable_widget_api", "account": acct},
        )
