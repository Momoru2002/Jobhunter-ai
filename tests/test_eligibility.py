"""Izin kerja legal ≠ negara pilihan ≠ remote (audit P1). Eligibility tidak pernah ditebak positif."""

from __future__ import annotations

import pytest

from jobhunter.core.domain.models import Eligibility, VisaSponsorship, WorkArrangement
from jobhunter.core.domain.scoring import assess_eligibility, score_job


def _job(job, **kw):
    return job.model_copy(update=kw)


def test_remote_job_abroad_does_not_bypass_authorization(job, profile):
    j = _job(job, country="Germany", work_arrangement=WorkArrangement.REMOTE)
    r = score_job(j, profile)
    assert r.eligibility == Eligibility.EMPLOYER_CONFIRMATION_REQUIRED
    assert r.eligibility != Eligibility.ELIGIBLE
    assert "Germany" in r.eligibility_note


def test_remote_job_without_country_is_unknown_not_eligible(job, profile):
    j = _job(job, country="", work_arrangement=WorkArrangement.REMOTE)
    assert score_job(j, profile).eligibility == Eligibility.UNKNOWN


def test_preferred_countries_alone_never_confer_authorization(job, profile):
    p = profile.model_copy(update={"work_authorizations": [], "preferred_countries": ["indonesia"]})
    r = score_job(job, p)  # job.country == Indonesia, sesuai preferensi, tetapi izin kerja tidak dideklarasikan
    assert r.eligibility == Eligibility.UNKNOWN
    assert not r.blockers


def test_declared_authorization_matches_country(job, profile):
    assert score_job(job, profile).eligibility == Eligibility.ELIGIBLE


def test_onsite_abroad_without_sponsorship_is_ineligible_with_blocker(job, profile):
    j = _job(job, work_arrangement=WorkArrangement.ONSITE, country="Germany",
             visa_sponsorship=VisaSponsorship.UNKNOWN)
    r = score_job(j, profile)
    assert r.eligibility == Eligibility.INELIGIBLE and r.blockers


def test_visa_sponsorship_requires_employer_confirmation_not_eligible(job, profile):
    j = _job(job, work_arrangement=WorkArrangement.ONSITE, country="Germany",
             visa_sponsorship=VisaSponsorship.YES)
    r = score_job(j, profile)
    assert r.eligibility == Eligibility.EMPLOYER_CONFIRMATION_REQUIRED and not r.blockers


def test_eligibility_does_not_change_relevance_score(job, profile):
    """Relevansi dan kelayakan dilaporkan terpisah: total sama, apa pun status izin kerja."""
    base = score_job(job, profile).total
    other = score_job(_job(job, country="Germany", work_arrangement=WorkArrangement.ONSITE), profile)
    nowhere = score_job(job, profile.model_copy(update={"work_authorizations": []}))
    assert nowhere.total == base
    assert other.eligibility == Eligibility.INELIGIBLE


def test_legacy_work_authorization_weight_is_ignored_not_error(job, profile):
    assert score_job(job, profile, {"work_authorization": 5.0}).total == score_job(job, profile).total


def test_assess_eligibility_is_pure_and_returns_triplet(job, profile):
    state, note, blocker = assess_eligibility(profile, job)
    assert state == Eligibility.ELIGIBLE and note and blocker is None


def test_residence_country_is_separate_field(profile):
    p = profile.model_copy(update={"residence_country": "indonesia"})
    assert p.residence_country == "indonesia" and p.work_authorizations == ["indonesia"]


@pytest.mark.parametrize("val", ["eligible", "ineligible", "employer_confirmation_required", "unknown"])
def test_eligibility_values_are_stable_strings(val):
    assert Eligibility(val).value == val
