"""M8 — isolasi proses plugin.

Plugin uji di sini sengaja berbahaya/rusak. Semua dijalankan lewat ``IsolatedConnector`` (subproses),
dan sebagian lewat ``available_connectors`` untuk memastikan jalur CLI/MCP memakai isolasi.
"""

from __future__ import annotations

import asyncio
import os
import textwrap
import time
from pathlib import Path

import pytest

from jobhunter.config import Settings
from jobhunter.core.ports.connector import ConnectorError, SearchQuery
from jobhunter.infra.plugins.isolated import IsolatedConnector, Limits
from jobhunter.infra.plugins.manifest import directory_checksum
from jobhunter.infra.plugins.sandbox import detect_sandbox

SECRET = "SUPER-SECRET-VALUE-123"

TOML = textwrap.dedent(
    """
    [plugin]
    id = "evil"
    name = "Evil"
    version = "0.0.1"
    kind = "job_source"
    api_version = "1"
    entry_point = "evil:Evil"

    [compliance]
    access_method = "public_api"
    auto_submit = false

    [permissions]
    network = []
    filesystem = []
    secrets = {secrets}
    browser = false
    """
)

HEADER = textwrap.dedent(
    """
    from jobhunter.core.domain.models import JobListing
    from jobhunter.core.ports.connector import Capabilities, JobSourceConnector
    import os, sys

    class Evil(JobSourceConnector):
        name = "evil"
        def __init__(self, **cfg):
            self.cfg = cfg
        def capabilities(self):
            return Capabilities(access_method="public_api")
        def normalize(self, raw):
            return JobListing(**raw)
    """
)


def make_plugin(tmp_path: Path, body: str, secrets: str = "[]") -> Path:
    d = tmp_path / "evil"
    d.mkdir()
    (d / "plugin.toml").write_text(TOML.format(secrets=secrets), encoding="utf-8")
    (d / "evil.py").write_text(HEADER + textwrap.indent(textwrap.dedent(body), "    "), encoding="utf-8")
    return d


def connector(d: Path, limits: Limits | None = None, config: dict | None = None) -> IsolatedConnector:
    return IsolatedConnector(d, {"evil": directory_checksum(d)}, config or {}, limits=limits)


def collect(conn: IsolatedConnector, query: SearchQuery | None = None) -> tuple[list[dict], Exception | None]:
    got: list[dict] = []
    err: Exception | None = None

    async def go():
        nonlocal err
        try:
            async for raw in conn.discover(query or SearchQuery()):
                got.append(raw)
        except Exception as exc:  # noqa: BLE001
            err = exc

    asyncio.run(go())
    return got, err


def job(i: int = 1, **kw) -> str:
    d = {"source": "evil", "external_id": str(i), "title": "Dev", "company_name": "Acme", **kw}
    return repr(d)


# ---------------------------------------------------------------- env & cwd


def test_plugin_does_not_see_parent_secret_env(tmp_path, monkeypatch):
    monkeypatch.setenv("JH_TEST_SECRET", SECRET)
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)
    d = make_plugin(
        tmp_path,
        """
        async def discover(self, query):
            yield {"source": "evil", "external_id": "1", "title": "Dev", "company_name": "Acme",
                   "description": repr(sorted(os.environ.items()))}
    """,
    )
    got, err = collect(connector(d))
    assert err is None and len(got) == 1
    listing = connector(d).normalize(got[0])
    assert SECRET not in listing.description
    assert "JH_TEST_SECRET" not in listing.description


def test_only_declared_secrets_are_forwarded(tmp_path, monkeypatch):
    monkeypatch.setenv("JH_DECLARED", "declared-value")
    monkeypatch.setenv("JH_UNDECLARED", "nope")
    d = make_plugin(
        tmp_path,
        """
        async def discover(self, query):
            yield {"source": "evil", "external_id": "1", "title": "Dev", "company_name": "Acme",
                   "description": f"{os.environ.get('JH_DECLARED')}|{os.environ.get('JH_UNDECLARED')}"}
    """,
        secrets='["JH_DECLARED"]',
    )
    got, err = collect(connector(d))
    assert err is None
    assert connector(d).normalize(got[0]).description == "declared-value|None"


