from __future__ import annotations

import asyncio
import os

import httpx
import pytest

from jobhunter.adapters.connectors.greenhouse import GreenhouseConnector
from jobhunter.config import Settings
from jobhunter.interfaces.cli import context as cli_ctx
from jobhunter.interfaces.mcp import tools

PAYLOAD = {"jobs": [
    {"id": 1, "title": "Python Developer Intern", "absolute_url": "https://x.example/1",
     "location": {"name": "Remote - Indonesia"}, "content": "&lt;p&gt;Python, SQL and Docker.&lt;/p&gt;"},
    {"id": 2, "title": "Sales Manager", "absolute_url": "https://x.example/2",
     "location": {"name": "Berlin"}, "content": "&lt;p&gt;Sales.&lt;/p&gt;"},
]}


async def _no_sleep(_):
    return None


@pytest.fixture
def ctx(store, apps, profile, tmp_path, monkeypatch):
    store.save_profile(profile)
    settings = Settings(home=tmp_path)
    gh = GreenhouseConnector(boards=["acme"], transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json=PAYLOAD)), sleep=_no_sleep, min_interval=0)
    monkeypatch.setattr(cli_ctx, "available_connectors", lambda s: {"greenhouse": gh})
    return tools.McpCtx(settings, store, apps)


def _require_mcp_sdk():
    """SDK MCP adalah extra opsional. Di CI job ``mcp`` (JOBHUNTER_REQUIRE_MCP=1) ketiadaannya GAGAL,
    bukan di-skip, supaya tes integrasi tidak diam-diam hilang."""
    try:
        import mcp  # noqa: F401
    except ImportError:
        if os.environ.get("JOBHUNTER_REQUIRE_MCP"):
            pytest.fail("JOBHUNTER_REQUIRE_MCP=1 tetapi paket 'mcp' tidak terpasang")
        pytest.skip("extra 'mcp' tidak terpasang")


def test_no_approval_tools_exposed_sdk_independent():
    names = {f.__name__ for f in tools.TOOLS}
    assert not names & {"approve", "mark_applied", "approve_application", "submit_application"}


def test_missing_sdk_gives_actionable_error(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *a, **kw):
        if name == "mcp" or name.startswith("mcp."):
            raise ImportError(name)
        return real_import(name, *a, **kw)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    from jobhunter.interfaces.mcp.server import build_server
    with pytest.raises(RuntimeError, match=r"jobhunter-ai\[mcp\]"):
        build_server(ctx=object())


def test_no_approval_tools_exposed():
    _require_mcp_sdk()
    from jobhunter.interfaces.mcp.server import build_server
    names = {f.__name__ for f in tools.TOOLS}
    assert not names & {"approve", "mark_applied", "approve_application", "submit_application"}
    server = build_server(ctx=object())
    listed = {t.name for t in asyncio.run(server.list_tools())}
    assert listed == names
    assert "ctx" not in str(asyncio.run(server.list_tools())[1])  # parameter internal tidak bocor ke skema


def test_search_jobs_filters_and_ranks(ctx):
    res = tools.search_jobs(ctx, internship=True)
    assert [r["title"] for r in res["results"]] == ["Python Developer Intern"]
    assert res["results"][0]["match_score"] > 0 and res["results"][0]["remote"] is True
    assert tools.search_jobs(ctx, query="sales")["results"][0]["title"] == "Sales Manager"


def test_profile_summary_hides_identity(ctx):
    dump = str(tools.profile_summary(ctx))
    assert "Budi" not in dump and "budi@example.com" not in dump and "python" in dump.lower()


def test_add_job_then_get_and_list(ctx):
    d = tools.add_job(ctx, title="Backend Intern", company="Foo", url="https://foo.example/j",
                      description="Python and SQL", remote=True)
    assert d["match_score"] > 0
    full = tools.get_job(ctx, d["ref"])
    assert "untrusted_content_notice" in full and full["description"] == "Python and SQL"
    assert tools.list_jobs(ctx)["count"] == 1
    with pytest.raises(tools.ToolError):
        tools.add_job(ctx, title="", company="x")
    with pytest.raises(tools.ToolError):
        tools.add_job(ctx, title="a", company="b", url="http://127.0.0.1/x")


def test_prepare_does_not_approve_and_status_guard(ctx):
    d = tools.add_job(ctx, title="Backend Intern", company="Foo", url="https://foo.example/j",
                      description="Python and SQL")
    out = tools.prepare_application(ctx, d["ref"])
    assert out["guardrail_ok"] and "jobhunter lamar" in out["next_step_for_user"]
    apps = tools.list_applications(ctx)["applications"]
    assert apps[0]["status"] == "ready_to_apply"
    with pytest.raises(tools.ToolError):
        tools.update_status(ctx, d["ref"], "approved")
    with pytest.raises(tools.ToolError):
        tools.update_status(ctx, d["ref"], "applied")


def test_add_job_from_url_blocks_internal_addresses(ctx):
    with pytest.raises(tools.ToolError):
        tools.add_job_from_url(ctx, "http://169.254.169.254/latest/meta-data")


def test_requires_profile_and_init(store, apps, tmp_path):
    empty = tools.McpCtx(Settings(home=tmp_path), store, apps)
    with pytest.raises(tools.ToolError, match="jobhunter mulai"):
        tools.profile_summary(empty)
