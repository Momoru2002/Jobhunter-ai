"""kunci blocking dedup (company_key, url_key) + backfill

Revision ID: 0002
Revises: 0001
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

_BATCH = 500


def upgrade() -> None:
    with op.batch_alter_table("job_listings") as b:
        b.add_column(sa.Column("company_key", sa.String(length=300), nullable=False, server_default=""))
        b.add_column(sa.Column("url_key", sa.String(length=64), nullable=False, server_default=""))
        b.create_index("ix_job_company_key", ["company_key"])
        b.create_index("ix_job_url_key", ["url_key"])
    _backfill()


def _backfill() -> None:
    from jobhunter.core.domain.dedup import company_key, url_key
    from jobhunter.core.domain.models import JobListing

    conn = op.get_bind()
    jobs = sa.table("job_listings", sa.column("id", sa.String), sa.column("data", sa.JSON),
                    sa.column("company_key", sa.String), sa.column("url_key", sa.String))
    rows = conn.execute(sa.select(jobs.c.id, jobs.c.data)).fetchall()
    for i in range(0, len(rows), _BATCH):
        params = []
        for rid, data in rows[i:i + _BATCH]:
            try:
                job = JobListing.model_validate(data)
                params.append({"rid": rid, "ck": company_key(job), "uk": url_key(job)})
            except Exception:  # data lama yang tidak valid: biarkan kosong, tidak menggagalkan migrasi
                params.append({"rid": rid, "ck": "", "uk": ""})
        conn.execute(sa.text("UPDATE job_listings SET company_key = :ck, url_key = :uk WHERE id = :rid"),
                     params)


def downgrade() -> None:
    with op.batch_alter_table("job_listings") as b:
        b.drop_index("ix_job_url_key")
        b.drop_index("ix_job_company_key")
        b.drop_column("url_key")
        b.drop_column("company_key")
