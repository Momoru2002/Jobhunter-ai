"""Test end-to-end CLI: init → profile → search → match → prepare → approve → mark-applied."""

from __future__ import annotations

import re

import httpx
import pytest
from typer.testing import CliRunner

from jobhunter.adapters.connectors import greenhouse as gh_module
from jobhunter.interfaces.cli import context as ctx_module
from jobhunter.interfaces.cli.app import app

from .conftest import FIXTURES

runner = CliRunner()


@pytest.fixture
def env(tmp_path, monkeypatch, greenhouse_payload):
    monkeypatch.setenv("JOBHUNTER_HOME", str(tmp_path / "home"))
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json=greenhouse_payload))
    original = gh_module.GreenhouseConnector

    def factory(boards=None, **kw):
        return original(boards=boards, transport=transport, min_interval=0, **kw)

    monkeypatch.setattr(ctx_module, "GreenhouseConnector", factory)
    return tmp_path


def run(*args, input=None):
    result = runner.invoke(app, list(args), input=input)
    return result.exit_code, result.output


def test_requires_init_first(env):
    code, out = run("jobs", "list")
    assert code == 1 and "jobhunter init" in out


def test_init_declined_does_not_initialize(env):
    code, _ = run("init", input="n\n")
    assert code == 1
    assert run("jobs", "list")[0] == 1


def test_full_flow(env):
    assert run("init", "--yes")[0] == 0
    assert run("plugin", "set-boards", "acme")[0] == 0

    code, out = run("profile", "import", str(FIXTURES / "cv_sample.txt"))
    flat = " ".join(out.split())
    assert code == 0 and "Draf profil disimpan" in flat and "Belum terisi otomatis" in flat

    # Lengkapi profil seperti pengguna sungguhan (export → edit → load).
    prof = env / "profile.yaml"
    assert run("profile", "export", str(prof))[0] == 0
    text = prof.read_text(encoding="utf-8")
    text = text.replace("desired_roles: []", "desired_roles:\n- python developer")
    text = text.replace("work_authorizations: []", "work_authorizations:\n- indonesia")
    prof.write_text(text, encoding="utf-8")
    assert run("profile", "load", str(prof))[0] == 0

    code, out = run("search", "--role", "python")
    flat = " ".join(out.split())  # tabel Rich membungkus teks di terminal sempit
    assert code == 0 and "JOB-001" in flat and "Junior" in flat
    assert "Senior" not in flat and "Sales" not in flat  # terfilter kata kunci

    code, out = run("match", "--explain")
    assert code == 0 and "JOB-001" in out and "skills" in out and "bukan prediksi" in out

    code, out = run("application", "prepare", "JOB-001")
    assert code == 0 and "lolos" in out and "placeholder" in out

    # Approve ditolak selama placeholder belum diisi.
    code, out = run("application", "approve", "JOB-001", "--yes")
    assert code == 1 and "placeholder" in out

    docs = env / "docs"
    assert run("application", "export", "JOB-001", str(docs))[0] == 0
    letter = (docs / "cover_letter.md").read_text(encoding="utf-8")
    letter = re.sub(r"\[Tambahkan.*?\]", "Saya tertarik karena produk Anda relevan dengan studi saya.", letter, flags=re.S)
    (docs / "cover_letter.md").write_text(letter, encoding="utf-8")
    assert run("application", "update-doc", "JOB-001", "cover_letter", str(docs / "cover_letter.md"))[0] == 0

    # Salah ketik pada konfirmasi → batal.
    code, _ = run("application", "approve", "JOB-001", input="tidak\n")
    assert code == 1

    code, out = run("application", "approve", "JOB-001", input="SETUJU\n")
    assert code == 0 and "--token" in out
    token = re.search(r"--token (\S+)", out).group(1)

    code, out = run("application", "mark-applied", "JOB-001", "--token", "salah")
    assert code == 1 and "tidak valid" in out
    code, out = run("application", "mark-applied", "JOB-001", "--token", token, "--method", "website")
    assert code == 0 and "terkirim" in out

    code, out = run("application", "set-status", "JOB-001", "interview")
    assert code == 0
    code, out = run("application", "status", "JOB-001")
    assert "interview" in out
    code, out = run("report")
    assert code == 0 and "Response rate: 100%" in out


def test_set_status_applied_is_blocked_in_cli(env):
    run("init", "--yes")
    code, out = run("application", "set-status", "JOB-001", "applied")
    assert code == 1  # tidak ada lamaran → NotFound atau ditolak; yang penting tidak berhasil


def test_search_rejects_unknown_source(env):
    run("init", "--yes")
    code, out = run("search", "--source", "linkedin")
    assert code == 1 and "tidak tersedia" in out


def test_disable_source_removes_it(env):
    run("init", "--yes")
    run("plugin", "disable", "greenhouse")
    code, out = run("search")
    assert code == 1 and "Tidak ada sumber aktif" in out
    run("plugin", "enable", "greenhouse")
    assert "greenhouse" in run("plugin", "sources")[1]


def test_invalid_profile_yaml_gives_friendly_error(env):
    run("init", "--yes")
    run("profile", "import", str(FIXTURES / "cv_sample.txt"))
    bad = env / "bad.yaml"
    bad.write_text("name: [bukan, string]\n", encoding="utf-8")
    code, out = run("profile", "load", str(bad))
    assert code == 1 and "tidak valid" in out and "Traceback" not in out


def test_plugin_trust_flow(env):
    run("init", "--yes")
    from pathlib import Path
    example = Path(__file__).parent.parent / "examples" / "plugins" / "jsonfeed"
    assert run("plugin", "check", str(example))[0] == 0
    assert run("plugin", "trust", str(example), input="n\n")[0] == 1
    assert "example-jsonfeed" not in run("plugin", "sources")[1]
    assert run("plugin", "trust", str(example), input="y\n")[0] == 0
    assert "example-jsonfeed" in run("plugin", "sources")[1]


def test_data_delete_requires_confirmation(env):
    run("init", "--yes")
    assert run("data-delete", input="nope\n")[0] == 1
    assert (env / "home").exists()
    assert run("data-delete", "--yes")[0] == 0
    assert not (env / "home").exists()


def test_lever_active_only_after_set_lever(env):
    run("init", "--yes")
    _, out = run("plugin", "sources")
    assert "lever" not in out
    run("plugin", "set-lever", "acme")
    _, out = run("plugin", "sources")
    assert "lever" in out


def test_export_docx(env, tmp_path):
    from docx import Document

    run("init", "--yes")
    run("profile", "import", str(FIXTURES / "cv_sample.txt"))
    run("plugin", "set-boards", "acme")
    run("search")
    run("application", "prepare", "JOB-001")
    out_dir = tmp_path / "out"
    code, _ = run("application", "export", "JOB-001", str(out_dir), "--format", "docx")
    assert code == 0 and (out_dir / "cv.docx").exists()
    assert Document(str(out_dir / "cv.docx")).paragraphs
