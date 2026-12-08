"""Penyimpanan lowongan, profil, dan hasil match."""

from __future__ import annotations

import uuid

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session, aliased, sessionmaker

from jobhunter.core.domain.dedup import company_key, is_duplicate, url_key
from jobhunter.core.domain.models import CandidateProfile, JobListing, MatchResult, utcnow
from jobhunter.infra.db.models import JobRow, MatchRow, ProfileRow


class NotFound(Exception):
    pass


class Store:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self.sf = session_factory

    # ---- profil ----
    def save_profile(self, profile: CandidateProfile) -> str:
        with self.sf.begin() as s:
            row = s.scalar(select(ProfileRow).where(ProfileRow.is_active.is_(True)))
            data = profile.model_dump(mode="json")
            if row:
                row.name, row.data = profile.name, data
            else:
                row = ProfileRow(name=profile.name, data=data)
                s.add(row)
            s.flush()
            return row.id

    def get_profile(self) -> tuple[str, CandidateProfile]:
        with self.sf() as s:
            row = s.scalar(select(ProfileRow).where(ProfileRow.is_active.is_(True)))
            if not row:
                raise NotFound("Belum ada profil. Jalankan: jobhunter profile import CV.pdf")
            return row.id, CandidateProfile.model_validate(row.data)

    # ---- lowongan ----
    @staticmethod
    def _next_ref(s: Session) -> str:
        n = s.scalar(select(func.count()).select_from(JobRow)) or 0
        while True:
            n += 1
            ref = f"JOB-{n:03d}"
            if not s.scalar(select(JobRow.id).where(JobRow.ref == ref)):
                return ref

    def upsert_job(self, job: JobListing) -> tuple[str, bool]:
        """Simpan atau perbarui lowongan. Kembalikan (ref, is_new)."""
        with self.sf.begin() as s:
            row = s.scalar(select(JobRow).where(
                JobRow.source == job.source, JobRow.external_id == job.external_id))
            fields = dict(
                title=job.title, company_name=job.company_name, country=job.country,
                application_url=job.application_url, status=job.status.value,
                verification_status=job.verification_status.value,
                freshness_score=job.freshness_score, last_checked_at=job.last_checked_at,
                company_key=company_key(job), url_key=url_key(job), data=job.model_dump(mode="json"),
            )
            if row:
                for k, v in fields.items():
                    setattr(row, k, v)
                return row.ref, False
            row = JobRow(id=str(uuid.uuid4()), ref=self._next_ref(s), source=job.source,
                         external_id=job.external_id, first_seen_at=utcnow(), **fields)
            s.add(row)
            s.flush()
            self._assign_dedup_group(s, row, job)
            return row.ref, True

    def _assign_dedup_group(self, s: Session, row: JobRow, job: JobListing) -> None:
        """Bandingkan HANYA dengan kandidat (perusahaan sama atau URL kanonis sama) dari sumber lain,
        lalu gabungkan SEMUA grup yang terkait ke satu grup kanonis dalam transaksi yang sama."""
        match = row.company_key == JobRow.company_key
        if row.url_key:
            match = or_(match, and_(JobRow.url_key != "", JobRow.url_key == row.url_key))
        candidates = s.scalars(select(JobRow).where(
            JobRow.id != row.id, JobRow.source != row.source, match))  # satu sumber: ID sudah unik
        matched = [o for o in candidates if is_duplicate(job, JobListing.model_validate(o.data))]
        if not matched:
            return
        groups = {o.dedup_group_id for o in matched if o.dedup_group_id}
        canonical = min(groups) if groups else str(uuid.uuid4())  # deterministik
        stale = groups - {canonical}
        if stale:
            s.execute(update(JobRow).where(JobRow.dedup_group_id.in_(stale)).values(dedup_group_id=canonical)
                      .execution_options(synchronize_session=False))
        for o in matched:
            o.dedup_group_id = canonical
        row.dedup_group_id = canonical

    def get_job(self, ref: str) -> tuple[JobRow, JobListing]:
        with self.sf() as s:
            row = s.scalar(select(JobRow).where(JobRow.ref == ref.upper()))
            if not row:
                raise NotFound(f"Lowongan {ref} tidak ditemukan. Lihat daftar: jobhunter jobs list")
            return row, JobListing.model_validate(row.data)

    @staticmethod
    def _filters(saved_only: bool, status: str | None, hide_duplicates: bool, alias=JobRow) -> list:
        conds = []
        if saved_only:
            conds.append(alias.saved.is_(True))
        if status:
            conds.append(alias.status == status)
        return conds

    def _query(self, cols, saved_only: bool, status: str | None, hide_duplicates: bool):
        conds = self._filters(saved_only, status, hide_duplicates)
        q = select(*cols).where(*conds)
        if hide_duplicates:  # satu wakil per grup duplikat: ref terkecil di antara baris yang lolos filter
            j2 = aliased(JobRow)
            first = (select(func.min(j2.ref)).where(j2.dedup_group_id == JobRow.dedup_group_id,
                                                    *self._filters(saved_only, status, True, j2))
                     .correlate(JobRow).scalar_subquery())
            q = q.where(or_(JobRow.dedup_group_id.is_(None), JobRow.ref == first))
        return q

    def list_jobs(self, saved_only: bool = False, status: str | None = None,
                  hide_duplicates: bool = True, limit: int | None = None,
                  offset: int = 0) -> list[tuple[JobRow, JobListing]]:
        """Daftar lowongan; filter, penyembunyian duplikat, dan pagination dijalankan di SQL."""
        q = self._query([JobRow], saved_only, status, hide_duplicates).order_by(JobRow.ref)
        if limit is not None:
            q = q.limit(limit).offset(offset)
        elif offset:
            q = q.offset(offset)
        with self.sf() as s:
            rows = list(s.scalars(q))
        return [(r, JobListing.model_validate(r.data)) for r in rows]

    def list_job_refs(self, saved_only: bool = False, status: str | None = None,
                      hide_duplicates: bool = True, limit: int | None = None, offset: int = 0) -> list[str]:
        """Hanya ref (tanpa payload JSON) — untuk iterasi batch pada koleksi besar."""
        q = self._query([JobRow.ref], saved_only, status, hide_duplicates).order_by(JobRow.ref)
        if limit is not None:
            q = q.limit(limit).offset(offset)
        with self.sf() as s:
            return list(s.scalars(q))

    def count_jobs(self, saved_only: bool = False, status: str | None = None,
                   hide_duplicates: bool = True) -> int:
        q = self._query([JobRow.ref], saved_only, status, hide_duplicates).subquery()
        with self.sf() as s:
            return s.scalar(select(func.count()).select_from(q)) or 0

    def update_job_listing(self, ref: str, job: JobListing) -> None:
        with self.sf.begin() as s:
            row = s.scalar(select(JobRow).where(JobRow.ref == ref))
            if not row:
                raise NotFound(ref)
            row.status, row.verification_status = job.status.value, job.verification_status.value
            row.last_checked_at, row.freshness_score = job.last_checked_at, job.freshness_score
            row.data = job.model_dump(mode="json")

    def set_saved(self, ref: str, saved: bool = True) -> None:
        with self.sf.begin() as s:
            row = s.scalar(select(JobRow).where(JobRow.ref == ref.upper()))
            if not row:
                raise NotFound(f"Lowongan {ref} tidak ditemukan")
            row.saved = saved

    # ---- match ----
    def save_match(self, ref: str, profile_id: str, result: MatchResult) -> None:
        with self.sf.begin() as s:
            job = s.scalar(select(JobRow).where(JobRow.ref == ref))
            row = s.scalar(select(MatchRow).where(
                MatchRow.job_id == job.id, MatchRow.profile_id == profile_id))
            if row:
                row.score_total, row.data = result.total, result.model_dump(mode="json")
            else:
                s.add(MatchRow(job_id=job.id, profile_id=profile_id, score_total=result.total,
                               data=result.model_dump(mode="json")))

    def get_match(self, ref: str) -> MatchResult | None:
        with self.sf() as s:
            row = s.scalar(select(MatchRow).join(JobRow, JobRow.id == MatchRow.job_id)
                           .where(JobRow.ref == ref.upper()))
            return MatchResult.model_validate(row.data) if row else None
