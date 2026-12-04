from __future__ import annotations

import json

import pytest

from jobhunter.core.domain.models import Experience
from jobhunter.core.domain.states import (
    ApplicationMode,
    ApplicationStatus,
    ApprovalError,
    TransitionError,
)
from jobhunter.core.services.applications import ApplicationError


@pytest.fixture
def ref(store, profile, job):
    store.save_profile(profile)
    return store.upsert_job(job)[0]


def _ready(apps, ref):
    """Siapkan dokumen lalu isi placeholder cover letter seperti yang dilakukan pengguna."""
    apps.prepare(ref)
    letter = apps.latest_documents(ref)["cover_letter"].content
    cleaned = "\n".join(ln for ln in letter.splitlines() if not ln.startswith("[Tambahkan"))
    apps.update_document(ref, "cover_letter", cleaned + "\nAlasan pribadi saya: tertarik pada produk Anda.\n")
    # update_document tidak mengubah status READY_TO_APPLY, tetapi dokumen sekarang bebas placeholder.


def test_prepare_creates_docs_and_ready_status(apps, ref):
    res = apps.prepare(ref)
    assert res.guardrail.ok and res.version == 1 and res.has_placeholder
    assert apps.info(ref)["status"] == "ready_to_apply"
    docs = apps.latest_documents(ref)
    assert set(docs) == {"cv", "cover_letter"}


def test_cv_only_contains_profile_facts(apps, ref, profile):
    apps.prepare(ref)
    cv = apps.latest_documents(ref)["cv"].content
    assert "Budi Santoso" in cv
    assert "kubernetes" not in cv.lower()  # skill lowongan yang tidak dimiliki tidak boleh muncul


def test_cv_puts_job_relevant_skills_first(apps, store, profile, job):
    reordered = profile.model_copy(update={"skills": ["Git", "Photoshop", "Python"]})
    store.save_profile(reordered)
    ref = store.upsert_job(job)[0]
    apps.prepare(ref)
    line = next(ln for ln in apps.latest_documents(ref)["cv"].content.splitlines() if "Photoshop" in ln)
    assert line.index("Python") < line.index("Git") < line.index("Photoshop")


def test_cannot_approve_with_placeholder(apps, ref):
    apps.prepare(ref)
    with pytest.raises(ApplicationError, match="placeholder"):
        apps.approve(ref)


def test_cannot_approve_before_prepare(apps, ref):
    apps.create(ref)
    with pytest.raises(ApplicationError):
        apps.approve(ref)


def test_agent_cannot_approve(apps, ref):
    _ready(apps, ref)
    with pytest.raises(ApprovalError, match="pengguna"):
        apps.approve(ref, actor="agent")


def test_full_happy_path(apps, ref):
    _ready(apps, ref)
    token = apps.approve(ref)
    assert apps.info(ref)["status"] == "approved"
    apps.mark_applied(ref, token, method="website perusahaan")
    info = apps.info(ref)
    assert info["status"] == "applied" and info["method"] == "website perusahaan" and info["applied_at"]
    kinds = [k for _, k, _ in info["events"]]
    assert kinds[0] == "created" and "approved" in kinds and kinds[-1] == "applied"


def test_mark_applied_without_approval_is_rejected(apps, ref):
    _ready(apps, ref)
    with pytest.raises(ApprovalError, match="belum disetujui"):
        apps.mark_applied(ref, "token-apa-saja")
    assert apps.info(ref)["status"] == "ready_to_apply"


def test_wrong_token_is_rejected(apps, ref):
    _ready(apps, ref)
    apps.approve(ref)
    with pytest.raises(ApprovalError, match="tidak valid"):
        apps.mark_applied(ref, "token-salah")
    assert apps.info(ref)["status"] == "approved"


def test_token_is_single_use(apps, ref):
    _ready(apps, ref)
    token = apps.approve(ref)
    apps.mark_applied(ref, token)
    with pytest.raises(ApprovalError):
        apps.mark_applied(ref, token)


