"""Lingkungan Alembic. Koneksi diberikan programatik oleh ``jobhunter.infra.db.migrate``."""

from __future__ import annotations

from alembic import context

from jobhunter.infra.db.models import Base

config = context.config
target_metadata = Base.metadata


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is None:
        raise RuntimeError("Gunakan jobhunter.infra.db.migrate.run_migrations(); koneksi tidak diberikan")
    context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True,
                      compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


run_migrations_online()
