from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from jobhunter.infra.db.models import Base


def make_engine(db_path: Path | str) -> Engine:
    url = "sqlite://" if str(db_path) == ":memory:" else f"sqlite:///{db_path}"
    engine = create_engine(url, future=True)

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _):  # SQLite tidak menegakkan FK kecuali diaktifkan
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    return engine


def init_db(engine: Engine) -> None:
    """DB berkas: lewat migrasi Alembic (dengan backup). DB in-memory (tes): create_all langsung."""
    if engine.url.database in (None, "", ":memory:"):
        Base.metadata.create_all(engine)
        return
    from jobhunter.infra.db.migrate import run_migrations

    run_migrations(engine)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)
