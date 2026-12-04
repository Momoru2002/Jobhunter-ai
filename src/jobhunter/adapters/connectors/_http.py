"""Helper HTTP bersama untuk connector API publik: retry + backoff, tanpa menelan error."""

from __future__ import annotations

import asyncio

import httpx

from jobhunter.core.ports.connector import ConnectorError

RETRY_STATUS = {429, 500, 502, 503, 504}


async def get_json(client: httpx.AsyncClient, url: str, *, label: str, max_retries: int = 3,
                   sleep=asyncio.sleep, params: dict | None = None):
    last: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            resp = await client.get(url, params=params)
        except httpx.HTTPError as exc:
            last = exc
        else:
            if resp.status_code == 404:
                raise ConnectorError(f"{label} tidak ditemukan: {url}")
            if resp.status_code not in RETRY_STATUS:
                if resp.status_code >= 400:
                    raise ConnectorError(f"{label} membalas HTTP {resp.status_code} untuk {url}")
                try:
                    return resp.json()
                except ValueError as exc:
                    raise ConnectorError(f"Respons bukan JSON valid dari {url}") from exc
            last = ConnectorError(f"HTTP {resp.status_code}")
            ra = resp.headers.get("Retry-After")
            if ra and ra.isdigit():
                await sleep(min(int(ra), 30))
                continue
        if attempt < max_retries:
            await sleep(min(2**attempt, 20))
    raise ConnectorError(f"Gagal mengambil {url} setelah {max_retries + 1} percobaan: {last}")