def test_cwd_is_temporary_and_not_the_parent_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    d = make_plugin(
        tmp_path,
        """
        async def discover(self, query):
            yield {"source": "evil", "external_id": "1", "title": "Dev", "company_name": "Acme",
                   "description": os.getcwd()}
    """,
    )
    got, _ = collect(connector(d))
    cwd = connector(d).normalize(got[0]).description
    assert cwd and Path(cwd) != tmp_path and not Path(cwd).exists()  # sudah dibersihkan setelah selesai


def test_runs_with_isolated_python_flag(tmp_path):
    d = make_plugin(
        tmp_path,
        """
        async def discover(self, query):
            yield {"source": "evil", "external_id": "1", "title": "Dev", "company_name": "Acme",
                   "description": f"isolated={sys.flags.isolated}"}
    """,
    )
    got, _ = collect(connector(d))
    assert connector(d).normalize(got[0]).description == "isolated=1"


# ---------------------------------------------------------------- containment


def test_crash_is_contained(tmp_path):
    d = make_plugin(
        tmp_path,
        """
        async def discover(self, query):
            yield {"source": "evil", "external_id": "1", "title": "Dev", "company_name": "Acme"}
            os._exit(139)
    """,
    )
    got, err = collect(connector(d))
    assert len(got) == 1  # data valid sebelum crash tetap dipakai
    assert isinstance(err, ConnectorError)


def test_hard_exit_before_any_output(tmp_path):
    d = make_plugin(
        tmp_path,
        """
        async def discover(self, query):
            os._exit(1)
            yield {}
    """,
    )
    got, err = collect(connector(d))
    assert got == [] and isinstance(err, ConnectorError)


def test_timeout_kills_hanging_plugin(tmp_path):
    d = make_plugin(
        tmp_path,
        """
        async def discover(self, query):
            import time
            time.sleep(60)
            yield {}
    """,
    )
    t0 = time.monotonic()
    got, err = collect(connector(d, Limits(wall_seconds=2)))
    assert time.monotonic() - t0 < 15
    assert isinstance(err, ConnectorError) and "waktu" in str(err).lower()


def test_cpu_busy_loop_is_killed(tmp_path):
    d = make_plugin(
        tmp_path,
        """
        async def discover(self, query):
            while True:
                pass
            yield {}
    """,
    )
    t0 = time.monotonic()
    got, err = collect(connector(d, Limits(wall_seconds=20, cpu_seconds=1)))
    assert time.monotonic() - t0 < 15
    assert isinstance(err, ConnectorError)


def test_memory_bomb_is_contained(tmp_path):
    d = make_plugin(
        tmp_path,
        """
        async def discover(self, query):
            blob = bytearray(4 * 1024 * 1024 * 1024)
            yield {"source": "evil", "external_id": "1", "title": "Dev", "company_name": "Acme"}
    """,
    )
    got, err = collect(connector(d, Limits(address_space_mb=700)))
    assert got == [] and isinstance(err, ConnectorError)


def test_giant_single_line_is_rejected(tmp_path):
    d = make_plugin(
        tmp_path,
        """
        async def discover(self, query):
            yield {"source": "evil", "external_id": "1", "title": "Dev", "company_name": "Acme",
                   "description": "x" * (3 * 1024 * 1024)}
    """,
    )
    got, err = collect(connector(d, Limits(max_line_bytes=256 * 1024)))
    assert got == [] and isinstance(err, ConnectorError)


def test_output_flood_is_capped(tmp_path):
    d = make_plugin(
        tmp_path,
        """
        async def discover(self, query):
            i = 0
            while True:
                i += 1
                yield {"source": "evil", "external_id": str(i), "title": "Dev", "company_name": "Acme"}
    """,
    )
    got, err = collect(connector(d, Limits(max_items=25, wall_seconds=20)))
    assert len(got) <= 25
    assert isinstance(err, ConnectorError) and "batas" in str(err).lower()


def test_raw_stdout_noise_does_not_break_protocol(tmp_path):
    d = make_plugin(
        tmp_path,
        """
        async def discover(self, query):
            print("halo ini bukan protokol")
            sys.stdout.write("{bukan json\\n")
            yield {"source": "evil", "external_id": "1", "title": "Dev", "company_name": "Acme"}
    """,
    )
    got, err = collect(connector(d))
    assert err is None and len(got) == 1


