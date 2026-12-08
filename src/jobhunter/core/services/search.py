"""Pencarian lintas connector, verifikasi URL, dan matching."""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass, field

import httpx

from jobhunter.core.domain.models import JobListing, MatchResult, WorkArrangement
from jobhunter.core.domain.scoring import score_job
from jobhunter.core.domain.verification import apply_blocked_url, apply_url_check
from jobhunter.core.ports.connector import ConnectorError, JobSourceConnector, SearchQuery
from jobhunter.core.services.store import Store
from jobhunter.infra.security.safe_http import (
    FetchError,
    FetchPolicy,
    Resolver,
    SafeFetcher,
    UrlPolicyError,
)

log = logging.getLogger("jobhunter.search")
VERIFY_MAX_BYTES = 200_000


@dataclass
class SearchSummary:
    discovered: int = 0
    new: int = 0
    updated: int = 0
    errors: list[str] = field(default_factory=list)
    refs: list[str] = field(default_factory=list)


async def _run_connector(conn: JobSourceConnector, query: SearchQuery, store: Store,
                         summary: SearchSummary) -> None:
    try:
        async for raw in conn.discover(query):
            if "_error" in raw:
                summary.errors.append(f"{conn.name}/{raw.get('_board', '')}: {raw['_error']}")
                continue
            summary.discovered += 1
            try:
                listing = conn.normalize(raw)
            except Exception as exc:  # satu data rusak tidak boleh menggagalkan seluruh pencarian
                summary.errors.append(f"{conn.name}: data tidak valid ({exc})")
                continue
            ref, is_new = store.upsert_job(listing)
            summary.refs.append(ref)
            summary.new += is_new
            summary.updated += not is_new
    except ConnectorError as exc:
        summary.errors.append(f"{conn.name}: {exc}")
    except Exception as exc:  # error plugin dibatasi di boundary
        log.exception("connector gagal", extra={"connector": conn.name})
        summary.errors.append(f"{conn.name}: kesalahan tak terduga ({exc})")


def run_search(connectors: list[JobSourceConnector], query: SearchQuery, store: Store) -> SearchSummary:
    summary = SearchSummary()

    async def _all():
        await asyncio.gather(*(_run_connector(c, query, store, summary) for c in connectors))

    asyncio.run(_all())
    return summary


async def _verify_one(fetcher: SafeFetcher, store: Store, ref: str) -> tuple[str, str]:
    _, job = store.get_job(ref)
    if not job.application_url:
        return ref, "tidak ada URL"
    try:
        resp = await fetcher.fetch(job.application_url)
        checked = apply_url_check(job, resp.status_code, resp.text)
    except UrlPolicyError as exc:
        store.update_job_listing(ref, apply_blocked_url(job, str(exc)))
        return ref, f"diblokir: {exc}"
    except FetchError as exc:
        checked = apply_url_check(job, None, error=str(exc))
    store.update_job_listing(ref, checked)
    return ref, f"{checked.verification_status.value}/{checked.status.value}"


def verify_jobs(refs: list[str], store: Store, transport: httpx.AsyncBaseTransport | None = None,
                timeout: float = 15.0, delay: float = 0.5,
                resolver: Resolver | None = None) -> list[tuple[str, str]]:
    """Verifikasi URL lowongan lewat SafeFetcher yang sama dengan capture (anti-SSRF, batas byte)."""
    async def _go():
        out = []
        policy = FetchPolicy(max_bytes=VERIFY_MAX_BYTES, timeout=timeout,
                             user_agent="jobhunter-ai/0.5 (verifikasi tautan lowongan)")
        async with SafeFetcher(policy, resolver=resolver, transport=transport) as fetcher:
            for i, ref in enumerate(refs):
                if i:
                    await asyncio.sleep(delay)
                out.append(await _verify_one(fetcher, store, ref))
        return out

    return asyncio.run(_go())


def match_jobs(store: Store, refs: list[str] | None = None,
               weights: dict[str, float] | None = None) -> list[tuple[str, MatchResult]]:
    profile_id, profile = store.get_profile()
    results = []
    targets = refs or store.list_job_refs()
    for ref in targets:
        _, job = store.get_job(ref)
        result = score_job(job, profile, weights, job_ref=ref)
        store.save_match(ref, profile_id, result)
        results.append((ref, result))
    return sorted(results, key=lambda x: x[1].total, reverse=True)


INTERN_RE = re.compile(r"\b(intern|interns|internship|magang|trainee|apprentice)\b", re.I)


def is_intern(job: JobListing) -> bool:
    """Magang terdeteksi dari judul/tipe kerja saja; lowongan yang tidak menyebutnya bisa terlewat."""
    return bool(INTERN_RE.search(f"{job.title} {job.employment_type}"))


def rank_refs(store: Store, refs: list[str], weights: dict[str, float] | None = None, *,
              remote: bool = False, internship: bool = False,
              country: str = "") -> list[tuple[str, MatchResult, JobListing]]:
    """Cocokkan lalu saring (buang kedaluwarsa/rusak, filter remote/magang/negara), urut skor."""
    rows = []
    for ref, m in match_jobs(store, refs, weights) if refs else []:
        _, job = store.get_job(ref)
        if (job.status.value in ("expired", "removed")
                or job.verification_status.value in ("expired", "broken")):
            continue
        if remote and job.work_arrangement != WorkArrangement.REMOTE:
            continue
        if internship and not is_intern(job):
            continue
        if country and country.lower() not in f"{job.location} {job.country}".lower():
            continue
        rows.append((ref, m, job))
    return rows
