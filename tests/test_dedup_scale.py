"""Dedup berbasis blocking key, merge grup, dan pagination SQL (audit P2)."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path

import pytest
from sqlalchemy import select

from jobhunter.core.domain import dedup
from jobhunter.core.domain.models import JobListing
from jobhunter.core.services import store as store_mod
from jobhunter.infra.db.models import JobRow
from jobhunter.infra.db.session import init_db, make_engine, make_session_factory


def mk(source, ext, title="Python Developer", company="Acme", location="Jakarta", url=""):
    return JobListing(source=source, external_id=ext, title=title, company_name=company,
                      location=location, application_url=url)


def groups(store):
    with store.sf() as s:
        return {r.ref: r.dedup_group_id for r in s.scalars(select(JobRow))}


def test_cross_source_duplicates_still_grouped(store):
    store.upsert_job(mk("greenhouse:a", "1"))
    store.upsert_job(mk("lever:a", "2", company="Acme Inc"))
    g = groups(store)
    assert g["JOB-001"] and g["JOB-001"] == g["JOB-002"]
    assert len(store.list_jobs()) == 1 and len(store.list_jobs(hide_duplicates=False)) == 2


def test_bridging_listing_merges_two_existing_groups(store):
    """A~B dan C~D membentuk dua grup; E mirip dengan anggota keduanya -> satu grup akhir."""
    store.upsert_job(mk("s1", "1", url="https://x.example/a"))
    store.upsert_job(mk("s2", "2", url="https://x.example/a"))        # A~B lewat URL
    store.upsert_job(mk("s3", "3", title="Senior Data Engineer", url="https://x.example/c"))
    store.upsert_job(mk("s4", "4", title="Senior Data Engineer", url="https://x.example/c"))  # C~D
    g = groups(store)
    assert g["JOB-001"] == g["JOB-002"] != g["JOB-003"] == g["JOB-004"]
    # E menjembatani: URL sama dengan grup 1 dan judul/perusahaan sama dengan grup 2
    store.upsert_job(mk("s5", "5", title="Senior Data Engineer", url="https://x.example/a"))
    g = groups(store)
    assert len(set(g.values())) == 1 and None not in g.values()
    assert len(store.list_jobs()) == 1


def test_different_companies_are_not_grouped(store):
    store.upsert_job(mk("s1", "1", company="Acme"))
    store.upsert_job(mk("s2", "2", company="Globex"))
    assert set(groups(store).values()) == {None}


def test_blocking_limits_fuzzy_comparisons(store, monkeypatch):
    calls = []
    real = dedup.is_duplicate
    monkeypatch.setattr(store_mod, "is_duplicate", lambda a, b, *x, **k: calls.append(1) or real(a, b, *x, **k))
    n = 300
    for i in range(n):  # 100 perusahaan, 3 lowongan masing-masing, sumber berbeda
        store.upsert_job(mk(f"src{i % 3}", str(i), title=f"Role {i}", company=f"Company {i % 100}"))
    # tanpa blocking ~ n^2/2 = 45.000 perbandingan; dengan blocking <= ~n*3
    assert len(calls) < n * 4, len(calls)


def test_same_url_different_company_spelling_still_deduped(store):
    store.upsert_job(mk("s1", "1", company="Acme Corp", url="https://x.example/job/1"))
    store.upsert_job(mk("s2", "2", company="ACME Corporation Ltd", title="Python Developer",
                        url="https://x.example/job/1?utm_source=x"))
    g = groups(store)
    assert g["JOB-001"] and g["JOB-001"] == g["JOB-002"]


# ---------------------------------------------------------------- pagination
def _fill(store, n=25):
    for i in range(n):
        store.upsert_job(mk("s1", str(i), title=f"T{i}", company=f"C{i}"))


def test_list_jobs_pagination_is_applied_in_sql(store):
    _fill(store)
    page1 = store.list_jobs(limit=10)
    page3 = store.list_jobs(limit=10, offset=20)
    assert [r.ref for r, _ in page1] == [f"JOB-{i:03d}" for i in range(1, 11)]
    assert [r.ref for r, _ in page3] == [f"JOB-{i:03d}" for i in range(21, 26)]
    assert store.count_jobs() == 25


def test_pagination_respects_duplicate_hiding(store):
    store.upsert_job(mk("s1", "1"))
    store.upsert_job(mk("s2", "2"))          # duplikat JOB-001
    store.upsert_job(mk("s1", "3", title="Other", company="Zed"))
    assert [r.ref for r, _ in store.list_jobs(limit=1)] == ["JOB-001"]
    assert [r.ref for r, _ in store.list_jobs(limit=5, offset=1)] == ["JOB-003"]
    assert store.count_jobs() == 2 and store.count_jobs(hide_duplicates=False) == 3


def test_list_job_refs_does_not_load_payload(store):
    _fill(store, 5)
    assert store.list_job_refs() == [f"JOB-00{i}" for i in range(1, 6)]


def test_match_jobs_without_refs_uses_ref_projection(store, profile, monkeypatch):
    from jobhunter.core.services.search import match_jobs
    store.save_profile(profile)
    _fill(store, 4)
    monkeypatch.setattr(store, "list_jobs", lambda *a, **k: pytest.fail("list_jobs memuat semua payload"))
    assert len(match_jobs(store)) == 4


# ---------------------------------------------------------------- migrasi 0002
def test_legacy_db_gets_blocking_keys_backfilled_and_groups_preserved(tmp_path):
    path = tmp_path / "jobhunter.db"
    con = sqlite3.connect(path)
    con.executescript((Path(__file__).parent / "fixtures" / "db_v040.sql").read_text(encoding="utf-8"))
    con.close()
    e = make_engine(path)
    init_db(e)
    from jobhunter.core.services.store import Store
    st = Store(make_session_factory(e))
    with st.sf() as s:
        keys = {r.ref: (r.company_key, r.url_key) for r in s.scalars(select(JobRow))}
    assert keys["JOB-001"][0] == keys["JOB-002"][0] == "acme" and keys["JOB-003"][0] == "foo"
    assert all(k[1] for k in keys.values())
    assert len(st.list_jobs()) == 2          # JOB-001/JOB-002 sudah satu grup di DB lama
    st.upsert_job(mk("workable:acme", "9"))  # lowongan baru ikut grup yang sudah ada
    assert len(st.list_jobs()) == 2


# ---------------------------------------------------------------- skala
def test_insert_scales_near_linearly(store):
    """Anggaran waktu longgar (CI lambat): 2000 insert < 20 dtk; kode lama butuh ~49 dtk."""
    t0 = time.perf_counter()
    for i in range(2000):
        store.upsert_job(mk(f"src{i % 5}", str(i), title=f"Engineer {i % 40}", company=f"Company {i % 200}"))
    assert time.perf_counter() - t0 < 20
