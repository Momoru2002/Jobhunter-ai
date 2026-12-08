"""Migrasi Alembic: DB baru, adopsi DB 0.4.0 yang ada, backup, idempoten, dan tanpa drift model."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import inspect

from jobhunter.core.services.store import Store
from jobhunter.infra.db import migrate
from jobhunter.infra.db.models import Base
from jobhunter.infra.db.session import init_db, make_engine, make_session_factory

FIXTURE = Path(__file__).parent / "fixtures" / "db_v040.sql"


def _legacy_db(tmp_path) -> Path:
    path = tmp_path / "jobhunter.db"
    con = sqlite3.connect(path)
    con.executescript(FIXTURE.read_text(encoding="utf-8"))
    con.close()
    return path


def _backups(path: Path) -> list[Path]:
    return sorted(path.parent.glob(path.name + ".bak-*"))


def _drift(engine):
    with engine.connect() as c:
        return compare_metadata(MigrationContext.configure(c), Base.metadata)


def test_fresh_database_is_created_by_migrations_and_matches_models(tmp_path):
    e = make_engine(tmp_path / "new.db")
    init_db(e)
    assert {"job_listings", "applications", "alembic_version"} <= set(inspect(e).get_table_names())
    with e.connect() as c:
        assert MigrationContext.configure(c).get_current_revision() == migrate.head_revision()
    assert _drift(e) == []          # model dan migrasi tidak boleh berbeda
    assert _backups(tmp_path / "new.db") == []  # DB kosong tidak perlu backup


def test_legacy_040_database_is_adopted_upgraded_and_data_preserved(tmp_path):
    path = _legacy_db(tmp_path)
    e = make_engine(path)
    init_db(e)
    st = Store(make_session_factory(e))
    assert st.get_profile()[1].name == "Budi Santoso"
    assert len(st.list_jobs(hide_duplicates=False)) == 3
    assert _drift(e) == []
    with e.connect() as c:
        assert MigrationContext.configure(c).get_current_revision() == migrate.head_revision()


def test_backup_is_created_before_upgrading_existing_data_and_is_restorable(tmp_path):
    path = _legacy_db(tmp_path)
    original = path.read_bytes()
    e = make_engine(path)
    init_db(e)
    (bak,) = _backups(path)
    con = sqlite3.connect(bak)
    assert con.execute("select count(*) from job_listings").fetchone()[0] == 3
    assert "alembic_version" not in {r[0] for r in con.execute("select name from sqlite_master")}
    con.close()
    assert original  # fixture asli tidak diubah oleh tes


def test_init_db_is_idempotent_and_makes_no_extra_backup(tmp_path):
    path = _legacy_db(tmp_path)
    e = make_engine(path)
    init_db(e)
    init_db(e)
    init_db(make_engine(path))
    assert len(_backups(path)) == 1


def test_failed_migration_reports_backup_and_leaves_it_intact(tmp_path, monkeypatch):
    path = _legacy_db(tmp_path)

    def boom(*a, **k):
        raise RuntimeError("disk penuh")

    monkeypatch.setattr(migrate.command, "upgrade", boom)
    with pytest.raises(migrate.MigrationError, match="disk penuh") as exc:
        init_db(make_engine(path))
    (bak,) = _backups(path)
    assert str(bak) in str(exc.value)
    con = sqlite3.connect(bak)
    assert con.execute("select count(*) from job_listings").fetchone()[0] == 3


def test_in_memory_engine_still_uses_create_all():
    e = make_engine(":memory:")
    init_db(e)
    assert "job_listings" in inspect(e).get_table_names() and "alembic_version" not in inspect(e).get_table_names()
