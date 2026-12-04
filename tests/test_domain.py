from __future__ import annotations

from datetime import timedelta

import pytest

from jobhunter.core.domain.dedup import group_duplicates, is_duplicate, similarity
from jobhunter.core.domain.guardrails import check_document
from jobhunter.core.domain.models import (
    JobListing,
    JobStatus,
    VerificationStatus,
    VisaSponsorship,
    WorkArrangement,
    utcnow,
)
from jobhunter.core.domain.normalize import (
    canonical_url,
    extract_skills,
    normalize_skill,
    strip_html,
)
from jobhunter.core.domain.scoring import score_job
from jobhunter.core.domain.skills_vocab import SKILL_VOCABULARY, skills_from_description
from jobhunter.core.domain.states import (
    ApplicationStatus,
    TransitionError,
    check_transition,
    new_approval_token,
    verify_token,
)
from jobhunter.core.domain.verification import apply_url_check, freshness_score, looks_expired


# ---------- normalisasi ----------
def test_canonical_url_strips_tracking_and_trailing_slash():
    a = canonical_url("https://Boards.Greenhouse.io/acme/jobs/1/?gh_src=x&utm_source=y#top")
    assert a == "https://boards.greenhouse.io/acme/jobs/1"


def test_strip_html_handles_escaped_markup():
    assert strip_html("&lt;p&gt;Hello &amp; <b>world</b>&lt;/p&gt;") == "Hello & world"


def test_skill_aliases_and_extraction():
    assert normalize_skill("JS") == "javascript"
    found = extract_skills("Kami butuh Node.js, C++ dan Python.", SKILL_VOCABULARY)
    assert {"node.js", "c++", "python"} <= set(found)


def test_extract_skills_no_substring_false_positive():
    assert "java" not in extract_skills("Kami memakai JavaScript saja", SKILL_VOCABULARY)


def test_skills_from_description_splits_required_and_preferred():
    req, pref = skills_from_description("Python and SQL required. Nice to have: Kubernetes.")
    assert "python" in req and "sql" in req
    assert pref == ["kubernetes"]


# ---------- dedup ----------
def _j(**kw):
    base = dict(source="a", external_id="1", title="Python Developer", company_name="Acme Inc",
                location="Jakarta")
    base.update(kw)
    return JobListing(**base)


def test_duplicate_same_url_across_sources():
    a = _j(source="a", application_url="https://x.com/job/1?utm_source=a")
    b = _j(source="b", external_id="9", title="Different", application_url="https://x.com/job/1")
    assert is_duplicate(a, b)


def test_duplicate_fuzzy_title_same_company():
    a = _j(source="a", title="Junior Python Developer")
    b = _j(source="b", external_id="2", title="Junior Python Developer (Remote)", company_name="ACME")
    assert similarity(a, b) > 0.8


def test_not_duplicate_different_company():
    a = _j(company_name="Acme")
    b = _j(source="b", external_id="2", company_name="Globex")
    assert not is_duplicate(a, b)


def test_group_duplicates():
    jobs = [_j(source="a", external_id="1"), _j(source="b", external_id="2"),
            _j(source="c", external_id="3", title="Accountant", company_name="Globex")]
    groups = group_duplicates(jobs)
    assert sorted(map(len, groups)) == [1, 2]


# ---------- scoring ----------
def test_score_is_transparent_and_bounded(job, profile):
    r = score_job(job, profile)
    assert 0 <= r.total <= 100
    assert {c.name for c in r.components} >= {"skills", "experience", "location"}
    assert r.missing_skills == []  # skill wajib semuanya dimiliki
    assert "bukan prediksi" in r.disclaimer


def test_missing_data_is_excluded_not_invented(job, profile):
    job = job.model_copy(update={"min_experience_years": None, "education_requirement": ""})
    r = score_job(job, profile)
    by = {c.name: c for c in r.components}
    assert by["experience"].score is None and by["education"].score is None
    assert any("dikecualikan" in x for x in r.reasons_low)


def test_missing_required_skill_lowers_score_and_is_listed(job, profile):
    job2 = job.model_copy(update={"required_skills": ["python", "rust", "go"]})
    r1, r2 = score_job(job, profile), score_job(job2, profile)
    assert r2.total < r1.total
    assert set(r2.missing_skills) == {"rust", "go"}


