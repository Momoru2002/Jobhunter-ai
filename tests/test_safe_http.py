"""Regresi keamanan jaringan: SSRF, DNS rebinding, redirect, dan batas unduhan (audit P1)."""

from __future__ import annotations

import asyncio
import gzip

import httpx
import pytest

from jobhunter.core.domain.models import JobListing
from jobhunter.core.services.capture import CaptureError, capture_url
from jobhunter.core.services.search import verify_jobs
from jobhunter.infra.security.safe_http import (
    FetchPolicy,
    SafeFetcher,
    UrlPolicyError,
    check_url_syntax,
    is_public_ip,
)

PUBLIC = "93.184.216.34"


def resolver_for(mapping: dict[str, list[str]]):
    calls: list[str] = []

    async def resolve(host: str, port: int) -> list[str]:
        calls.append(host)
        return mapping[host]

    resolve.calls = calls  # type: ignore[attr-defined]
    return resolve


def run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------- sintaks URL
@pytest.mark.parametrize("url", [
    "ftp://x.example/a", "file:///etc/passwd", "javascript:alert(1)", "http://", "gopher://x/",
    "http://user:pass@x.example/", "https://x.example:22/", "http://localhost/x",
    "http://app.localhost/x", "http://svc.internal/x", "http://printer.local/x",
])
def test_syntax_rejects(url):
    with pytest.raises(UrlPolicyError):
        check_url_syntax(url)


@pytest.mark.parametrize("ip", [
    "127.0.0.1", "10.1.2.3", "172.16.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1",
    "0.0.0.0", "224.0.0.1", "240.0.0.1", "::1", "fe80::1", "fc00::1", "fd00:ec2::254", "::",
    "::ffff:127.0.0.1", "::ffff:10.0.0.1", "::ffff:169.254.169.254",
    "64:ff9b::7f00:1", "64:ff9b::a9fe:a9fe",   # NAT64 yang memuat 127.0.0.1 / 169.254.169.254
    "2002:7f00:1::1", "2002:a9fe:a9fe::1",     # 6to4 yang memuat alamat privat
])
def test_non_public_ips_rejected(ip):
    assert not is_public_ip(ip)


@pytest.mark.parametrize("ip", [PUBLIC, "8.8.8.8", "1.1.1.1", "2606:4700:4700::1111"])
def test_public_ips_accepted(ip):
    assert is_public_ip(ip)


# ---------------------------------------------------------------- fetcher
def test_public_url_works_and_connection_is_pinned_to_validated_ip():
    seen = []

    def handler(req: httpx.Request):
        seen.append((req.url.host, req.headers["host"], req.extensions.get("sni_hostname")))
        return httpx.Response(200, text="<html>ok</html>", headers={"content-type": "text/html"})

    f = SafeFetcher(resolver=resolver_for({"jobs.example.com": [PUBLIC]}),
                    transport=httpx.MockTransport(handler))
    res = run(f.fetch("https://jobs.example.com/1"))
    assert res.text == "<html>ok</html>" and res.status_code == 200
    # koneksi dikirim ke IP yang sudah divalidasi; nama host asli hanya di Host/SNI (anti DNS-rebinding)
    assert seen == [(PUBLIC, "jobs.example.com", "jobs.example.com")]


def test_dns_resolving_to_private_is_blocked_before_any_request():
    hits = []
    f = SafeFetcher(resolver=resolver_for({"evil.example": ["10.0.0.5"]}),
                    transport=httpx.MockTransport(lambda r: hits.append(r) or httpx.Response(200)))
    with pytest.raises(UrlPolicyError):
        run(f.fetch("https://evil.example/"))
    assert hits == []


def test_mixed_public_and_private_dns_answers_are_rejected():
    hits = []
    f = SafeFetcher(resolver=resolver_for({"mixed.example": [PUBLIC, "127.0.0.1"]}),
                    transport=httpx.MockTransport(lambda r: hits.append(r) or httpx.Response(200)))
    with pytest.raises(UrlPolicyError):
        run(f.fetch("https://mixed.example/"))
    assert hits == []


def test_dns_rebinding_simulation_second_lookup_is_never_used():
    """Resolver mengembalikan IP publik pada lookup pertama dan privat pada berikutnya. Fetcher harus
    memakai hasil lookup pertama (di-pin) dan tidak pernah melakukan lookup kedua untuk koneksi."""
    answers = iter([[PUBLIC], ["169.254.169.254"], ["169.254.169.254"]])
    calls = []

    async def rebinding(host, port):
        calls.append(host)
        return next(answers)

    targets = []

    def handler(req):
        targets.append(req.url.host)
        return httpx.Response(200, text="ok", headers={"content-type": "text/html"})

    f = SafeFetcher(resolver=rebinding, transport=httpx.MockTransport(handler))
    run(f.fetch("https://rebind.example/"))
    assert targets == [PUBLIC] and calls == ["rebind.example"]