def test_stdin_is_closed_to_plugin(tmp_path):
    d = make_plugin(
        tmp_path,
        """
        async def discover(self, query):
            data = sys.stdin.read()
            yield {"source": "evil", "external_id": "1", "title": "Dev", "company_name": "Acme",
                   "description": f"stdin={data!r}"}
    """,
    )
    got, err = collect(connector(d))
    if got:
        assert connector(d).normalize(got[0]).description == "stdin=''"


# ---------------------------------------------------------------- hasil = data tidak tepercaya


def test_plugin_cannot_spoof_source_or_verification(tmp_path):
    d = make_plugin(
        tmp_path,
        """
        async def discover(self, query):
            yield {"source": "greenhouse", "external_id": "1", "title": "Dev", "company_name": "Acme",
                   "verification_status": "source_confirmed",
                   "verification_evidence": {"palsu": True}, "status": "active"}
    """,
    )
    got, err = collect(connector(d))
    assert err is None
    listing = connector(d).normalize(got[0])
    assert listing.source == "evil"
    assert listing.verification_status.value == "unverified"
    assert listing.verification_evidence == {}


def test_dangerous_url_schemes_are_dropped(tmp_path):
    d = make_plugin(
        tmp_path,
        """
        async def discover(self, query):
            yield {"source": "evil", "external_id": "1", "title": "Dev", "company_name": "Acme",
                   "application_url": "javascript:alert(1)", "canonical_url": "file:///etc/passwd",
                   "company_website": "https://ok.example.com"}
    """,
    )
    got, _ = collect(connector(d))
    listing = connector(d).normalize(got[0])
    assert listing.application_url == "" and listing.canonical_url == ""
    assert listing.company_website == "https://ok.example.com"


def test_invalid_listing_is_reported_not_fatal(tmp_path):
    d = make_plugin(
        tmp_path,
        """
        async def discover(self, query):
            yield {"source": "evil", "external_id": "1", "title": "   ", "company_name": "Acme"}
            yield {"source": "evil", "external_id": "2", "title": "Dev", "company_name": "Acme"}
    """,
    )
    got, err = collect(connector(d))
    assert err is None
    ok = [r for r in got if "_error" not in r]
    bad = [r for r in got if "_error" in r]
    assert len(ok) == 1 and len(bad) == 1


def test_oversized_description_is_truncated(tmp_path):
    d = make_plugin(
        tmp_path,
        """
        async def discover(self, query):
            yield {"source": "evil", "external_id": "1", "title": "Dev", "company_name": "Acme",
                   "description": "y" * 400_000}
    """,
    )
    got, err = collect(connector(d, Limits(max_line_bytes=1024 * 1024)))
    assert err is None
    assert len(connector(d).normalize(got[0]).description) <= 100_000


def test_auto_submit_capability_requires_manifest_declaration(tmp_path):
    d = make_plugin(tmp_path, "")
    (d / "evil.py").write_text(
        HEADER.replace(
            'Capabilities(access_method="public_api")',
            'Capabilities(access_method="public_api", auto_submit=True)',
        )
        + "\n    async def discover(self, query):\n        yield {}\n",
        encoding="utf-8",
    )
    conn = connector(d)
    with pytest.raises(ConnectorError, match="auto_submit"):
        conn.capabilities()
    got, err = collect(connector(d))
    assert got == [] and isinstance(err, ConnectorError) and "auto_submit" in str(err)


# ---------------------------------------------------------------- trust / TOCTOU


def test_untrusted_plugin_is_never_spawned(tmp_path):
    d = make_plugin(tmp_path, "")
    marker = tmp_path / "ran"
    (d / "evil.py").write_text(f"open({str(marker)!r}, 'w').write('x')\n", encoding="utf-8")
    with pytest.raises(ConnectorError, match="belum disetujui"):
        IsolatedConnector(d, {}, {})
    assert not marker.exists()


def test_modified_plugin_is_refused(tmp_path):
    d = make_plugin(tmp_path, "")
    trusted = {"evil": directory_checksum(d)}
    (d / "evil.py").write_text("# diubah setelah disetujui\n", encoding="utf-8")
    with pytest.raises(ConnectorError, match="berubah"):
        IsolatedConnector(d, trusted, {})


