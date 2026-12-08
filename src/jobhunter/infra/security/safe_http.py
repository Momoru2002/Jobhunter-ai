"""Satu-satunya jalur HTTP untuk URL yang berasal dari luar (halaman web, lowongan, plugin).

Dipakai bersama oleh ``capture`` dan ``verify`` supaya tidak ada dua implementasi keamanan yang
berbeda. Jaminan:

* Skema hanya http/https, tanpa kredensial di URL, hanya port yang diizinkan, nama lokal ditolak.
* Semua alamat hasil DNS harus publik (jawaban campuran publik+privat ditolak). Termasuk IPv4-mapped,
  NAT64 (64:ff9b::/96), 6to4 (2002::/16), Teredo, metadata cloud, link-local, CGNAT.
* Anti DNS-rebinding: nama host di-resolve SATU kali per hop, divalidasi, lalu koneksi dibuka ke IP
  yang sama (URL ditulis ulang ke IP; ``Host`` dan SNI/verifikasi sertifikat tetap memakai nama asli).
* Redirect diikuti manual; setiap hop melewati validasi penuh SEBELUM permintaan dikirim.
* Body di-stream dengan batas byte keras pada ukuran TERDEKOMPRESI (bom gzip tidak bisa membengkak),
  ditambah batas waktu total agar server "slow-drip" tidak menahan proses.
"""

from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
import zlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit

import httpx


class FetchError(Exception):
    """Kegagalan jaringan/protokol yang dapat ditampilkan ke pengguna."""


class UrlPolicyError(FetchError):
    """URL/alamat ditolak oleh kebijakan keamanan (bukan masalah jaringan biasa)."""


Resolver = Callable[[str, int], Awaitable[list[str]]]

_BLOCKED_NAMES = ("localhost",)
_BLOCKED_SUFFIXES = (".local", ".internal", ".localhost", ".localdomain", ".home.arpa")
_REDIRECT = {301, 302, 303, 307, 308}
_NUMERIC_HOST = re.compile(r"^[0-9a-fA-FxX.]+$")
DEFAULT_CONTENT_TYPES = (
    "text/html", "application/xhtml+xml", "text/plain", "application/json", "application/ld+json",
    "text/xml", "application/xml",
)


@dataclass(frozen=True)
class FetchPolicy:
    max_bytes: int = 2_000_000
    max_redirects: int = 5
    timeout: float = 15.0          # per operasi jaringan
    total_timeout: float = 30.0    # batas keras seluruh fetch (semua hop + body)
    allowed_ports: tuple[int, ...] = (80, 443)
    allowed_content_types: tuple[str, ...] = DEFAULT_CONTENT_TYPES
    user_agent: str = "jobhunter-ai/0.5 (pengguna membuka URL ini sendiri)"


@dataclass
class FetchResult:
    status_code: int
    final_url: str
    content: bytes
    headers: dict[str, str] = field(default_factory=dict)
    truncated: bool = False

    @property
    def text(self) -> str:
        charset = "utf-8"
        m = re.search(r"charset=([\w-]+)", self.headers.get("content-type", ""), re.I)
        if m:
            charset = m.group(1)
        try:
            return self.content.decode(charset, errors="replace")
        except LookupError:
            return self.content.decode("utf-8", errors="replace")


# ---------------------------------------------------------------- validasi alamat
def _embedded_ipv4(ip: ipaddress.IPv6Address) -> ipaddress.IPv4Address | None:
    if ip.ipv4_mapped:
        return ip.ipv4_mapped
    packed = ip.packed
    if packed[:12] == bytes.fromhex("0064ff9b") + b"\0" * 8:   # NAT64 64:ff9b::/96
        return ipaddress.IPv4Address(packed[12:])
    if packed[:2] == b"\x20\x02":                              # 6to4 2002::/16
        return ipaddress.IPv4Address(packed[2:6])
    return None