def test_ip_literal_private_blocked_without_dns():
    r = resolver_for({})
    f = SafeFetcher(resolver=r, transport=httpx.MockTransport(lambda q: httpx.Response(200)))
    for url in ("http://127.0.0.1/", "http://[::1]/", "http://169.254.169.254/latest/meta-data",
                "http://[::ffff:10.0.0.1]/", "http://2130706433/", "http://0x7f.0.0.1/"):
        with pytest.raises(UrlPolicyError):
            run(f.fetch(url))
    assert r.calls == []


def test_redirect_to_private_is_blocked_and_never_requested():
    seen = []

    def handler(req):
        seen.append(req.headers["host"])
        return httpx.Response(302, headers={"Location": "http://internal.example/admin"})

    f = SafeFetcher(resolver=resolver_for({"jobs.example.com": [PUBLIC], "internal.example": ["10.0.0.9"]}),
                    transport=httpx.MockTransport(handler))
    with pytest.raises(UrlPolicyError):
        run(f.fetch("https://jobs.example.com/1"))
    assert seen == ["jobs.example.com"]


def test_redirect_to_metadata_ip_literal_blocked():
    f = SafeFetcher(resolver=resolver_for({"jobs.example.com": [PUBLIC]}),
                    transport=httpx.MockTransport(lambda r: httpx.Response(
                        301, headers={"Location": "http://169.254.169.254/latest/meta-data/"})))
    with pytest.raises(UrlPolicyError):
        run(f.fetch("https://jobs.example.com/"))


def test_redirect_chain_followed_relative_and_limited():
    def handler(req):
        if req.url.path == "/a":
            return httpx.Response(302, headers={"Location": "/b"})
        if req.url.path == "/b":
            return httpx.Response(200, text="final", headers={"content-type": "text/plain"})
        return httpx.Response(302, headers={"Location": req.url.path + "x"})

    f = SafeFetcher(resolver=resolver_for({"h.example": [PUBLIC]}), transport=httpx.MockTransport(handler))
    res = run(f.fetch("https://h.example/a"))
    assert res.text == "final" and res.final_url == "https://h.example/b"
    loop = SafeFetcher(FetchPolicy(max_redirects=3), resolver=resolver_for({"h.example": [PUBLIC]}),
                       transport=httpx.MockTransport(handler))
    with pytest.raises(UrlPolicyError, match="redirect"):
        run(loop.fetch("https://h.example/loop"))


# ---------------------------------------------------------------- batas unduhan
class Endless(httpx.AsyncByteStream):
    """Body tak berujung; mencatat berapa byte yang sempat dibaca klien."""

    def __init__(self, chunk=64 * 1024):
        self.chunk, self.sent, self.closed = chunk, 0, False

    async def __aiter__(self):
        while True:
            self.sent += self.chunk
            yield b"a" * self.chunk

    async def aclose(self):
        self.closed = True


def test_body_is_streamed_with_hard_cap_and_closed_early():
    body = Endless()
    f = SafeFetcher(FetchPolicy(max_bytes=100_000), resolver=resolver_for({"big.example": [PUBLIC]}),
                    transport=httpx.MockTransport(lambda r: httpx.Response(
                        200, stream=body, headers={"content-type": "text/html"})))
    res = run(f.fetch("https://big.example/"))
    assert res.truncated and len(res.content) == 100_000
    assert body.sent <= 100_000 + 2 * body.chunk  # berhenti segera setelah batas, tidak menimbun
    assert body.closed


def test_content_length_over_limit_is_not_trusted_but_still_capped():
    f = SafeFetcher(FetchPolicy(max_bytes=10), resolver=resolver_for({"h.example": [PUBLIC]}),
                    transport=httpx.MockTransport(lambda r: httpx.Response(
                        200, content=b"x" * 50, headers={"content-type": "text/html", "content-length": "5"})))
    assert len(run(f.fetch("https://h.example/")).content) == 10


