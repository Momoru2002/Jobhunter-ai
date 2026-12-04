"""Plugin referensi: membaca feed JSON publik berbentuk daftar objek.

Format feed yang diharapkan:
  [{"id": "1", "title": "...", "company": "...", "location": "...", "url": "...", "description": "..."}]

Salin folder ini sebagai titik awal connector Anda sendiri. Wajib:
  1. Turunan JobSourceConnector dengan capabilities(), discover(), normalize().
  2. plugin.toml dengan [compliance] dan [permissions] yang jujur.
  3. Test yang tidak memakai jaringan sungguhan (lihat tests/test_plugins.py).
"""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx

from jobhunter.core.domain.models import JobListing, JobStatus
from jobhunter.core.ports.connector import (
    Capabilities,
    ConnectorError,
    JobSourceConnector,
    SearchQuery,
)


class JsonFeedConnector(JobSourceConnector):
    name = "example-jsonfeed"

    def __init__(self, feed_url: str = "", transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.feed_url = feed_url
        self._transport = transport

    def capabilities(self) -> Capabilities:
        return Capabilities(access_method="public_api")

    async def discover(self, query: SearchQuery) -> AsyncIterator[dict]:
        if not self.feed_url:
            raise ConnectorError("Konfigurasi 'feed_url' belum diisi")
        async with httpx.AsyncClient(timeout=15, transport=self._transport) as client:
            try:
                resp = await client.get(self.feed_url)
                resp.raise_for_status()
                items = resp.json()
            except (httpx.HTTPError, ValueError) as exc:
                raise ConnectorError(f"Gagal membaca feed: {exc}") from exc
        kw = query.keywords.lower().split()
        for item in items[: query.limit]:
            if kw and not all(w in str(item.get("title", "")).lower() for w in kw):
                continue
            yield item

    def normalize(self, raw: dict) -> JobListing:
        return JobListing(
            source=self.name,
            external_id=str(raw["id"]),
            title=raw["title"],
            company_name=raw["company"],
            location=raw.get("location", ""),
            description=raw.get("description", ""),
            application_url=raw.get("url", ""),
            status=JobStatus.UNKNOWN,
        )
