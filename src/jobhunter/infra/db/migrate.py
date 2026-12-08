"""Migrasi skema (Alembic) dengan backup otomatis dan adopsi DB lama (0.4.0, dibuat via create_all)."""

from __future__ import annotations

import logging
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, inspect

log = logging.getLogger("jobhunter.db")
BASELINE = "0001"
_APP_TABLE = "job_listings"


class MigrationError(Exception):
    pass


def _config(connection) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    cfg.attributes["connection"] = connection
    return cfg


def head_revision() -> str:
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    return ScriptDirectory.from_config(cfg).get_current_head()


def _db_file(engine: Engine) -> Path | None:
    db = engine.url.database
    return Path(db) if db and db != ":memory:" else None


def backup_database(engine: Engine, label: str) -> Path | None:
    """Salinan konsisten (API backup SQLite) di samping DB. None bila DB in-memory."""
    path = _db_file(engine)
    if path is None or not path.exists():
        return None
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    dest = path.with_name(f"{path.name}.bak-{stamp}-{label}")
    src = sqlite3.connect(path)
    try:
        dst = sqlite3.connect(dest)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    return dest


def run_migrations(engine: Engine) -> None:
    """Bawa DB ke revisi terbaru. Aman dipanggil berulang (idempoten).

    * DB baru → buat skema lewat migrasi.
    * DB lama tanpa ``alembic_version`` (0.4.0) → diadopsi sebagai baseline lalu di-upgrade.
    * Bila ada migrasi tertunda pada DB berisi → backup dibuat lebih dulu; bila gagal, pesan galat
      menyebut lokasi backup untuk dipulihkan.
    """
    head = head_revision()
    with engine.connect() as probe:
        tables = set(inspect(probe).get_table_names())
        current = MigrationContext.configure(probe).get_current_revision()
    legacy = current is None and _APP_TABLE in tables
    if current == head:
        return
    has_data = _APP_TABLE in tables
    backup = backup_database(engine, current or (BASELINE if legacy else "empty")) if has_data else None
    try:
        with engine.begin() as conn:
            cfg = _config(conn)
            if legacy:
                command.stamp(cfg, BASELINE)
            command.upgrade(cfg, "head")
    except Exception as exc:
        where = f" Backup sebelum migrasi: {backup}" if backup else ""
        raise MigrationError(f"Migrasi database gagal: {exc}.{where}") from exc
    if backup:
        log.info("database dimigrasi", extra={"backup": str(backup)})
