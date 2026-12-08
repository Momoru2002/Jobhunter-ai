"""Proses anak: dijalankan sebagai ``python -I _runner.py`` di subproses terisolasi.

Berkas ini hanya memakai stdlib sampai batas sumber daya terpasang. Kode plugin dimuat SETELAH itu.
Stdout asli dipindah ke fd privat untuk protokol; ``print`` plugin diarahkan ke stderr; stdin ditutup.
"""

from __future__ import annotations

import json
import os
import sys


def _apply_limits(lim: dict) -> None:
    import resource

    def cap(which: int, soft: int) -> None:
        _, hard = resource.getrlimit(which)
        if hard != resource.RLIM_INFINITY:
            soft = min(soft, hard)
        resource.setrlimit(which, (soft, hard if hard != resource.RLIM_INFINITY else soft))

    cap(resource.RLIMIT_CORE, 0)
    cap(resource.RLIMIT_AS, int(lim["address_space_mb"]) * 1024 * 1024)
    cap(resource.RLIMIT_CPU, int(lim["cpu_seconds"]))
    cap(resource.RLIMIT_NOFILE, int(lim["nofile"]))
    cap(resource.RLIMIT_FSIZE, int(lim["fsize_mb"]) * 1024 * 1024)


def main() -> int:
    sys.dont_write_bytecode = True
    req = json.loads(sys.stdin.readline(4_000_000))
    proto = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    null = os.open(os.devnull, os.O_RDONLY)
    os.dup2(null, 0)
    sys.stdin = open(os.devnull, encoding="utf-8")  # noqa: SIM115
    _apply_limits(req["limits"])

    def emit(obj: dict) -> None:
        proto.write(json.dumps(obj, ensure_ascii=False, default=str) + "\n")
        proto.flush()

    try:
        import asyncio
        from pathlib import Path

        from jobhunter.core.domain.models import JobListing
        from jobhunter.core.ports.connector import SearchQuery
        from jobhunter.infra.plugins.loader import load_plugin

        loaded = load_plugin(
            Path(req["plugin_dir"]), {req["plugin_id"]: req["expected_checksum"]}, req["config"]
        )
        inst = loaded.instance
        caps = inst.capabilities()
        emit(
            {
                "event": "capabilities",
                "access_method": caps.access_method,
                "supports_status_check": bool(caps.supports_status_check),
                "auto_submit": bool(caps.auto_submit),
            }
        )

        if req["op"] == "discover":
            q = SearchQuery(**req["query"])

            async def run() -> None:
                async for raw in inst.discover(q):
                    try:
                        listing = inst.normalize(raw)
                        if not isinstance(listing, JobListing):
                            raise TypeError("normalize() harus mengembalikan JobListing")
                        emit({"event": "job", "listing": listing.model_dump(mode="json")})
                    except Exception as exc:  # satu data rusak tidak menggagalkan semuanya
                        emit({"event": "skip", "reason": f"{type(exc).__name__}: {exc}"[:500]})

            asyncio.run(run())
        emit({"event": "done"})
        return 0
    except BaseException as exc:  # termasuk MemoryError; lapor lalu keluar
        try:
            emit({"event": "error", "message": f"{type(exc).__name__}: {exc}"[:500]})
        except BaseException:
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
