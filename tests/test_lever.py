from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from jobhunter.adapters.connectors.lever import LeverConnector
from jobhunter.core.domain.models import VerificationStatus, WorkArrangement
from jobhunter.core.ports.connector import ConnectorError, SearchQuery
from jobhunter.core.services.search import run_search
from tests.conftest import FIXTURES


@pytest.fixture
def lever_payload():
    return json.loads((FIXTURES / "lever_site.json").read_text(encoding="utf-8"))


async def _no_sleep(_):
    return None


def _conn(handler, sites=("acme",), **kw):
    return LeverConnector(sites=list(sites), transport=httpx.MockTransport(handler), sleep=_no_sleep, **kw)


def _collect(conn, query):
    async def go():
        return [x async for x in conn.discover(query)]

    return asyncio.run(go())


def test_discover_filter_and_normalize(lever_payload):
    conn = _conn(lambda req: httpx.Response(200, json=lever_payload))
    raws = _collect(conn, SearchQuery(keywords="python"))
    assert len(raws) == 1
    job = conn.normalize(raws[0])
    assert job.source == "lever:acme"
    assert job.title == "Backend Python Engineer"
    assert job.work_arrangement == WorkArrangement.REMOTE
    assert job.country == "ID"
    assert job.salary_min == 10_000_000 and job.currency == "IDR"
    assert job.published_at is not None and job.published_at.year == 2025
    assert {"python", "sql", "docker"} <= set(job.required_skills)
    assert job.application_url.endswith("/apply")
    assert job.verification_status == VerificationStatus.SOURCE_CONFIRMED
    assert "<" not in job.description


def test_limit_and_missing_optional_fields(lever_payload):
    conn = _conn(lambda req: httpx.Response(200, json=lever_payload))
    raws = _collect(conn, SearchQuery(limit=2))
    assert len(raws) == 2
    job = conn.normalize(raws[1])  # tanpa salary/workplaceType/createdAt
    assert job.work_arrangement == WorkArrangement.UNKNOWN
    assert job.published_at is None and job.salary_min is None
    assert job.application_url == job.canonical_url


def test_no_sites_configured():
    with pytest.raises(ConnectorError):
        _collect(LeverConnector(sites=[]), SearchQuery())


def test_retry_then_success(lever_payload):
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        return httpx.Response(503) if calls["n"] < 3 else httpx.Response(200, json=lever_payload)

    assert len(_collect(_conn(handler), SearchQuery())) == 2
    assert calls["n"] == 3


def test_404_and_bad_json_isolated_per_site(lever_payload):
    def handler(req):
        if "missing" in str(req.url):
            return httpx.Response(404)
        if "broken" in str(req.url):
            return httpx.Response(200, text="bukan json")
        if "dict" in str(req.url):
            return httpx.Response(200, json={"ok": False})
        return httpx.Response(200, json=lever_payload)

    raws = _collect(_conn(handler, sites=("missing", "broken", "dict", "acme")), SearchQuery())
    errors = [r for r in raws if "_error" in r]
    assert len(errors) == 3 and len(raws) - len(errors) == 2


def test_stored_via_run_search(store, lever_payload):
    conn = _conn(lambda req: httpx.Response(200, json=lever_payload))
    summary = run_search([conn], SearchQuery(), store)
    assert summary.new == 2 and not summary.errors
    assert run_search([conn], SearchQuery(), store).new == 0  # idempoten
