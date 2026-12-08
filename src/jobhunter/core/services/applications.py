"""Alur lamaran: buat, siapkan dokumen, setujui (approval gate), catat terkirim, lacak status."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, object_session, sessionmaker

from jobhunter.core.domain.guardrails import GuardrailReport, check_document
from jobhunter.core.domain.models import utcnow
from jobhunter.core.domain.skills_vocab import SKILL_VOCABULARY
from jobhunter.core.domain.states import (
    ApplicationMode,
    ApplicationStatus,
    ApprovalError,
    check_transition,
    new_approval_token,
    verify_token,
)
from jobhunter.core.services.documents import build_cover_letter, build_cv
from jobhunter.core.services.store import NotFound, Store
from jobhunter.infra.db.models import ApplicationRow, AuditRow, DocumentRow, EventRow, JobRow

PLACEHOLDER_MARK = "[Tambahkan"
_PREPARABLE = {
    ApplicationStatus.SAVED, ApplicationStatus.INTERESTED, ApplicationStatus.PREPARING,
    ApplicationStatus.READY_TO_APPLY, ApplicationStatus.APPROVED,
}


class ApplicationError(Exception):
    pass


@dataclass
class PreparedDocs:
    version: int
    guardrail: GuardrailReport
    has_placeholder: bool


class ApplicationService:
    def __init__(self, store: Store) -> None:
        self.store = store
        self.sf: sessionmaker[Session] = store.sf

    # ---- helpers ----
    def _get(self, s: Session, ref: str) -> ApplicationRow:
        row = s.scalar(
            select(ApplicationRow).join(JobRow, JobRow.id == ApplicationRow.job_id)
            .where(JobRow.ref == ref.upper()).options(joinedload(ApplicationRow.documents))
        )
        if not row:
            raise NotFound(f"Belum ada lamaran untuk {ref}. Jalankan: jobhunter application prepare {ref}")
        return row

    @staticmethod
    def _event(row: ApplicationRow, kind: str, actor: str, payload: dict | None = None) -> None:
        row.events.append(EventRow(event_type=kind, actor=actor, payload=payload or {}))
        session = object_session(row)
        if session is not None:  # jejak audit global (tanpa rahasia: token tidak pernah dicatat)
            session.add(AuditRow(actor=actor, action=kind, entity=f"application:{row.id}",
                                 details=payload or {}))

    # ---- alur ----
    def create(self, ref: str, mode: ApplicationMode = ApplicationMode.MANUAL) -> str:
        profile_id, _ = self.store.get_profile()
        job_row, _ = self.store.get_job(ref)
        with self.sf.begin() as s:
            existing = s.scalar(select(ApplicationRow).where(
                ApplicationRow.job_id == job_row.id, ApplicationRow.profile_id == profile_id))
            if existing:
                return existing.id  # cegah lamaran ganda untuk lowongan yang sama
            row = ApplicationRow(job_id=job_row.id, profile_id=profile_id, mode=mode.value,
                                 status=ApplicationStatus.SAVED.value)
            s.add(row)
            s.flush()
            self._event(row, "created", "user", {"mode": mode.value})
            return row.id

    def prepare(self, ref: str, mode: ApplicationMode = ApplicationMode.MANUAL) -> PreparedDocs:
        if mode != ApplicationMode.MANUAL:
            raise ApplicationError(
                f"Mode '{mode.value}' belum diimplementasikan. Saat ini hanya mode manual tersedia."
            )
        _, profile = self.store.get_profile()
        _, job = self.store.get_job(ref)
        self.create(ref, mode)
        cv, letter = build_cv(profile, job), build_cover_letter(profile, job)
        vocab = set(SKILL_VOCABULARY) | set(job.required_skills) | set(job.preferred_skills)
        report = check_document(cv + "\n" + letter, profile, vocab,
                                known_entities=[job.company_name])
        with self.sf.begin() as s:
            row = self._get(s, ref)
            version = (s.scalar(select(func.max(DocumentRow.version)).where(
                DocumentRow.application_id == row.id)) or 0) + 1
            for kind, content in (("cv", cv), ("cover_letter", letter)):
                row.documents.append(DocumentRow(kind=kind, version=version, content=content,
                                                 guardrail=report.model_dump()))
            current = ApplicationStatus(row.status)
            if current not in _PREPARABLE:
                raise ApplicationError(
                    f"Lamaran sudah berstatus '{current.value}'; dokumen tidak bisa disiapkan ulang"
                )
            if current == ApplicationStatus.APPROVED:  # dokumen baru → persetujuan lama batal
                row.approval_token_hash = row.approved_at = None
                check_transition(current, ApplicationStatus.READY_TO_APPLY)
                current = ApplicationStatus.READY_TO_APPLY
            if current in (ApplicationStatus.SAVED, ApplicationStatus.INTERESTED):
                check_transition(current, ApplicationStatus.PREPARING)
                current = ApplicationStatus.PREPARING
            target = (ApplicationStatus.READY_TO_APPLY if report.ok
                      else ApplicationStatus.PREPARING)
            if current != target:
                check_transition(current, target)
                current = target
            row.status = current.value
            self._event(row, "documents_prepared", "system",
                        {"version": version, "guardrail_ok": report.ok})
        has_placeholder = PLACEHOLDER_MARK in letter
        return PreparedDocs(version=version, guardrail=report, has_placeholder=has_placeholder)

    def latest_documents(self, ref: str) -> dict[str, DocumentRow]:
        with self.sf() as s:
            row = self._get(s, ref)
            latest: dict[str, DocumentRow] = {}
            for d in row.documents:
                if d.kind not in latest or d.version > latest[d.kind].version:
                    latest[d.kind] = d
            return latest

    def approve(self, ref: str, actor: str = "user") -> str:
        """Setujui dokumen terbaru. Mengembalikan token sekali pakai (hanya hash yang disimpan)."""
        if actor != "user":
            raise ApprovalError("Persetujuan hanya boleh diberikan oleh pengguna, bukan agen")
        with self.sf.begin() as s:
            row = self._get(s, ref)
            if ApplicationStatus(row.status) == ApplicationStatus.PREPARING:
                latest_p: dict[str, DocumentRow] = {}
                for d in row.documents:
                    if d.kind not in latest_p or d.version > latest_p[d.kind].version:
                        latest_p[d.kind] = d
                for d in latest_p.values():
                    if not d.guardrail.get("ok", True):
                        issues = {k: v for k, v in d.guardrail.items()
                                  if k.startswith(("unsupported_", "review_")) and v}
                        raise ApplicationError(
                            f"Dokumen {d.kind} punya klaim tidak didukung/tak terverifikasi: {issues}. "
                            "Perbaiki dokumen (update-doc) lalu coba lagi")
            if ApplicationStatus(row.status) != ApplicationStatus.READY_TO_APPLY:
                raise ApplicationError(
                    f"Status saat ini '{row.status}'. Persetujuan hanya dari 'ready_to_apply' "
                    f"(jalankan: jobhunter application prepare {ref})"
                )
            latest = {}
            for d in row.documents:
                if d.kind not in latest or d.version > latest[d.kind].version:
                    latest[d.kind] = d
            if not latest:
                raise ApplicationError("Belum ada dokumen. Jalankan prepare dulu")
            for d in latest.values():
                if not d.guardrail.get("ok", False):
                    raise ApplicationError(
                        f"Dokumen {d.kind} punya klaim tidak didukung: {d.guardrail}. "
                        "Perbaiki profil/dokumen lalu prepare ulang"
                    )
                if PLACEHOLDER_MARK in d.content:
                    raise ApplicationError(
                        f"Dokumen {d.kind} masih berisi placeholder '{PLACEHOLDER_MARK}...'. "
                        "Lengkapi teksnya terlebih dahulu (jobhunter application edit)"
                    )
            token, token_hash = new_approval_token()
            check_transition(ApplicationStatus(row.status), ApplicationStatus.APPROVED)
            row.status = ApplicationStatus.APPROVED.value
            row.approval_token_hash, row.approved_at = token_hash, utcnow()
            self._event(row, "approved", "user")
            return token

    def update_document(self, ref: str, kind: str, content: str,
                        attest_claims: Iterable[str] = ()) -> int:
        """Pengguna menyunting dokumen → versi baru, guardrail diulang atas TEKS hasil suntingan,
        persetujuan lama batal. ``attest_claims`` hanya menghapus klaim *tak pasti* (review_required)
        dan dicatat di audit; klaim yang bertentangan dengan profil tetap memblokir."""
        _, profile = self.store.get_profile()
        _, job = self.store.get_job(ref)
        attest = list(attest_claims)
        vocab = set(SKILL_VOCABULARY) | set(job.required_skills) | set(job.preferred_skills)
        report = check_document(content, profile, vocab, known_entities=[job.company_name], attested=attest)
        with self.sf.begin() as s:
            row = self._get(s, ref)
            version = max((d.version for d in row.documents if d.kind == kind), default=0) + 1
            row.documents.append(DocumentRow(kind=kind, version=version, content=content,
                                             guardrail=report.model_dump()))
            current = ApplicationStatus(row.status)
            if current == ApplicationStatus.APPROVED:  # dokumen berubah → persetujuan batal
                row.approval_token_hash = row.approved_at = None
                check_transition(current, ApplicationStatus.READY_TO_APPLY)
                current = ApplicationStatus.READY_TO_APPLY
            if current in (ApplicationStatus.READY_TO_APPLY, ApplicationStatus.PREPARING):
                latest: dict[str, DocumentRow] = {}
                for d in row.documents:
                    if d.kind not in latest or d.version > latest[d.kind].version:
                        latest[d.kind] = d
                all_ok = all(d.guardrail.get("ok", False) for d in latest.values())
                target = ApplicationStatus.READY_TO_APPLY if all_ok else ApplicationStatus.PREPARING
                if target != current:
                    check_transition(current, target)
                    current = target
            row.status = current.value
            payload = {"kind": kind, "version": version, "guardrail_ok": report.ok}
            if report.attested_claims:
                payload["attested_claims"] = report.attested_claims
            self._event(row, "document_edited", "user", payload)
            return version

    def mark_applied(self, ref: str, token: str, method: str = "manual") -> None:
        """Catat bahwa pengguna SUDAH mengirim lamaran sendiri. Wajib token persetujuan sah."""
        with self.sf.begin() as s:
            row = self._get(s, ref)
            if ApplicationStatus(row.status) != ApplicationStatus.APPROVED:
                raise ApprovalError("Lamaran belum disetujui. Jalankan: jobhunter application approve " + ref)
            if not verify_token(token, row.approval_token_hash):
                raise ApprovalError("Token persetujuan tidak valid")
            check_transition(ApplicationStatus(row.status), ApplicationStatus.APPLIED)
            row.status = ApplicationStatus.APPLIED.value
            row.applied_at, row.submission_method = utcnow(), method
            row.approval_token_hash = None  # sekali pakai
            self._event(row, "applied", "user", {"method": method})

    def set_status(self, ref: str, target: ApplicationStatus, note: str = "") -> None:
        if target in (ApplicationStatus.APPROVED, ApplicationStatus.APPLIED):
            raise ApprovalError("Gunakan 'approve' dan 'mark-applied' untuk status ini (ada approval gate)")
        with self.sf.begin() as s:
            row = self._get(s, ref)
            check_transition(ApplicationStatus(row.status), target)
            row.status = target.value
            if note:
                row.notes = (row.notes + "\n" + note).strip()
            self._event(row, "status_changed", "user", {"to": target.value, "note": note})

    def info(self, ref: str) -> dict:
        with self.sf() as s:
            row = self._get(s, ref)
            return {
                "status": row.status, "mode": row.mode, "applied_at": row.applied_at,
                "method": row.submission_method, "notes": row.notes,
                "events": [(e.occurred_at, e.event_type, e.actor) for e in row.events],
                "doc_versions": sorted({(d.kind, d.version) for d in row.documents}),
            }

    def list_applications(self) -> list[tuple[str, str, str, str]]:
        """Daftar (ref, judul, perusahaan, status) semua lamaran, urut ref."""
        with self.sf() as s:
            rows = list(s.execute(
                select(JobRow.ref, JobRow.data, ApplicationRow.status)
                .join(ApplicationRow, ApplicationRow.job_id == JobRow.id).order_by(JobRow.ref)))
        return [(ref, data.get("title", ""), data.get("company_name", ""), status)
                for ref, data, status in rows]

    def stats(self) -> dict:
        with self.sf() as s:
            rows = list(s.scalars(select(ApplicationRow)))
        counts: dict[str, int] = {}
        for r in rows:
            counts[r.status] = counts.get(r.status, 0) + 1
        applied_total = sum(counts.get(k, 0) for k in
                            ("applied", "assessment", "interview", "offer", "accepted", "rejected"))
        progressed = sum(counts.get(k, 0) for k in ("assessment", "interview", "offer", "accepted"))
        return {
            "total": len(rows), "by_status": counts, "applied_total": applied_total,
            "response_rate": (progressed / applied_total) if applied_total else None,
        }
