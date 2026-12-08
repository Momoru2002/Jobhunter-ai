from __future__ import annotations

import asyncio

import httpx
import pytest

from jobhunter.adapters.connectors.greenhouse import GreenhouseConnector
from jobhunter.core.domain.models import VerificationStatus, WorkArrangement
from jobhunter.core.ports.connector import ConnectorError, SearchQuery
from jobhunter.core.services.search import run_search, verify_jobs
from tests.conftest import public_resolver


async def _no_sleep(_):  # test tidak boleh menunggu
    return None


def _conn(handler, boards=("acme",), **kw):
    return GreenhouseConnector(boards=list(boards), transport=httpx.MockTransport(handler),
                               sleep=_no_sleep, **kw)


def _collect(conn, query):
    async def go():
        return [x async for x in conn.discover(query)]
    return asyncio.run(go())


def test_discover_and_normalize(greenhouse_payload):
    conn = _conn(lambda req: httpx.Response(200, json=greenhouse_payload))
    raws = _collect(conn, SearchQuery(keywords="python"))
    assert len(raws) == 1  # filter kata kunci lokal
    job = conn.normalize(raws[0])
    assert job.title == "Junior Python Developer"
    assert job.work_arrangement == WorkArrangement.REMOTE
    assert job.source == "greenhouse:acme"
    assert {"python", "sql", "docker"} <= set(job.required_skills)
    assert set(job.preferred_skills) == {"kubernetes", "aws"}
    assert job.verification_status == VerificationStatus.SOURCE_CONFIRMED
    assert "<" not in job.description


def test_limit_respected(greenhouse_payload):
    conn = _conn(lambda req: httpx.Response(200, json=greenhouse_payload))
    assert len(_collect(conn, SearchQuery(limit=1))) == 1


def test_retry_on_429_then_success(greenhouse_payload):
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        return httpx.Response(429) if calls["n"] < 3 else httpx.Response(200, json=greenhouse_payload)

    assert len(_collect(_conn(handler), SearchQuery())) == 2
    assert calls["n"] == 3


def test_gives_up_after_retries_and_reports_error():
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        return httpx.Response(503)

    raws = _collect(_conn(handler, max_retries=2), SearchQuery())
    assert calls["n"] == 3
    assert raws and "_error" in raws[0]


def test_unknown_board_404_reported_not_crash():
    raws = _collect(_conn(lambda r: httpx.Response(404)), SearchQuery())
    assert "_error" in raws[0] and "tidak ditemukan" in raws[0]["_error"]


def test_invalid_json_is_connector_error():
    raws = _collect(_conn(lambda r: httpx.Response(200, text="<html>")), SearchQuery())
    assert "_error" in raws[0]


def test_no_boards_configured_gives_helpful_error():
    with pytest.raises(ConnectorError, match="board"):
        _collect(GreenhouseConnector(boards=[]), SearchQuery())


def test_one_bad_board_does_not_block_others(greenhouse_payload):
    def handler(req):
        return (httpx.Response(404) if "bad" in str(req.url)
                else httpx.Response(200, json=greenhouse_payload))

    raws = _collect(_conn(handler, boards=("bad", "good")), SearchQuery())
    assert sum("_error" in r for r in raws) == 1 and sum("id" in r for r in raws) == 2


def test_connector_never_declares_auto_submit():
    assert GreenhouseConnector().capabilities().auto_submit is False


def test_run_search_stores_and_dedups_on_rerun(store, greenhouse_payload):
    conn = _conn(lambda req: httpx.Response(200, json=greenhouse_payload))
    first = run_search([conn], SearchQuery(), store)
    assert (first.discovered, first.new, first.updated) == (2, 2, 0)
    second = run_search([conn], SearchQuery(), store)
    assert (second.new, second.updated) == (0, 2)
    assert len(store.list_jobs()) == 2


def test_run_search_collects_errors_without_raising(store):
    summary = run_search([_conn(lambda r: httpx.Response(500), max_retries=0)], SearchQuery(), store)
    assert summary.errors and summary.discovered == 0


def test_cross_source_duplicate_is_grouped(store, job):
    store.upsert_job(job)
    other = job.model_copy(update={"source": "jsonfeed", "external_id": "77"})
    store.upsert_job(other)
    assert len(store.list_jobs(hide_duplicates=False)) == 2
    assert len(store.list_jobs(hide_duplicates=True)) == 1


def test_verify_jobs_records_evidence(store, job):
    ref, _ = store.upsert_job(job)
    transport = httpx.MockTransport(lambda r: httpx.Response(200, text="Apply here"))
    out = verify_jobs([ref], store, transport=transport, delay=0, resolver=public_resolver)
    assert out[0][1].startswith("source_confirmed") or out[0][1].startswith("url_alive")
    _, saved = store.get_job(ref)
    assert saved.verification_evidence["http_status"] == 200 and saved.last_checked_at


def test_verify_jobs_detects_closed_page(store, job):
    ref, _ = store.upsert_job(job)
    transport = httpx.MockTransport(lambda r: httpx.Response(200, text="This job is closed"))
    verify_jobs([ref], store, transport=transport, delay=0, resolver=public_resolver)
    assert store.get_job(ref)[1].status.value == "expired"