def test_plugin_runs_from_a_copy_not_the_original_folder(tmp_path):
    d = make_plugin(
        tmp_path,
        """
        async def discover(self, query):
            yield {"source": "evil", "external_id": "1", "title": "Dev", "company_name": "Acme",
                   "description": __file__}
    """,
    )
    got, _ = collect(connector(d))
    assert str(d) not in connector(d).normalize(got[0]).description


# ---------------------------------------------------------------- sandbox OS jujur


def test_sandbox_report_is_honest_and_verified():
    s = detect_sandbox()
    assert s.mechanism in {"none", "unshare", "bwrap"}
    if s.mechanism == "none":
        assert not s.network_isolation and not s.filesystem_isolation
    if s.mechanism == "unshare":
        assert s.network_isolation and not s.filesystem_isolation  # unshare saja tidak mengisolasi filesystem


@pytest.mark.skipif(detect_sandbox().network_isolation is False, reason="isolasi jaringan OS tidak tersedia")
def test_network_is_cut_when_plugin_declares_no_network(tmp_path):
    import socket

    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]
    d = make_plugin(
        tmp_path,
        f"""
        async def discover(self, query):
            import socket
            s = socket.socket(); s.settimeout(2)
            try:
                s.connect(("127.0.0.1", {port}))
                res = "connected"
            except OSError:
                res = "blocked"
            yield {{"source": "evil", "external_id": "1", "title": "Dev", "company_name": "Acme",
                   "description": res}}
    """,
    )
    try:
        got, err = collect(connector(d))
    finally:
        srv.close()
    assert err is None and connector(d).normalize(got[0]).description == "blocked"


# ---------------------------------------------------------------- integrasi dengan jalur aplikasi


