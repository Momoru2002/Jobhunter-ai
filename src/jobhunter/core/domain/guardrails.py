"""Guardrail anti-fabrikasi untuk dokumen hasil generate.

Setiap klaim (skill, perusahaan, sertifikasi) di dokumen harus dapat dipetakan ke master profile.
Klaim tanpa sumber ditandai tidak didukung dan memblokir approval sampai pengguna menghapusnya.
"""

from __future__ import annotations

from collections.abc import Iterable

from pydantic import BaseModel, Field

from jobhunter.core.domain.models import CandidateProfile
from jobhunter.core.domain.normalize import extract_skills, normalize_skill, normalize_text


class GuardrailReport(BaseModel):
    ok: bool = True
    unsupported_skills: list[str] = Field(default_factory=list)
    unsupported_companies: list[str] = Field(default_factory=list)
    unsupported_certifications: list[str] = Field(default_factory=list)


def _profile_skills(profile: CandidateProfile) -> set[str]:
    skills = {normalize_skill(s) for s in profile.skills}
    for exp in profile.experiences:
        skills |= {normalize_skill(s) for s in exp.skills}
    return skills


def check_document(
    text: str,
    profile: CandidateProfile,
    vocabulary: Iterable[str],
    claimed_companies: Iterable[str] = (),
    claimed_certifications: Iterable[str] = (),
) -> GuardrailReport:
    """Periksa dokumen terhadap profil.

    ``vocabulary`` adalah kosakata skill yang dikenali; skill yang muncul di ``text`` tetapi tidak
    ada di profil dianggap klaim tanpa dukungan. Skill di luar kosakata tidak dapat diperiksa.
    """
    vocab = {normalize_skill(v) for v in vocabulary}
    mine = _profile_skills(profile)
    unsupported_skills = [s for s in extract_skills(text, vocab) if s not in mine]

    companies = {normalize_text(e.company) for e in profile.experiences}
    unsupported_companies = [c for c in claimed_companies if normalize_text(c) not in companies]

    certs = {normalize_text(c) for c in profile.certifications}
    unsupported_certs = [c for c in claimed_certifications if normalize_text(c) not in certs]

    return GuardrailReport(
        ok=not (unsupported_skills or unsupported_companies or unsupported_certs),
        unsupported_skills=unsupported_skills,
        unsupported_companies=unsupported_companies,
        unsupported_certifications=unsupported_certs,
    )
