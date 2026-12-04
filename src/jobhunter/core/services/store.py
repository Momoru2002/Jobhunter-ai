"""Penyimpanan lowongan, profil, dan hasil match."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from jobhunter.core.domain.dedup import is_duplicate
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
                data=job.model_dump(mode="json"),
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
        for other in s.scalars(select(JobRow).where(JobRow.id != row.id)):
            if other.source == row.source:
                continue  # duplikat lintas sumber; dalam satu sumber ID sudah unik
            if is_duplicate(job, JobListing.model_validate(other.data)):
                group = other.dedup_group_id or str(uuid.uuid4())
                other.dedup_group_id = row.dedup_group_id = group
                return

    def get_job(self, ref: str) -> tuple[JobRow, JobListing]:
        with self.sf() as s:
            row = s.scalar(select(JobRow).where(JobRow.ref == ref.upper()))
            if not row:
                raise NotFound(f"Lowongan {ref} tidak ditemukan. Lihat daftar: jobhunter jobs list")
            return row, JobListing.model_validate(row.data)

    def list_jobs(self, saved_only: bool = False, status: str | None = None,
                  hide_duplicates: bool = True) -> list[tuple[JobRow, JobListing]]:
        with self.sf() as s:
            q = select(JobRow).order_by(JobRow.ref)
            if saved_only:
                q = q.where(JobRow.saved.is_(True))
            if status:
                q = q.where(JobRow.status == status)
            rows = list(s.scalars(q))
        seen: set[str] = set()
        out = []
        for r in rows:
            if hide_duplicates and r.dedup_group_id:
                if r.dedup_group_id in seen:
                    continue
                seen.add(r.dedup_group_id)
            out.append((r, JobListing.model_validate(r.data)))
        return out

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