def test_set_status_cannot_bypass_gate(apps, ref):
    _ready(apps, ref)
    for target in (ApplicationStatus.APPROVED, ApplicationStatus.APPLIED):
        with pytest.raises(ApprovalError):
            apps.set_status(ref, target)


def test_editing_document_revokes_approval(apps, ref):
    _ready(apps, ref)
    token = apps.approve(ref)
    apps.update_document(ref, "cv", "# Budi Santoso\nPython\n")
    assert apps.info(ref)["status"] == "ready_to_apply"
    with pytest.raises(ApprovalError):
        apps.mark_applied(ref, token)


def test_reprepare_revokes_approval_and_bumps_version(apps, ref):
    _ready(apps, ref)
    apps.approve(ref)
    res = apps.prepare(ref)
    assert res.version >= 2 and apps.info(ref)["status"] == "ready_to_apply"


def test_unsupported_claim_blocks_approval(apps, ref):
    _ready(apps, ref)
    apps.update_document(ref, "cv", "# Budi\nSaya ahli Kubernetes dan Rust.\n")
    latest = apps.latest_documents(ref)["cv"]
    assert not latest.guardrail["ok"]
    with pytest.raises(ApplicationError, match="tidak didukung"):
        apps.approve(ref)


def test_version_history_kept(apps, ref):
    _ready(apps, ref)
    versions = {v for k, v in apps.info(ref)["doc_versions"] if k == "cover_letter"}
    assert versions == {1, 2}


def test_no_duplicate_application_per_job(apps, ref):
    a, b = apps.create(ref), apps.create(ref)
    assert a == b


def test_automation_modes_not_implemented(apps, ref):
    for mode in (ApplicationMode.ASSISTED, ApplicationMode.AUTHORIZED):
        with pytest.raises(ApplicationError, match="belum diimplementasikan"):
            apps.prepare(ref, mode)


def test_tracker_transitions_after_applied(apps, ref):
    _ready(apps, ref)
    apps.mark_applied(ref, apps.approve(ref))
    apps.set_status(ref, ApplicationStatus.INTERVIEW, note="HR call")
    apps.set_status(ref, ApplicationStatus.OFFER)
    with pytest.raises(TransitionError):
        apps.set_status(ref, ApplicationStatus.SAVED)
    assert "HR call" in apps.info(ref)["notes"]


def test_stats_response_rate(apps, store, profile, job):
    store.save_profile(profile)
    r1 = store.upsert_job(job)[0]
    r2 = store.upsert_job(job.model_copy(update={"external_id": "2", "title": "Backend Engineer"}))[0]
    for r in (r1, r2):
        _ready(apps, r)
        apps.mark_applied(r, apps.approve(r))
    apps.set_status(r1, ApplicationStatus.INTERVIEW)
    s = apps.stats()
    assert s["applied_total"] == 2 and s["response_rate"] == 0.5


def test_stats_empty_has_no_rate(apps):
    assert apps.stats()["response_rate"] is None


def test_fabricated_experience_company_blocked(apps, store, profile, job):
    """Guardrail membandingkan klaim perusahaan dengan profil; klaim palsu tidak lolos."""
    from jobhunter.core.domain.guardrails import check_document

    fake = profile.model_copy(update={"experiences": [Experience(company="Acme", title="Intern")]})
    assert not check_document("x", fake, set(), claimed_companies=["Google"]).ok


def test_audit_log_written_without_token(apps, store, profile, job):
    from sqlalchemy import select

    from jobhunter.infra.db.models import AuditRow

    store.save_profile(profile)
    ref, _ = store.upsert_job(job)
    apps.prepare(ref)
    apps.update_document(ref, "cover_letter", "Saya tertarik. Skill: python.")
    token = apps.approve(ref)
    apps.mark_applied(ref, token)
    with store.sf() as s:
        rows = s.scalars(select(AuditRow)).all()
    actions = [r.action for r in rows]
    assert "approved" in actions and "applied" in actions
    assert token not in json.dumps([r.details for r in rows])
