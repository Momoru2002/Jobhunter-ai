"""Test perintah sederhana: mulai, cari, lamar, lacak, sumber."""

from __future__ import annotations

import asyncio

import httpx
import pytest
from typer.testing import CliRunner

from jobhunter.adapters.connectors import greenhouse as gh_module
from jobhunter.adapters.connectors.remotive import RemotiveConnector
from jobhunter.config import Settings
from jobhunter.core.ports.connector import SearchQuery
from jobhunter.core.services.sources import add_sources, check_sources, remove_sources
from jobhunter.interfaces.cli import context as ctx_module
from jobhunter.interfaces.cli.app import app

from .conftest import FIXTURES

runner = CliRunner()

PAYLOAD = {"jobs": [
    {"id": 1, "title": "Junior Python Developer", "absolute_url": "https://x.example/1",
     "location": {"name": "Remote - Indonesia"}, "content": "&lt;p&gt;Python, SQL and Docker.&lt;/p&gt;"},
    {"id": 2, "title": "Python Developer Intern", "absolute_url": "https://x.example/2",
     "location": {"name": "Jakarta"}, "content": "&lt;p&gt;Python and Git.&lt;/p&gt;"},
    {"id": 3, "title": "Senior Sales Manager", "absolute_url": "https://x.example/3",
     "location": {"name": "Jakarta"}, "content": "&lt;p&gt;Lead the sales team.&lt;/p&gt;"},
]}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBHUNTER_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("COLUMNS", "220")  # cegah tabel Rich memotong teks saat dites
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json=PAYLOAD))
    original = gh_module.GreenhouseConnector

    def factory(boards=None, **kw):
        return original(boards=boards, transport=transport, min_interval=0, **kw)

    monkeypatch.setattr(ctx_module, "GreenhouseConnector", factory)
    return tmp_path


def run(*args, input=None):
    r = runner.invoke(app, list(args), input=input)
    return r.exit_code, r.output


def setup_user(env):
    cv = str(FIXTURES / "cv_sample.txt")
    answers = ["y", cv, "python developer", "4", "Indonesia", "", "", "n", "gitlab", "n"]
    code, out = run("mulai", input="\n".join(answers) + "\n")
    assert code == 0, out
    return out


def test_mulai_wizard_creates_profile_and_sources(env):
    out = setup_user(env)
    assert "Profil disimpan" in out and "Selesai" in out
    s = Settings.load()
    assert s.plugin_config["greenhouse"]["boards"] == ["gitlab"]
    code, out = run("profile", "show")
    assert code == 0 and "Budi Santoso" in out and "python developer" in out


def test_onboarding_never_infers_work_authorization_from_target_countries(env):
    setup_user(env)  # negara tujuan "Indonesia", izin kerja dikosongkan pengguna
    code, out = run("profile", "show")
    from jobhunter.interfaces.cli.context import build_ctx
    _, p = build_ctx().store.get_profile()
    assert p.preferred_countries == ["indonesia"] and p.work_authorizations == []


def test_cari_default_uses_profile_roles_and_ranks(env):
    setup_user(env)
    code, out = run("cari")
    assert code == 0, out
    assert "Junior Python Developer" in out and "Python Developer Intern" in out
    assert "Sales Manager" not in out  # tidak cocok dengan posisi yang dicari


def test_cari_magang_and_remote_filters(env):
    setup_user(env)
    _, out = run("cari", "--magang")
    assert "Intern" in out and "Junior Python" not in out
    _, out = run("cari", "--remote")
    assert "Junior Python" in out and "Intern" not in out


def test_cari_with_keywords_overrides_profile(env):
    setup_user(env)
    _, out = run("cari", "sales")
    assert "Sales Manager" in out


def test_cari_without_profile_or_sources(env):
    run("init", "--yes")
    code, out = run("cari")
    assert code == 1 and "jobhunter mulai" in out


def test_lamar_full_flow_then_lacak(env):
    setup_user(env)
    run("cari")
    # alasan pribadi -> setujui -> sudah dikirim -> metode
    code, out = run("lamar", "JOB-001", "--folder", str(env / "dok"),
                    input="Saya suka backend\ny\ny\nwebsite\n")
    assert code == 0, out
    assert "dicatat terkirim" in out
    assert (env / "dok" / "JOB-001" / "cv.md").exists()
    assert (env / "dok" / "JOB-001" / "cover_letter.docx").exists()
    _, out = run("lacak")
    assert "JOB-001" in out and "applied" in out
    code, out = run("lacak", "JOB-001", "interview")
    assert code == 0 and "interview" in out


