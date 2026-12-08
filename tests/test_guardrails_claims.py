"""Guardrail harus memeriksa klaim yang benar-benar ada di TEKS dokumen, bukan hanya input pemanggil."""

from __future__ import annotations

import pytest

from jobhunter.core.domain.guardrails import check_document
from jobhunter.core.domain.models import CandidateProfile, Education, Experience
from jobhunter.core.domain.skills_vocab import SKILL_VOCABULARY
from jobhunter.core.services.applications import ApplicationError
from jobhunter.core.services.documents import build_cv

VOCAB = set(SKILL_VOCABULARY)


@pytest.fixture
def rich(profile) -> CandidateProfile:
    return profile.model_copy(update={
        "summary": "Meningkatkan kecepatan query sebesar 40% pada layanan internal.",
        "certifications": ["AWS Cloud Practitioner"],
        "experiences": [Experience(company="Acme", title="Backend Intern", start_year=2024, end_year=2025,
                                   description="Membangun API dengan Python.", skills=["python"])],
        "education": [Education(institution="Univ Contoh", degree="S1", field="Informatika", end_year=2026)],
    })


def _cv(rich, job):
    return build_cv(rich, job)


def test_generated_cv_passes_all_claim_checks(rich, job):
    r = check_document(_cv(rich, job), rich, VOCAB, known_entities=[job.company_name])
    assert r.ok, r


def test_edited_cv_with_unsupported_employer_is_detected_from_text(rich, job):
    text = _cv(rich, job).replace("Backend Intern — Acme", "Backend Intern — Google")
    r = check_document(text, rich, VOCAB)
    assert not r.ok and "Google" in r.unsupported_companies


def test_edited_cv_with_unsupported_certification(rich, job):
    text = _cv(rich, job).replace("- AWS Cloud Practitioner\n",
                                   "- AWS Cloud Practitioner\n- AWS Solutions Architect Professional\n")
    r = check_document(text, rich, VOCAB)
    assert not r.ok and any("Solutions Architect" in c for c in r.unsupported_certifications)


def test_supported_certification_passes(rich, job):
    assert check_document(_cv(rich, job), rich, VOCAB).unsupported_certifications == []


def test_inflated_dates_are_detected(rich, job):
    text = _cv(rich, job).replace("(2024–2025)", "(2020–2025)")
    r = check_document(text, rich, VOCAB)
    assert not r.ok and any("2020" in x for x in r.unsupported_periods)


def test_end_year_changed_to_present_is_detected(rich, job):
    text = _cv(rich, job).replace("(2024–2025)", "(2024–sekarang)")
    assert not check_document(text, rich, VOCAB).ok


def test_inflated_job_title_is_detected(rich, job):
    text = _cv(rich, job).replace("Backend Intern — Acme", "Senior Backend Engineer — Acme")
    r = check_document(text, rich, VOCAB)
    assert not r.ok and r.unsupported_titles


def test_unsupported_metric_is_detected_but_profile_metric_passes(rich, job):
    assert check_document(_cv(rich, job), rich, VOCAB).unsupported_metrics == []  # 40% ada di profil
    text = _cv(rich, job) + "\nMenaikkan pendapatan 300% dan melayani 2 juta pengguna.\n"
    r = check_document(text, rich, VOCAB)
    assert not r.ok and r.unsupported_metrics


def test_unsupported_education_is_detected(rich, job):
    text = _cv(rich, job).replace("Univ Contoh", "Massachusetts Institute of Technology")
    r = check_document(text, rich, VOCAB)
    assert not r.ok and r.unsupported_education


def test_prose_employment_claim_with_unknown_company_requires_review(rich, job):
    letter = "Saya pernah bekerja sebagai engineer di Tokopedia selama dua tahun."
    r = check_document(letter, rich, VOCAB)
    assert not r.ok and any("Tokopedia" in x for x in r.review_required)  # fail closed untuk klaim tak pasti


def test_prose_claim_about_known_company_or_target_job_passes(rich, job):
    letter = "Saat ini saya bekerja sebagai Backend Intern di Acme. Saya tertarik pada posisi ini di Acme."
    assert check_document(letter, rich, VOCAB, known_entities=["Acme"]).ok


def test_attestation_clears_review_item_but_not_proven_unsupported(rich, job):
    letter = "Saya pernah bekerja sebagai engineer di Tokopedia."
    r = check_document(letter, rich, VOCAB, attested=["Tokopedia"])
    assert r.ok and r.attested_claims == ["Tokopedia"]
    fake = _cv(rich, job).replace("Backend Intern — Acme", "Backend Intern — Google")
    assert not check_document(fake, rich, VOCAB, attested=["Google"]).ok  # kontradiksi profil: tidak bisa di-attest


def test_evidence_references_for_supported_claims(rich, job):
    r = check_document(_cv(rich, job), rich, VOCAB)
    assert r.evidence.get("company:acme") == "experiences[0]"
    assert r.evidence.get("certification:aws cloud practitioner") == "certifications[0]"


def test_legacy_kwargs_still_work(rich):
    r = check_document("x", rich, set(), claimed_companies=["Google"], claimed_certifications=["Foo"])
    assert r.unsupported_companies == ["Google"] and r.unsupported_certifications == ["Foo"]


# ---------------------------------------------------------------- jalur layanan (edit pengguna)
def _prepared(apps, store, rich, job):
    store.save_profile(rich)
    ref, _ = store.upsert_job(job)
    apps.prepare(ref)
    return ref


def test_user_edit_with_fake_employer_blocks_approval(apps, store, rich, job):
    ref = _prepared(apps, store, rich, job)
    cv = apps.latest_documents(ref)["cv"].content.replace("— Acme", "— Google")
    apps.update_document(ref, "cv", cv)
    assert apps.info(ref)["status"] == "preparing"  # turun dari ready_to_apply
    with pytest.raises(ApplicationError):
        apps.approve(ref)


def test_fixing_the_edit_restores_ready_status(apps, store, rich, job):
    ref = _prepared(apps, store, rich, job)
    good = apps.latest_documents(ref)["cv"].content
    apps.update_document(ref, "cv", good.replace("— Acme", "— Google"))
    apps.update_document(ref, "cv", good)
    assert apps.info(ref)["status"] == "ready_to_apply"


def test_attest_claims_on_update_document_is_audited(apps, store, rich, job):
    ref = _prepared(apps, store, rich, job)
    letter = apps.latest_documents(ref)["cover_letter"].content.replace(
        "[Tambahkan", "Saya bekerja sebagai engineer di Tokopedia. [Tambahkan", 1)
    apps.update_document(ref, "cover_letter", letter)
    assert apps.info(ref)["status"] == "preparing"
    apps.update_document(ref, "cover_letter", letter, attest_claims=["Tokopedia"])
    doc = apps.latest_documents(ref)["cover_letter"]
    assert doc.guardrail["ok"] and doc.guardrail["attested_claims"] == ["Tokopedia"]
    assert any(e[1] == "document_edited" for e in apps.info(ref)["events"])