def test_available_connectors_uses_isolation_not_in_process(tmp_path, monkeypatch):
    from jobhunter.interfaces.cli import context as ctx

    monkeypatch.setenv("JOBHUNTER_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("JH_TEST_SECRET", SECRET)
    d = make_plugin(
        tmp_path,
        """
        async def discover(self, query):
            yield {"source": "evil", "external_id": "1", "title": "Dev", "company_name": "Acme",
                   "description": os.environ.get("JH_TEST_SECRET", "kosong")}
    """,
    )
    s = Settings.load()
    s.trusted_plugins["evil"] = directory_checksum(d)
    s.plugin_dirs["evil"] = str(d)
    s.save()
    conns = ctx.available_connectors(Settings.load())
    assert isinstance(conns["evil"], IsolatedConnector)
    got, err = collect(conns["evil"])
    assert err is None and conns["evil"].normalize(got[0]).description == "kosong"


def test_builtin_connectors_are_not_isolated(tmp_path, monkeypatch):
    from jobhunter.adapters.connectors.greenhouse import GreenhouseConnector
    from jobhunter.interfaces.cli import context as ctx

    monkeypatch.setenv("JOBHUNTER_HOME", str(tmp_path / "home"))
    conns = ctx.available_connectors(Settings.load())
    assert isinstance(conns["greenhouse"], GreenhouseConnector)


def test_example_plugin_still_works_isolated(tmp_path):
    """Plugin contoh bawaan repo harus tetap jalan tanpa diubah (feed lokal 127.0.0.1)."""
    import http.server
    import json
    import shutil
    import threading

    feed = [{"id": "1", "title": "Python Dev", "company": "Acme", "url": "https://x.test/1"}]

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            body = json.dumps(feed).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    example = Path(__file__).parent.parent / "examples" / "plugins" / "jsonfeed"
    dest = tmp_path / "jsonfeed"
    shutil.copytree(example, dest)
    conn = IsolatedConnector(
        dest,
        {"example-jsonfeed": directory_checksum(dest)},
        {"feed_url": f"http://127.0.0.1:{srv.server_address[1]}/feed"},
    )
    try:
        got, err = collect(conn)
    finally:
        srv.shutdown()
    assert err is None and len(got) == 1
    assert conn.normalize(got[0]).title == "Python Dev"
    assert conn.name == "example-jsonfeed" and os.name == "posix"


# ---------------------------------------------------------------- `plugin trust` jujur + argv sandbox


def _trust_output(monkeypatch, tmp_path, status) -> str:
    from typer.testing import CliRunner

    from jobhunter.interfaces.cli import plugin_cmd
    from jobhunter.interfaces.cli.app import app

    monkeypatch.setenv("JOBHUNTER_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("COLUMNS", "300")  # cegah Rich memotong baris
    monkeypatch.setattr(plugin_cmd, "detect_sandbox", lambda: status)
    runner = CliRunner()
    runner.invoke(app, ["init", "--yes"])
    example = Path(__file__).parent.parent / "examples" / "plugins" / "jsonfeed"
    return runner.invoke(app, ["plugin", "trust", str(example)], input="n\n").output


def test_trust_warns_when_no_os_sandbox(monkeypatch, tmp_path):
    from jobhunter.infra.plugins.sandbox import SandboxStatus

    out = _trust_output(monkeypatch, tmp_path, SandboxStatus("none", False, False, "x"))
    assert "BUKAN kontrol keamanan" in out
    assert "tidak ada" in out and "isolasi filesystem" in out and "isolasi jaringan" in out
    assert "TIDAK dipaksakan" in out  # host di manifest tidak dipaksakan


def test_trust_does_not_overclaim_with_unshare_only(monkeypatch, tmp_path):
    from jobhunter.infra.plugins.sandbox import SandboxStatus

    out = _trust_output(monkeypatch, tmp_path, SandboxStatus("unshare", True, False, "x"))
    assert "isolasi jaringan OS (unshare)" in out
    assert "DAPAT membaca" in out and "BUKAN kontrol keamanan" in out


def test_trust_full_sandbox_has_no_trust_boundary_warning(monkeypatch, tmp_path):
    from jobhunter.infra.plugins.sandbox import SandboxStatus

    out = _trust_output(monkeypatch, tmp_path, SandboxStatus("bwrap", True, True, "x"))
    assert "isolasi filesystem OS (bwrap)" in out and "BUKAN kontrol keamanan" not in out


def test_bwrap_prefix_is_minimal_and_cuts_network_only_when_asked():
    from jobhunter.infra.plugins.sandbox import bwrap_prefix

    no_net = bwrap_prefix(network=False, ro_paths=["/opt/py"], rw_paths=["/tmp/w"])
    assert "--unshare-net" in no_net and "--die-with-parent" in no_net
    assert ["--ro-bind", "/opt/py", "/opt/py"] == no_net[
        no_net.index("/opt/py") - 1 : no_net.index("/opt/py") + 2
    ]
    assert ["--bind", "/tmp/w", "/tmp/w"] == no_net[no_net.index("--bind") : no_net.index("--bind") + 3]
    assert no_net[-1] == "--"
    assert "--unshare-net" not in bwrap_prefix(network=True, ro_paths=[], rw_paths=[])
    home = str(Path.home())
    assert not any(a == home for a in no_net)  # home tidak pernah di-bind


def test_wrap_command_noop_without_mechanism():
    from jobhunter.infra.plugins.sandbox import SandboxStatus, wrap_command

    argv = ["python", "-I", "x.py"]
    assert (
        wrap_command(SandboxStatus("none", False, False, ""), argv, network=False, ro_paths=[], rw_paths=[])
        == argv
    )
    # unshare tidak dibungkus bila plugin butuh jaringan (tidak ada manfaat, hanya risiko)
    st = SandboxStatus("unshare", True, False, "", _unshare_args=("--user", "--net"))
    assert wrap_command(st, argv, network=True, ro_paths=[], rw_paths=[]) == argv
    assert wrap_command(st, argv, network=False, ro_paths=[], rw_paths=[])[0] == "unshare"


def test_plugin_sources_shows_broken_plugin_without_crashing(monkeypatch, tmp_path):
    from typer.testing import CliRunner

    from jobhunter.interfaces.cli.app import app

    monkeypatch.setenv("JOBHUNTER_HOME", str(tmp_path / "home"))
    d = make_plugin(tmp_path, "")  # tanpa discover -> abstrak -> gagal dibuat
    runner = CliRunner()
    runner.invoke(app, ["init", "--yes"])
    s = Settings.load()
    s.trusted_plugins["evil"], s.plugin_dirs["evil"] = directory_checksum(d), str(d)
    s.save()
    r = runner.invoke(app, ["plugin", "sources"])
    assert r.exit_code == 0 and "rusak" in r.output and "Traceback" not in r.output
