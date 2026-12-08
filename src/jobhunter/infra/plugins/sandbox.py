"""Deteksi sandbox OS untuk proses plugin — hanya mengklaim yang BENAR-BENAR terbukti saat runtime.

Prinsip:
- Kontrol diklaim aktif hanya setelah *probe* sungguhan lulus di mesin ini (bukan karena binary ada).
- ``unshare``: memotong jaringan (network namespace baru). Tidak mengisolasi filesystem.
- ``bwrap`` (bubblewrap): filesystem minimal (hanya path yang di-bind) + jaringan opsional. Probe memastikan
  berkas kanari di luar bind tidak terbaca DAN interpreter + paket jobhunter tetap berjalan.
- Landlock: belum diimplementasikan (tanpa binding standar di stdlib). Tidak diklaim.
- Tanpa mekanisme yang lulus probe -> ``mechanism == "none"``: isolasi hanya berupa batas proses
  (subproses, env bersih, rlimit, timeout). Itu BATAS KEPERCAYAAN, bukan kontrol keamanan terhadap
  kode yang sengaja berniat jahat (plugin tetap berjalan sebagai pengguna Anda dan bisa membaca file Anda).
"""

from __future__ import annotations

import functools
import os
import shutil
import socket
import subprocess
import sys
import sysconfig
import tempfile
from dataclasses import dataclass
from pathlib import Path

_PROBE_TIMEOUT = 15


@dataclass(frozen=True)
class SandboxStatus:
    mechanism: str  # "none" | "unshare" | "bwrap"
    network_isolation: bool
    filesystem_isolation: bool
    detail: str
    _unshare_args: tuple[str, ...] = ()

    def summary(self) -> str:
        net = "aktif" if self.network_isolation else "TIDAK tersedia"
        fs = "aktif" if self.filesystem_isolation else "TIDAK tersedia"
        return f"mekanisme={self.mechanism}; isolasi jaringan: {net}; isolasi filesystem: {fs}. {self.detail}"


def _system_ro_paths() -> list[str]:
    cands = [
        "/usr",
        "/bin",
        "/sbin",
        "/lib",
        "/lib32",
        "/lib64",
        "/etc/ssl",
        "/etc/ca-certificates",
        "/etc/resolv.conf",
        "/etc/hosts",
        "/etc/nsswitch.conf",
        "/etc/localtime",
        "/etc/ld.so.cache",
    ]
    return [p for p in cands if os.path.exists(p)]


def python_ro_paths(extra: list[str] | None = None) -> list[str]:
    """Path yang perlu terbaca agar interpreter + paket jobhunter jalan di dalam sandbox filesystem."""
    import jobhunter

    paths = {
        sys.prefix,
        sys.base_prefix,
        sys.exec_prefix,
        str(Path(jobhunter.__file__).resolve().parent.parent),
    }
    for key in ("purelib", "platlib", "stdlib", "platstdlib"):
        p = sysconfig.get_paths().get(key)
        if p:
            paths.add(p)
    paths.update(extra or [])
    return sorted(p for p in paths if p and os.path.exists(p))


def bwrap_prefix(*, network: bool, ro_paths: list[str], rw_paths: list[str]) -> list[str]:
    """Susun argumen bubblewrap. Fungsi murni (mudah diuji tanpa bwrap terpasang)."""
    args = [
        "bwrap",
        "--unshare-user",
        "--unshare-pid",
        "--unshare-ipc",
        "--unshare-uts",
        "--die-with-parent",
        "--new-session",
        "--proc",
        "/proc",
        "--dev",
        "/dev",
        "--tmpfs",
        "/tmp",
    ]
    if not network:
        args.append("--unshare-net")
    seen: set[str] = set()
    for p in [*_system_ro_paths(), *ro_paths]:
        if p not in seen:
            seen.add(p)
            args += ["--ro-bind", p, p]
    for p in rw_paths:
        args += ["--bind", p, p]
    return [*args, "--"]


def _run_probe(argv: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=_PROBE_TIMEOUT,
            env=env,
            stdin=subprocess.DEVNULL,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _probe_unshare_net() -> tuple[str, ...] | None:
    """Kembalikan argumen unshare yang terbukti memotong jaringan, atau None."""
    if not shutil.which("unshare"):
        return None
    srv = socket.socket()
    try:
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]
        code = (
            "import socket\n"
            "s=socket.socket(); s.settimeout(2)\n"
            f"try:\n s.connect(('127.0.0.1',{port})); print('connected')\n"
            "except OSError:\n print('blocked')\n"
        )
        for args in (("--user", "--map-current-user", "--net"), ("--user", "--map-root-user", "--net")):
            r = _run_probe(["unshare", *args, "--", sys.executable, "-I", "-c", code])
            if r and r.returncode == 0 and r.stdout.strip() == "blocked":
                return args
        return None
    finally:
        srv.close()


def _probe_bwrap() -> bool:
    """bwrap lulus bila: paket jobhunter bisa diimpor DAN berkas kanari di luar bind tidak terbaca."""
    if not shutil.which("bwrap"):
        return False
    canary_dir = tempfile.mkdtemp(prefix="jh-canary-", dir=str(Path.home()) if Path.home().is_dir() else None)
    try:
        canary = Path(canary_dir) / "kanari.txt"
        canary.write_text("rahasia", encoding="utf-8")
        code = (
            "import jobhunter.core.ports.connector\n"
            f"try:\n open({str(canary)!r}).read(); print('LEAK')\n"
            "except OSError:\n print('OK')\n"
        )
        work = tempfile.mkdtemp(prefix="jh-probe-")
        try:
            argv = [
                *bwrap_prefix(network=False, ro_paths=python_ro_paths(), rw_paths=[work]),
                sys.executable,
                "-I",
                "-c",
                code,
            ]
            r = _run_probe(argv)
            return bool(r and r.returncode == 0 and r.stdout.strip() == "OK")
        finally:
            shutil.rmtree(work, ignore_errors=True)
    finally:
        shutil.rmtree(canary_dir, ignore_errors=True)


@functools.lru_cache(maxsize=1)
def detect_sandbox() -> SandboxStatus:
    if os.name != "posix" or not sys.platform.startswith("linux"):
        return SandboxStatus("none", False, False, "Sandbox OS hanya dideteksi di Linux.")
    if _probe_bwrap():
        return SandboxStatus(
            "bwrap", True, True, "bubblewrap lulus probe (filesystem minimal + jaringan opsional)."
        )
    args = _probe_unshare_net()
    if args:
        return SandboxStatus(
            "unshare",
            True,
            False,
            "unshare memotong jaringan; filesystem TIDAK terisolasi (plugin tetap bisa "
            "membaca file Anda). Pasang 'bubblewrap' untuk isolasi filesystem.",
            _unshare_args=args,
        )
    return SandboxStatus(
        "none",
        False,
        False,
        "Tidak ada sandbox OS yang lulus uji (bubblewrap/unshare). Isolasi = batas proses saja.",
    )


def wrap_command(
    status: SandboxStatus, argv: list[str], *, network: bool, ro_paths: list[str], rw_paths: list[str]
) -> list[str]:
    """Bungkus ``argv`` dengan sandbox yang terbukti tersedia; tanpa kontrol relevan, apa adanya."""
    if status.mechanism == "bwrap":
        return [*bwrap_prefix(network=network, ro_paths=ro_paths, rw_paths=rw_paths), *argv]
    if status.mechanism == "unshare" and not network:
        return ["unshare", *status._unshare_args, "--", *argv]
    return argv