def test_lamar_decline_does_not_approve(env):
    setup_user(env)
    run("cari")
    code, out = run("lamar", "JOB-001", input="Alasan saya\nn\n")
    assert code == 0 and "Belum disetujui" in out
    _, out = run("lacak")
    assert "ready_to_apply" in out


def test_sumber_add_remove_and_special(env):
    run("init", "--yes")
    code, out = run("sumber", "tambah", "magang", "remotive")
    assert code == 0
    s = Settings.load()
    assert "stripe" in s.plugin_config["greenhouse"]["boards"]
    assert s.plugin_config["remotive"]["enabled"] is True
    assert "remotive" in ctx_module.available_connectors(s)
    code, _ = run("sumber", "tambah", "tidak-ada-ini")
    assert code == 1
    removed = remove_sources(s, ["stripe", "remotive"])
    assert set(removed) == {"stripe", "remotive"}
    assert "remotive" not in ctx_module.available_connectors(Settings.load())


def test_check_sources_reports_ok_404_and_network_error(env):
    run("init", "--yes")
    s = Settings.load()
    add_sources(s, ["gitlab", "stripe", "spotify"])

    def handler(req):
        if "gitlab" in str(req.url):
            return httpx.Response(200, json={"jobs": []})
        if "stripe" in str(req.url):
            return httpx.Response(404)
        raise httpx.ConnectError("offline")

    res = {r.token: r for r in check_sources(s, transport=httpx.MockTransport(handler), delay=0)}
    assert res["gitlab"].ok and not res["stripe"].ok and "tidak ditemukan" in res["stripe"].detail
    assert not res["spotify"].ok and "tidak dapat dihubungi" in res["spotify"].detail


REMOTIVE = {"jobs": [
    {"id": 77, "url": "https://remotive.com/remote-jobs/software-dev/x-77", "title": "Python Intern",
     "company_name": "Foo", "job_type": "internship", "publication_date": "2026-12-01T10:00:00",
     "candidate_required_location": "Worldwide", "description": "<p>Python and SQL</p>"},
]}


def test_remotive_connector_normalizes_and_handles_errors():
    conn = RemotiveConnector(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=REMOTIVE)))

    async def go():
        return [x async for x in conn.discover(SearchQuery(keywords="python"))]

    raws = asyncio.run(go())
    job = conn.normalize(raws[0])
    assert job.source == "remotive" and job.work_arrangement.value == "remote"
    assert job.employment_type == "internship" and job.verification_status.value == "unverified"
    assert "<" not in job.description and job.application_url.startswith("https://remotive.com")

    bad = RemotiveConnector(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    with pytest.raises(Exception, match="HTTP 500"):
        asyncio.run(_drain(bad))


async def _drain(conn):
    return [x async for x in conn.discover(SearchQuery())]


def test_tambah_manual_and_url_and_negara_filter(env, monkeypatch):
    from jobhunter.interfaces.cli import simple_cmd
    from tests.conftest import public_resolver

    setup_user(env)
    code, out = run("tambah", "--judul", "Data Intern", "--perusahaan", "Foo", "--remote", "--tipe", "internship",
                    "--lokasi", "Jakarta")
    assert code == 0 and "JOB-001" in out and "skor" in out
    page = ('<script type="application/ld+json">{"@type":"JobPosting","title":"Magang Backend",'
            '"hiringOrganization":{"name":"Bar"},"jobLocation":{"address":{"addressCountry":"SG"}},'
            '"employmentType":"INTERN","description":"Python"}</script>')
    original = simple_cmd.capture_url
    monkeypatch.setattr(simple_cmd, "capture_url", lambda u, s: original(
        u, s, resolver=public_resolver,
        transport=httpx.MockTransport(lambda r: httpx.Response(200, text=page))))
    code, out = run("tambah", "https://jobs.example.com/x")
    assert code == 0 and "Magang Backend" in out
    code, out = run("tambah", "http://localhost/x")
    assert code == 1 and "tidak diizinkan" in out
    code, out = run("tambah")
    assert code == 1
    _, out = run("cari", "--negara", "singapore", "--magang")
    assert "Tidak ada lowongan yang cocok" in out  # `cari` hanya mencari di sumber terkonfigurasi
    _, out = run("jobs", "list")
    assert "Data Intern" in out and "Magang Backend" in out


def test_sumber_pasang_validates_ats(env):
    run("init", "--yes")
    code, out = run("sumber", "pasang", "ashby", "notion")
    assert code == 0 and "notion" in Settings.load().plugin_config["ashby"]["boards"]
    code, out = run("sumber", "pasang", "tidakada", "x")
    assert code == 1
    assert "ashby" in ctx_module.available_connectors(Settings.load())
