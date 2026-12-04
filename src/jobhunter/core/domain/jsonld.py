"""Ekstraksi lowongan dari data terstruktur schema.org ``JobPosting`` (JSON-LD) di halaman web.

Banyak halaman karier dan portal menanamkan JSON-LD ini agar muncul di pencarian lowongan.
Fungsi di sini murni (tanpa jaringan): terima HTML, kembalikan JobListing.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Any

from jobhunter.core.domain.models import (
    JobListing,
    JobStatus,
    VerificationStatus,
    WorkArrangement,
    utcnow,
)
from jobhunter.core.domain.normalize import canonical_url, strip_html
from jobhunter.core.domain.skills_vocab import skills_from_description

_LD_RE = re.compile(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.I | re.S)
_NESTED_KEYS = ("@graph", "itemListElement", "mainEntity", "item")


def find_job_postings(html_text: str) -> list[dict]:
    found: list[dict] = []

    def collect(node: Any) -> None:
        if isinstance(node, list):
            for x in node:
                collect(x)
        elif isinstance(node, dict):
            t = node.get("@type")
            types = t if isinstance(t, list) else [t]
            if "JobPosting" in types:
                found.append(node)
            for key in _NESTED_KEYS:
                if key in node:
                    collect(node[key])

    for m in _LD_RE.finditer(html_text or ""):
        try:
            collect(json.loads(m.group(1).strip()))
        except ValueError:
            continue
    return found


def _dt(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        d = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def _name(x: Any) -> str:
    if isinstance(x, dict):
        return str(x.get("name") or "")
    return str(x or "")


def _locations(posting: dict) -> tuple[str, str]:
    parts: list[str] = []
    country = ""
    locs = posting.get("jobLocation") or []
    for loc in locs if isinstance(locs, list) else [locs]:
        addr = (loc or {}).get("address", {}) if isinstance(loc, dict) else {}
        if isinstance(addr, str):
            parts.append(addr)
            continue
        c = _name(addr.get("addressCountry"))
        country = country or c
        bits = [str(addr.get(k) or "") for k in ("addressLocality", "addressRegion")] + [c]
        parts.append(", ".join(b for b in bits if b))
    return "; ".join(p for p in parts if p), country


def _salary(posting: dict) -> tuple[float | None, float | None, str]:
    base = posting.get("baseSalary")
    if not isinstance(base, dict):
        return None, None, ""
    value = base.get("value")
    cur = str(base.get("currency") or "")
    try:
        if isinstance(value, dict):
            lo, hi = value.get("minValue"), value.get("maxValue")
            single = value.get("value")
            return (float(lo) if lo is not None else (float(single) if single is not None else None),
                    float(hi) if hi is not None else None, cur)
        if value is not None:
            return float(value), None, cur
    except (TypeError, ValueError):
        pass
    return None, None, cur


def posting_to_listing(posting: dict, page_url: str, source: str) -> JobListing:
    title = strip_html(str(posting.get("title") or posting.get("name") or ""))
    company = strip_html(_name(posting.get("hiringOrganization")))
    description = strip_html(str(posting.get("description") or ""))
    required, preferred = skills_from_description(description)
    location, country = _locations(posting)
    emp = posting.get("employmentType")
    emp_text = ", ".join(str(e) for e in emp) if isinstance(emp, list) else str(emp or "")
    emp_text = emp_text.replace("_", " ").lower()
    remote = str(posting.get("jobLocationType", "")).upper() == "TELECOMMUTE" or "remote" in (
        f"{title} {location}".lower())
    lo, hi, cur = _salary(posting)
    url = str(posting.get("url") or page_url)
    expires = _dt(posting.get("validThrough"))
    expired = expires is not None and expires < utcnow()
    ident = posting.get("identifier")
    ext = _name(ident.get("value") if isinstance(ident, dict) else ident) or hashlib.sha1(
        f"{canonical_url(url)}|{title}".encode()).hexdigest()[:16]
    return JobListing(
        source=source, external_id=ext, title=title, company_name=company or source.split(":")[-1],
        description=description, application_url=url, canonical_url=canonical_url(url),
        required_skills=required, preferred_skills=preferred, employment_type=emp_text,
        work_arrangement=WorkArrangement.REMOTE if remote else WorkArrangement.UNKNOWN,
        location=location, country=country.upper() if len(country) == 2 else country,
        salary_min=lo, salary_max=hi, currency=cur, published_at=_dt(posting.get("datePosted")),
        expires_at=expires,
        status=JobStatus.EXPIRED if expired else JobStatus.ACTIVE,
        verification_status=VerificationStatus.EXPIRED if expired else VerificationStatus.URL_ALIVE,
        verification_evidence={"via": "user_url_jsonld", "page": page_url,
                               "valid_through": posting.get("validThrough")},
    )