def is_public_ip(value: str | ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    try:
        ip = ipaddress.ip_address(value) if isinstance(value, str) else value
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        if ip in ipaddress.ip_network("2001::/32"):            # Teredo: tunnel, tidak dipercaya
            return False
        if ip in ipaddress.ip_network("64:ff9b:1::/48"):        # NAT64 lokal
            return False
        v4 = _embedded_ipv4(ip)
        if v4 is not None:
            return is_public_ip(v4)
    return ip.is_global and not ip.is_multicast


def _numeric_host_to_ip(host: str) -> str | None:
    """Bentuk IP "kreatif" (2130706433, 0x7f.0.0.1, 017700000001) yang dipahami resolver sistem."""
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        pass
    if _NUMERIC_HOST.match(host):
        try:
            return socket.inet_ntoa(socket.inet_aton(host))
        except OSError:
            return None
    return None


@dataclass(frozen=True)
class ParsedUrl:
    scheme: str
    host: str
    port: int
    ip_literal: str | None


def check_url_syntax(url: str, policy: FetchPolicy | None = None) -> ParsedUrl:
    """Validasi sintaks/kebijakan URL tanpa jaringan. Melempar UrlPolicyError bila ditolak."""
    policy = policy or FetchPolicy()
    try:
        p = urlsplit(url)
        port = p.port
    except ValueError as exc:
        raise UrlPolicyError("URL tidak valid") from exc
    host = (p.hostname or "").lower().rstrip(".")
    if p.scheme not in ("http", "https") or not host:
        raise UrlPolicyError("URL harus diawali http:// atau https://")
    if p.username or p.password:
        raise UrlPolicyError("URL berisi kredensial; tidak diizinkan")
    port = port or (443 if p.scheme == "https" else 80)
    if port not in policy.allowed_ports:
        raise UrlPolicyError(f"Port {port} tidak diizinkan")
    if host in _BLOCKED_NAMES or host.endswith(_BLOCKED_SUFFIXES):
        raise UrlPolicyError("Alamat lokal tidak diizinkan")
    literal = _numeric_host_to_ip(host)
    if literal is not None and not is_public_ip(literal):
        raise UrlPolicyError("Alamat jaringan privat/lokal tidak diizinkan")
    return ParsedUrl(p.scheme, host, port, literal)


async def system_resolver(host: str, port: int) -> list[str]:
    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise FetchError(f"Domain tidak ditemukan: {host}") from exc
    return sorted({str(i[4][0]).split("%")[0] for i in infos})


async def resolve_public(parsed: ParsedUrl, resolver: Resolver) -> list[str]:
    """Kembalikan alamat publik untuk host; tolak bila ada satu saja yang tidak publik."""
    if parsed.ip_literal is not None:
        return [parsed.ip_literal]
    ips = await resolver(parsed.host, parsed.port)
    if not ips:
        raise FetchError(f"Domain tidak ditemukan: {parsed.host}")
    bad = [ip for ip in ips if not is_public_ip(ip)]
    if bad:
        raise UrlPolicyError("Alamat jaringan privat/lokal tidak diizinkan (hasil DNS non-publik)")
    return ips


def validate_url_sync(url: str, *, resolve: bool = True, policy: FetchPolicy | None = None) -> None:
    """Pemeriksaan cepat untuk jalur sinkron (CLI/MCP). Fetch sebenarnya tetap melakukan cek penuh."""
    parsed = check_url_syntax(url, policy)
    if resolve and parsed.ip_literal is None:
        try:
            infos = socket.getaddrinfo(parsed.host, parsed.port, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise FetchError(f"Domain tidak ditemukan: {parsed.host}") from exc
        if any(not is_public_ip(str(i[4][0]).split("%")[0]) for i in infos):
            raise UrlPolicyError("Alamat jaringan privat/lokal tidak diizinkan")


# ---------------------------------------------------------------- body terbatas
class _BoundedDecoder:
    """Dekompresi gzip/deflate dengan batas keluaran keras per panggilan (anti bom)."""

    def __init__(self, encoding: str) -> None:
        self.encoding = encoding
        self._d = None
        if encoding == "gzip":
            self._d = zlib.decompressobj(16 + zlib.MAX_WBITS)
        elif encoding == "deflate":
            self._d = zlib.decompressobj(zlib.MAX_WBITS)
        self._first = True

    def feed(self, raw: bytes, room: int) -> bytes:
        if self._d is None:
            return raw[:room]
        out = bytearray()
        data = raw
        while data and len(out) < room:
            try:
                piece = self._d.decompress(data, room - len(out))
            except zlib.error as exc:
                if self.encoding == "deflate" and self._first:  # sebagian server kirim raw deflate
                    self._d = zlib.decompressobj(-zlib.MAX_WBITS)
                    self._first = False
                    continue
                raise FetchError(f"Isi terkompresi rusak: {exc}") from exc
            self._first = False
            out += piece
            if self._d.eof:
                break
            data = self._d.unconsumed_tail
        return bytes(out)


async def _raw_chunks(resp: httpx.Response):
    """Potongan byte mentah (belum didekompresi). Respons yang sudah terbaca penuh (transport uji/
    cache) tetap melewati dekoder berbatas yang sama."""
    if resp.is_stream_consumed:
        yield resp.content
        return
    async for raw in resp.aiter_raw():
        yield raw


def _media_type(headers: httpx.Headers) -> str:
    return headers.get("content-type", "").split(";")[0].strip().lower()


class SafeFetcher:
    def __init__(self, policy: FetchPolicy | None = None, *, resolver: Resolver | None = None,
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.policy = policy or FetchPolicy()
        self.resolver = resolver or system_resolver
        self._transport = transport
        self._client: httpx.AsyncClient | None = None

    def _make_client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=self._transport, timeout=self.policy.timeout, follow_redirects=False,
            headers={"User-Agent": self.policy.user_agent, "Accept-Encoding": "gzip, deflate",
                     "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.1"})

    async def __aenter__(self) -> SafeFetcher:
        self._client = self._make_client()
        return self

    async def __aexit__(self, *exc) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def fetch(self, url: str) -> FetchResult:
        try:
            async with asyncio.timeout(self.policy.total_timeout):
                if self._client is not None:
                    return await self._fetch(self._client, url)
                async with self._make_client() as client:
                    return await self._fetch(client, url)
        except TimeoutError as exc:
            raise FetchError("Waktu pengambilan halaman habis") from exc
        except httpx.HTTPError as exc:
            raise FetchError(f"Tidak dapat membuka halaman: {exc}") from exc

    async def _fetch(self, client: httpx.AsyncClient, url: str) -> FetchResult:
        current = url
        for _ in range(self.policy.max_redirects + 1):
            parsed = check_url_syntax(current, self.policy)
            ips = await resolve_public(parsed, self.resolver)
            ip = ips[0]  # di-pin: koneksi hanya ke alamat yang baru divalidasi
            pinned = httpx.URL(current).copy_with(host=ip)
            default_port = 443 if parsed.scheme == "https" else 80
            host_header = parsed.host if parsed.port == default_port else f"{parsed.host}:{parsed.port}"
            async with client.stream(
                "GET", pinned, headers={"Host": host_header},
                extensions={"sni_hostname": parsed.host},
            ) as resp:
                if resp.status_code in _REDIRECT and resp.headers.get("location"):
                    current = urljoin(current, resp.headers["location"])
                    continue  # body redirect tidak dibaca; hop berikut divalidasi penuh
                return await self._read(resp, current)
        raise UrlPolicyError(f"Terlalu banyak redirect (maks {self.policy.max_redirects})")

    async def _read(self, resp: httpx.Response, final_url: str) -> FetchResult:
        headers = {k.lower(): v for k, v in resp.headers.items()}
        if resp.status_code >= 400:  # isi galat tidak berguna; jangan diunduh
            return FetchResult(resp.status_code, final_url, b"", headers)
        mt = _media_type(resp.headers)
        if mt and mt not in self.policy.allowed_content_types:
            raise UrlPolicyError(f"content-type '{mt}' tidak diizinkan")
        enc = resp.headers.get("content-encoding", "identity").strip().lower() or "identity"
        if enc not in ("identity", "gzip", "deflate"):
            raise UrlPolicyError(f"content-encoding '{enc}' tidak didukung")
        if resp.is_stream_consumed:  # sudah dibaca & didekode httpx (transport uji); jangan dekode ulang
            enc = "identity"
        decoder = _BoundedDecoder(enc)
        limit = self.policy.max_bytes
        buf = bytearray()
        truncated = False
        async for raw in _raw_chunks(resp):
            buf += decoder.feed(raw, limit + 1 - len(buf))
            if len(buf) > limit:
                truncated = True
                break
        return FetchResult(resp.status_code, final_url, bytes(buf[:limit]), headers, truncated)