def test_work_authorization_blocker(job, profile):
    job2 = job.model_copy(update={"work_arrangement": WorkArrangement.ONSITE, "country": "Germany",
                                  "location": "Berlin", "visa_sponsorship": VisaSponsorship.NO})
    r = score_job(job2, profile)
    assert r.blockers and "Germany" in r.blockers[0]


def test_visa_sponsorship_softens_authorization(job, profile):
    job2 = job.model_copy(update={"work_arrangement": WorkArrangement.ONSITE, "country": "Germany",
                                  "visa_sponsorship": VisaSponsorship.YES})
    r = score_job(job2, profile)
    assert not r.blockers


def test_custom_weights_change_total(job, profile):
    base = score_job(job, profile).total
    heavy = score_job(job, profile, {"skills": 10.0}).total
    assert base != heavy


def test_salary_different_currency_not_converted(job, profile):
    job2 = job.model_copy(update={"salary_max": 5000, "currency": "USD"})
    sal = next(c for c in score_job(job2, profile).components if c.name == "salary")
    assert sal.score is None


# ---------- verifikasi ----------
def test_url_alive_is_not_fully_verified(job):
    out = apply_url_check(job, 200, "Apply now")
    assert out.verification_status == VerificationStatus.URL_ALIVE
    assert out.status == JobStatus.ACTIVE
    assert out.verification_evidence["http_status"] == 200


def test_404_marks_removed_and_broken(job):
    out = apply_url_check(job, 404)
    assert out.verification_status == VerificationStatus.BROKEN and out.status == JobStatus.REMOVED


def test_network_error_does_not_claim_expired(job):
    out = apply_url_check(job, None, error="timeout")
    assert out.status == JobStatus.UNKNOWN and out.verification_status == VerificationStatus.BROKEN


def test_expired_text_detected(job):
    assert looks_expired("Sorry, this job is closed")
    assert looks_expired("Lowongan telah ditutup")
    out = apply_url_check(job, 200, "This job has expired")
    assert out.status == JobStatus.EXPIRED


def test_source_confirmed_not_downgraded(job):
    j = job.model_copy(update={"verification_status": VerificationStatus.SOURCE_CONFIRMED})
    assert apply_url_check(j, 200).verification_status == VerificationStatus.SOURCE_CONFIRMED


def test_expires_at_in_past_forces_expired(job):
    j = job.model_copy(update={"expires_at": utcnow() - timedelta(days=1)})
    assert apply_url_check(j, 200).status == JobStatus.EXPIRED


def test_freshness_decays():
    now = utcnow()
    assert freshness_score(now, now) == 1.0
    assert freshness_score(now - timedelta(days=30), now) == 0.5
    assert freshness_score(None) is None


# ---------- state machine & token ----------
def test_cannot_skip_to_applied():
    with pytest.raises(TransitionError):
        check_transition(ApplicationStatus.READY_TO_APPLY, ApplicationStatus.APPLIED)
    with pytest.raises(TransitionError):
        check_transition(ApplicationStatus.SAVED, ApplicationStatus.APPLIED)


def test_final_states_have_no_exit():
    with pytest.raises(TransitionError):
        check_transition(ApplicationStatus.REJECTED, ApplicationStatus.INTERVIEW)


def test_token_hash_roundtrip():
    token, h = new_approval_token()
    assert verify_token(token, h)
    assert not verify_token("salah", h)
    assert not verify_token(token, None)
    assert token not in h


# ---------- guardrail ----------
def test_guardrail_blocks_unowned_skill(profile):
    r = check_document("Saya ahli Python dan Rust.", profile, SKILL_VOCABULARY)
    assert not r.ok and r.unsupported_skills == ["rust"]


def test_guardrail_blocks_fake_company_and_cert(profile):
    r = check_document("x", profile, set(), claimed_companies=["Google"],
                       claimed_certifications=["AWS SA Pro"])
    assert not r.ok and r.unsupported_companies == ["Google"] and r.unsupported_certifications


def test_guardrail_passes_supported_claims(profile):
    r = check_document("Python dan SQL di Acme", profile, SKILL_VOCABULARY,
                       claimed_companies=["Acme"])
    assert r.ok