def test_gzip_bomb_is_capped_on_decompressed_size():
    bomb = gzip.compress(b"\0" * 50_000_000)  # ~50 KB terkompresi -> 50 MB
    assert len(bomb) < 200_000
    f = SafeFetcher(FetchPolicy(max_bytes=1_000_000), resolver=resolver_for({"z.example": [PUBLIC]}),
                    transport=httpx.MockTransport(lambda r: httpx.Response(
                        200, stream=httpx.ByteStream(bomb), headers={"content-type": "text/html", "content-encoding": "gzip"})))
    res = run(f.fetch("https://z.example/"))
    assert res.truncated and len(res.content) == 1_000_000


def test_gzip_normal_page_is_decoded():
    f = SafeFetcher(resolver=resolver_for({"z.example": [PUBLIC]}),
                    transport=httpx.MockTransport(lambda r: httpx.Response(
                        200, stream=httpx.ByteStream(gzip.compress(b"<p>halo</p>")),
                        headers={"content-type": "text/html", "content-encoding": "gzip"})))
    assert run(f.fetch("https://z.example/")).text == "<p>halo</p>"


def test_unsupported_content_encoding_and_content_type_rejected():
    f = SafeFetcher(resolver=resolver_for({"z.example": [PUBLIC]}),
                    transport=httpx.MockTransport(lambda r: httpx.Response(
                        200, content=b"x", headers={"content-type": "text/html", "content-encoding": "br"})))
    with pytest.raises(UrlPolicyError, match="encoding"):
        run(f.fetch("https://z.example/"))
    g = SafeFetcher(resolver=resolver_for({"z.example": [PUBLIC]}),
                    transport=httpx.MockTransport(lambda r: httpx.Response(
                        200, content=b"\x00\x01", headers={"content-type": "application/octet-stream"})))
    with pytest.raises(UrlPolicyError, match="content-type"):
        run(g.fetch("https://z.example/"))


# ---------------------------------------------------------------- integrasi capture & verify
def test_capture_url_uses_safe_fetcher_and_blocks_dns_to_private(store):
    def boom(req):  # pragma: no cover - tidak boleh terpanggil
        raise AssertionError("request tidak boleh dikirim")

    with pytest.raises(CaptureError):
        capture_url("https://evil.example/job", store, transport=httpx.MockTransport(boom),
                    resolver=resolver_for({"evil.example": ["192.168.0.10"]}))


def test_capture_url_size_cap_is_enforced_while_streaming(store, monkeypatch):
    import jobhunter.core.services.capture as cap
    monkeypatch.setattr(cap, "MAX_BYTES", 50_000)
    body = Endless()
    with pytest.raises(CaptureError):  # halaman terpotong tak berisi data -> galat biasa, bukan OOM
        capture_url("https://big.example/", store, resolver=resolver_for({"big.example": [PUBLIC]}),
                    transport=httpx.MockTransport(lambda r: httpx.Response(
                        200, stream=body, headers={"content-type": "text/html"})))
    assert body.sent < 50_000 + 3 * body.chunk


def _job(url):
    return JobListing(source="s", external_id="1", title="Dev", company_name="Acme", application_url=url)


def test_verify_jobs_blocks_ssrf_and_does_not_mark_job_broken(store):
    ref, _ = store.upsert_job(_job("http://169.254.169.254/latest/meta-data/"))
    hits = []
    out = verify_jobs([ref], store, transport=httpx.MockTransport(lambda r: hits.append(r) or httpx.Response(200)),
                      delay=0)
    assert hits == []
    assert "diblokir" in out[0][1]
    _, job = store.get_job(ref)
    assert job.verification_evidence["blocked_by_policy"]
    assert job.verification_status.value == "unverified"  # URL berbahaya != lowongan rusak


def test_verify_jobs_rejects_redirect_to_internal(store):
    ref, _ = store.upsert_job(_job("https://jobs.example.com/1"))
    hits = []

    def handler(req):
        hits.append(req.headers["host"])
        return httpx.Response(302, headers={"Location": "http://10.0.0.1/x"})

    verify_jobs([ref], store, transport=httpx.MockTransport(handler), delay=0,
                resolver=resolver_for({"jobs.example.com": [PUBLIC]}))
    assert hits == ["jobs.example.com"]


def test_verify_jobs_still_works_for_public_url(store):
    ref, _ = store.upsert_job(_job("https://jobs.example.com/1"))
    out = verify_jobs([ref], store, delay=0, resolver=resolver_for({"jobs.example.com": [PUBLIC]}),
                      transport=httpx.MockTransport(lambda r: httpx.Response(
                          200, text="<p>Apply now</p>", headers={"content-type": "text/html"})))
    assert out[0][1] == "url_alive/active"
