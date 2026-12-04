from __future__ import annotations

import asyncio

import httpx
import pytest

from jobhunter.adapters.connectors.ashby import AshbyConnector
from jobhunter.adapters.connectors.workable import WorkableConnector
from jobhunter.core.ports.connector import ConnectorError, SearchQuery

ASHBY = {"jobs": [
    {"id": "a1", "title": "Software Engineer Intern", "location": "Remote - Asia", "isRemote": True,
     "isListed": True, "employmentType": "Intern", "publishedAt": "2026-12-01T00:00:00Z",
     "jobUrl": "https://jobs.ashbyhq.com/foo/a1", "applyUrl": "https://jobs.ashbyhq.com/foo/a1/application",
     "descriptionHtml": "<p>Python and Docker</p>"},
    {"id": "a2", "title": "Hidden", "isListed": False},
    {"id": "a3", "title": "Designer", "location": "Berlin", "jobUrl": "https://jobs.ashbyhq.com/foo/a3"},
]}
WORKABLE = {"name": "Bar Inc", "jobs": [
    {"title": "Data Intern", "shortcode": "ABC123", "city": "Jakarta", "country": "Indonesia",
     "telecommuting": False, "url": "https://apply.workable.com/bar/j/ABC123/",
     "description": "<p>SQL and Python</p>", "employment_type": "Internship"},
    {"title": "Chef", "shortcode": "ZZZ", "country": "Italy", "url": "https://apply.workable.com/bar/j/ZZZ/"},
]}


async def _no_sleep(_):
    return None


def _collect(conn, q=None):
    async def go():
        return [x async for x in conn.discover(q or SearchQuery())]

    return asyncio.run(go())


def _t(payload, status=200):
    return httpx.MockTransport(lambda r: httpx.Response(status, json=payload))


def test_ashby_filters_unlisted_and_normalizes():
    c = AshbyConnector(boards=["foo"], transport=_t(ASHBY), sleep=_no_sleep)
    raws = _collect(c)
    assert [r["id"] for r in raws] == ["a1", "a3"]  # a2 tidak dipublikasikan
    job = c.normalize(raws[0])
    assert job.source == "ashby:foo" and job.work_arrangement.value == "remote"
    assert job.employment_type == "intern" and job.published_at is not None
    assert job.application_url.endswith("/application") and "python" in job.required_skills + job.preferred_skills
    assert len(_collect(c, SearchQuery(keywords="intern"))) == 1


def test_workable_normalizes_and_filters():
    c = WorkableConnector(accounts=["bar"], transport=_t(WORKABLE), sleep=_no_sleep)
    raws = _collect(c, SearchQuery(keywords="jakarta"))
    assert len(raws) == 1
    job = c.normalize(raws[0])
    assert job.company_name == "Bar Inc" and job.location == "Jakarta, Indonesia"
    assert job.source == "workable:bar" and job.employment_type == "internship"


@pytest.mark.parametrize("cls,kw", [(AshbyConnector, "boards"), (WorkableConnector, "accounts")])
def test_requires_config_and_isolates_errors(cls, kw):
    with pytest.raises(ConnectorError):
        _collect(cls(**{kw: []}))
    c = cls(**{kw: ["gone"]}, transport=_t({}, 404), sleep=_no_sleep)
    raws = _collect(c)
    assert len(raws) == 1 and "_error" in raws[0]


def test_retry_on_503_then_ok():
    n = {"i": 0}

    def handler(req):
        n["i"] += 1
        return httpx.Response(503) if n["i"] < 3 else httpx.Response(200, json=ASHBY)

    c = AshbyConnector(boards=["foo"], transport=httpx.MockTransport(handler), sleep=_no_sleep)
    assert len(_collect(c)) == 2 and n["i"] == 3
