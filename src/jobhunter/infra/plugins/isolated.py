"""Connector plugin yang berjalan di SUBPROSES terisolasi (M8).

Yang dipaksakan (selalu, POSIX):
  - proses terpisah: ``python -I`` (abaikan PYTHON*/site pengguna), sesi baru, grup proses dibunuh bersama;
  - env bersih: hanya PATH/HOME/TMPDIR/LANG + rahasia yang DIDEKLARASIKAN di manifest
    (dan disetujui pengguna);
  - cwd = folder sementara; plugin dijalankan dari SALINAN yang checksum-nya diverifikasi (tanpa TOCTOU);
  - RLIMIT_AS/CPU/NOFILE/FSIZE/CORE, timeout dinding, batas baris/total byte/jumlah item;
  - protokol JSON-lines dengan validasi skema; hasil plugin = data tidak tepercaya
    (disanitasi di ``normalize``).

Yang dipaksakan HANYA bila sandbox OS terbukti tersedia (lihat sandbox.py): jaringan terputus untuk
plugin yang tidak mendeklarasikan jaringan; filesystem minimal (bubblewrap). Tanpa itu, plugin tetap
berjalan sebagai pengguna Anda dan dapat membaca file Anda — itu batas kepercayaan, bukan kontrol keamanan.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from collections.abc import AsyncIterator, Iterator
from dataclasses import asdict, dataclass
from pathlib import Path

from jobhunter.core.domain.models import JobListing, VerificationStatus, utcnow
from jobhunter.core.ports.connector import Capabilities, ConnectorError, JobSourceConnector, SearchQuery
from jobhunter.infra.plugins import protocol
from jobhunter.infra.plugins.loader import PluginError
from jobhunter.infra.plugins.manifest import ManifestError, PluginManifest, directory_checksum, load_manifest
from jobhunter.infra.plugins.sandbox import SandboxStatus, detect_sandbox, python_ro_paths, wrap_command

log = logging.getLogger("jobhunter.plugins.isolated")

RUNNER = Path(__file__).with_name("_runner.py")
_SECRET_NAME = re.compile(r"^[A-Z_][A-Z0-9_]{0,63}$")
_FORBIDDEN_ENV = {"PATH", "HOME", "TMPDIR", "LANG"}
MAX_DESCRIPTION = 100_000
MAX_URL = 2048


class PluginIsolationError(ConnectorError, PluginError):
    """Kegagalan plugin terisolasi; aman ditampilkan ke pengguna."""


@dataclass(frozen=True)
class Limits:
    wall_seconds: float = 60.0
    cpu_seconds: int = 30
    address_space_mb: int = 2048
    nofile: int = 128
    fsize_mb: int = 16
    max_line_bytes: int = 1024 * 1024
    max_total_bytes: int = 32 * 1024 * 1024
    max_items: int = 1000


def _clean_env(manifest: PluginManifest, workdir: Path) -> dict[str, str]:
    env = {"PATH": "/usr/bin:/bin", "HOME": str(workdir), "TMPDIR": str(workdir), "LANG": "C.UTF-8"}
    for name in manifest.permissions.secrets:
        ok = (
            _SECRET_NAME.match(name) and name not in _FORBIDDEN_ENV and not name.startswith(("LD_", "PYTHON"))
        )
        if ok and name in os.environ:
            env[name] = os.environ[name]
    return env


def _tail(path: Path, n: int = 400) -> str:
    try:
        data = path.read_bytes()[-n:].decode("utf-8", "replace")
    except OSError:
        return ""
    return "".join(c if c.isprintable() or c in "\n\t" else "?" for c in data).strip()


class _Session:
    """Satu eksekusi plugin. Iterator event tervalidasi; ``kill()`` aman dipanggil dari thread mana pun."""

    def __init__(
        self,
        manifest: PluginManifest,
        src: Path,
        expected: str,
        request: dict,
        limits: Limits,
        sandbox: SandboxStatus,
    ) -> None:
        self.manifest, self.src, self.expected = manifest, src, expected
        self.request, self.limits, self.sandbox = request, limits, sandbox
        self._proc: subprocess.Popen | None = None
        self._timed_out = False
        self._lock = threading.Lock()

    def kill(self) -> None:
        with self._lock:
            p = self._proc
        if p is not None and p.poll() is None:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass

    def events(self) -> Iterator[protocol.Event]:
        lim, name = self.limits, self.manifest.id
        tmp = Path(tempfile.mkdtemp(prefix="jobhunter-plugin-"))
        timer: threading.Timer | None = None
        proc: subprocess.Popen | None = None
        try:
            plugin_copy, work = tmp / "plugin", tmp / "work"
            work.mkdir()
            shutil.copytree(self.src, plugin_copy, ignore=shutil.ignore_patterns("__pycache__", ".git"))
            if directory_checksum(plugin_copy) != self.expected:
                raise PluginIsolationError(
                    f"Isi plugin '{name}' berubah sejak disetujui. Tinjau ulang dan setujui lagi."
                )
            errlog = tmp / "stderr.log"
            network = bool(self.manifest.permissions.network)
            argv = wrap_command(
                self.sandbox,
                [sys.executable, "-I", str(RUNNER)],
                network=network,
                ro_paths=python_ro_paths([str(plugin_copy), str(RUNNER.parent)]),
                rw_paths=[str(work)],
            )
            req = {
                **self.request,
                "v": protocol.PROTOCOL_VERSION,
                "plugin_dir": str(plugin_copy),
                "plugin_id": name,
                "expected_checksum": self.expected,
                "limits": asdict(lim),
            }
            with errlog.open("wb") as errf:
                proc = subprocess.Popen(  # noqa: S603 - argv disusun sendiri, tanpa shell
                    argv,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=errf,
                    cwd=work,
                    env=_clean_env(self.manifest, work),
                    start_new_session=True,
                    close_fds=True,
                )
            with self._lock:
                self._proc = proc

            def _on_timeout() -> None:
                self._timed_out = True
                self.kill()

            timer = threading.Timer(lim.wall_seconds, _on_timeout)
            timer.daemon = True
            timer.start()
            try:
                assert proc.stdin is not None
                proc.stdin.write((json.dumps(req) + "\n").encode())
                proc.stdin.close()
            except (BrokenPipeError, OSError):
                pass

            assert proc.stdout is not None
            total = items = 0
            done = False
            while True:
                line = proc.stdout.readline(lim.max_line_bytes + 1)
                if not line:
                    break
                total += len(line)
                if len(line) > lim.max_line_bytes:
                    self.kill()
                    raise PluginIsolationError(
                        f"Plugin '{name}' mengirim baris melebihi batas {lim.max_line_bytes} byte."
                    )
                if total > lim.max_total_bytes:
                    self.kill()
                    raise PluginIsolationError(
                        f"Plugin '{name}' melebihi batas total output {lim.max_total_bytes} byte."
                    )
                try:
                    ev = protocol.parse_event(line)
                except ValueError as exc:
                    self.kill()
                    raise PluginIsolationError(
                        f"Plugin '{name}' melanggar protokol (pesan tidak valid)."
                    ) from exc
                if isinstance(ev, protocol.JobEvent | protocol.SkipEvent):
                    items += 1
                    if items > lim.max_items:
                        self.kill()
                        raise PluginIsolationError(
                            f"Plugin '{name}' melebihi batas jumlah item ({lim.max_items})."
                        )
                if (
                    isinstance(ev, protocol.CapabilitiesEvent)
                    and ev.auto_submit
                    and not (self.manifest.compliance and self.manifest.compliance.auto_submit)
                ):
                    self.kill()
                    raise PluginIsolationError(
                        "Connector mengaktifkan auto_submit tetapi manifest tidak mendeklarasikannya"
                    )
                if isinstance(ev, protocol.ErrorEvent):
                    self.kill()
                    raise PluginIsolationError(f"Plugin '{name}': {ev.message}")
                if isinstance(ev, protocol.DoneEvent):
                    done = True
                    break
                yield ev
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.kill()
            if self._timed_out:
                raise PluginIsolationError(
                    f"Plugin '{name}' melebihi batas waktu {lim.wall_seconds:g} detik."
                )
            if not done:
                extra = _tail(errlog)
                raise PluginIsolationError(
                    f"Plugin '{name}' berhenti tanpa menyelesaikan (kode {proc.returncode})."
                    + (f" Log: {extra}" if extra else "")
                )
        finally:
            if timer is not None:
                timer.cancel()
            self.kill()
            if proc is not None:
                for pipe in (proc.stdout, proc.stdin):
                    try:
                        if pipe:
                            pipe.close()
                    except OSError:
                        pass
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:  # pragma: no cover
                    pass
            shutil.rmtree(tmp, ignore_errors=True)


class IsolatedConnector(JobSourceConnector):
    """Proxy ``JobSourceConnector`` ke plugin yang berjalan di subproses terisolasi."""

    def __init__(
        self,
        path: Path,
        trusted: dict[str, str],
        config: dict | None = None,
        *,
        limits: Limits | None = None,
        sandbox: SandboxStatus | None = None,
    ) -> None:
        if os.name != "posix":
            raise PluginIsolationError(
                "Plugin hanya didukung di POSIX (butuh rlimit/sesi proses); ditolak demi keamanan."
            )
        self.path = Path(path)
        try:
            self.manifest = load_manifest(self.path)
        except ManifestError as exc:
            raise PluginIsolationError(str(exc)) from exc
        if self.manifest.kind != "job_source":
            raise PluginIsolationError(
                f"Plugin kind '{self.manifest.kind}' belum didukung untuk eksekusi terisolasi."
            )
        self.name = self.manifest.id
        approved = trusted.get(self.name)
        if approved is None:
            raise PluginIsolationError(
                f"Plugin '{self.name}' belum disetujui. Tinjau izinnya lalu jalankan: "
                f"jobhunter plugin trust {self.path}"
            )
        self._checksum = directory_checksum(self.path)
        if approved != self._checksum:
            raise PluginIsolationError(
                f"Isi plugin '{self.name}' berubah sejak disetujui. Tinjau ulang dan setujui lagi."
            )
        self._approved = approved
        self.config = dict(config or {})
        self.limits = limits or Limits()
        self.sandbox = sandbox or detect_sandbox()
        self._caps: Capabilities | None = None

    # -- helpers
    def _session(self, op: str, query: SearchQuery | None = None) -> _Session:
        req: dict = {"op": op, "config": self.config}
        if query is not None:
            req["query"] = {
                "keywords": query.keywords,
                "country": query.country,
                "remote_only": query.remote_only,
                "visa_sponsorship": query.visa_sponsorship,
                "limit": query.limit,
                "extra": json.loads(json.dumps(query.extra, default=str)),
            }
        return _Session(self.manifest, self.path, self._approved, req, self.limits, self.sandbox)

    def capabilities(self) -> Capabilities:
        if self._caps is None:
            for ev in self._session("describe").events():
                if isinstance(ev, protocol.CapabilitiesEvent):
                    self._caps = Capabilities(ev.access_method, ev.supports_status_check, ev.auto_submit)
            if self._caps is None:
                raise PluginIsolationError(f"Plugin '{self.name}' tidak melaporkan capabilities.")
        return self._caps

    async def discover(self, query: SearchQuery) -> AsyncIterator[dict]:
        session = self._session("discover", query)
        it = session.events()
        end = object()
        try:
            while True:
                ev = await asyncio.to_thread(next, it, end)
                if ev is end:
                    return
                if isinstance(ev, protocol.JobEvent):
                    yield {"__listing__": ev.listing}
                elif isinstance(ev, protocol.SkipEvent):
                    yield {"_error": ev.reason or "data ditolak plugin", "_board": ""}
        finally:
            session.kill()  # membuka blokir pembacaan bila dibatalkan di tengah jalan
            try:
                await asyncio.to_thread(it.close)
            except ValueError:  # generator masih berjalan di thread; sudah di-kill, akan berhenti sendiri
                pass

    def normalize(self, raw: dict) -> JobListing:
        """Validasi + sanitasi: keluaran plugin tidak pernah dipercaya apa adanya."""
        data = raw.get("__listing__")
        if not isinstance(data, dict):
            raise ConnectorError("data plugin bukan objek lowongan")
        d = dict(data)
        for key in ("application_url", "canonical_url", "company_website"):
            v = d.get(key) or ""
            d[key] = (
                v
                if isinstance(v, str) and v.lower().startswith(("http://", "https://")) and len(v) <= MAX_URL
                else ""
            )
        if isinstance(d.get("description"), str):
            d["description"] = d["description"][:MAX_DESCRIPTION]
        for key, cap in (("title", 300), ("company_name", 300), ("location", 200), ("external_id", 200)):
            if isinstance(d.get(key), str):
                d[key] = d[key][:cap]
        for key in ("required_skills", "preferred_skills"):
            if isinstance(d.get(key), list):
                d[key] = [str(s)[:100] for s in d[key][:50]]
        d.update(
            source=self.name,
            verification_status=VerificationStatus.UNVERIFIED.value,
            verification_evidence={},
            last_checked_at=None,
            freshness_score=None,
            fetched_at=utcnow(),
        )
        return JobListing.model_validate(d)
