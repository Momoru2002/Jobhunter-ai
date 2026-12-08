from __future__ import annotations

import json

import httpx
import pytest

from jobhunter.core.domain.jsonld import find_job_postings, posting_to_listing
from jobhunter.core.services.capture import CaptureError, add_manual, capture_url, validate_url
from tests.conftest import public_resolver


def _page(*postings, extra=""):
    blocks = "".join(f'<script type="application/ld+json">{json.dumps(p)}</script>' for p in postings)
    return f"<html><head><title>Karier</title>{blocks}{extra}</head><body>x</body></html>"


POSTING = {
    "@context": "https://schema.org", "@type": "JobPosting", "title": "Data Analyst Intern",
    "description": "<p>Kami butuh Python dan SQL.</p>", "datePosted": "2026-11-30",
    "validThrough": "2099-01-01T00:00:00Z", "employmentType": "INTERN",
    "hiringOrganization": {"@type": "Organization", "name": "Contoh Tbk"},
    "jobLocation": {"@type": "Place", "address": {"addressLocality": "Jakarta", "addressCountry": "ID"}},
    "baseSalary": {"currency": "IDR", "value": {"minValue": 3000000, "maxValue": 5000000}},
}


def test_jsonld_parsing_fields():
    posts = find_job_postings(_page(POSTING))
    job = posting_to_listing(posts[0], "https://jobs.example.com/1?utm_source=x", "web:jobs.example.com")
    assert job.title == "Data Analyst Intern" and job.company_name == "Contoh Tbk"
    assert job.employment_type == "intern" and job.country == "ID" and "Jakarta" in job.location
    assert job.salary_min == 3_000_000 and job.currency == "IDR"
    assert {"python", "sql"} <= set(job.required_skills) | set(job.preferred_skills)
    assert job.verification_status.value == "url_alive" and job.status.value == "active"


def test_jsonld_graph_remote_and_expired():
    graph = {"@graph": [{"@type": "WebSite"}, {**POSTING, "jobLocationType": "TELECOMMUTE",
                                                "validThrough": "2020-01-01"}]}
    posts = find_job_postings(_page(graph))
    assert len(posts) == 1
    job = posting_to_listing(posts[0], "https://x.example/1", "web:x.example")
    assert job.work_arrangement.value == "remote"
    assert job.status.value == "expired" and job.verification_status.value == "expired"


def test_invalid_jsonld_is_skipped():
    html = '<script type="application/ld+json">{bukan json</script>'
    assert find_job_postings(html) == []


def _transport(body, status=200):
    return httpx.MockTransport(lambda r: httpx.Response(status, text=body))


def test_capture_structured_and_idempotent(store):
    t = _transport(_page(POSTING))
    res = capture_url("https://jobs.example.com/1", store, transport=t, resolver=public_resolver)
    assert len(res) == 1 and res[0].structured and res[0].is_new
    assert res[0].job.source == "web:jobs.example.com"
    assert not capture_url("https://jobs.example.com/1", store, transport=t, resolver=public_resolver)[0].is_new


def test_capture_listing_page_with_many_postings(store):
    page = _page(POSTING, {**POSTING, "title": "Backend Intern"})
    assert len(capture_url("https://jobs.example.com/", store, transport=_transport(page), resolver=public_resolver)) == 2


def test_capture_fallback_without_jsonld(store):
    page = ('<html><head><title>Magang Python - Foo</title>'
            '<meta property="og:site_name" content="Foo"></head>'
            '<body><script>x=1</script><p>Butuh Python</p></body></html>')
    res = capture_url("https://foo.example/magang", store, transport=_transport(page), resolver=public_resolver)
    assert not res[0].structured and res[0].job.title == "Magang Python - Foo"
    assert res[0].job.company_name == "Foo" and "x=1" not in res[0].job.description


def test_capture_blocked_site_gives_actionable_error(store):
    with pytest.raises(CaptureError, match="--judul"):
        capture_url("https://jobs.example.com/1", store, transport=_transport("no", 403), resolver=public_resolver)


def test_capture_page_without_any_data(store):
    with pytest.raises(CaptureError, match="manual"):
        capture_url("https://jobs.example.com/1", store, transport=_transport("<html></html>"), resolver=public_resolver)


@pytest.mark.parametrize("url", [
    "ftp://x.example/a", "file:///etc/passwd", "http://localhost/x", "http://127.0.0.1/x",
    "http://10.0.0.5/x", "http://192.168.1.1/x", "http://169.254.169.254/latest/meta-data",
    "http://[::1]/x", "http://svc.internal/x", "javascript:alert(1)",
])
def test_validate_url_blocks_local_and_non_http(url):
    with pytest.raises(CaptureError):
        validate_url(url, resolve=False)


def test_redirect_to_private_address_is_rejected(store):
    seen = []

    def handler(req):
        seen.append(req.headers["host"])
        if req.headers["host"] == "jobs.example.com":
            return httpx.Response(302, headers={"Location": "http://127.0.0.1/admin"})
        return httpx.Response(200, text="secret")

    with pytest.raises(CaptureError):
        capture_url("https://jobs.example.com/1", store, transport=httpx.MockTransport(handler),
                    resolver=public_resolver)
    assert seen == ["jobs.example.com"]  # alamat privat tidak pernah diminta


def test_add_manual_dedup_and_validation(store):
    a = add_manual(store, title="Intern", company="Foo", url="https://foo.example/j?utm_source=a",
                   description="Python", remote=True)
    b = add_manual(store, title="Intern", company="Foo", url="https://foo.example/j")
    assert a.ref == b.ref and not b.is_new
    with pytest.raises(CaptureError):
        add_manual(store, title="x", company="y", url="http://localhost/z")
