"""Scoring kecocokan yang transparan dan dapat dikonfigurasi.

Setiap komponen menghasilkan skor 0..1 atau ``None`` (data tidak tersedia). Komponen ``None``
dikecualikan dan bobot sisanya dinormalisasi ulang. Hard filter menghasilkan *blocker*, bukan
sekadar pengurangan skor. Tidak ada LLM yang menentukan angka akhir.
"""

from __future__ import annotations

import math

from jobhunter.core.domain.models import (
    CandidateProfile,
    ComponentScore,
    Eligibility,
    JobListing,
    MatchResult,
    WorkArrangement,
)
from jobhunter.core.domain.normalize import extract_skills, normalize_skill, normalize_text

DEFAULT_WEIGHTS: dict[str, float] = {
    "skills": 0.35,
    "title": 0.15,
    "experience": 0.15,
    "education": 0.05,
    "location": 0.15,
    "salary": 0.05,
    "language": 0.05,
}
# Kunci lama dari konfigurasi versi <=0.4: kelayakan kini dilaporkan terpisah dari skor relevansi.
LEGACY_IGNORED_WEIGHTS = frozenset({"work_authorization"})

_DEGREE_LEVEL = {
    "sma": 1, "smk": 1, "high school": 1,
    "d3": 2, "diploma": 2, "associate": 2,
    "s1": 3, "bachelor": 3, "sarjana": 3, "bsc": 3, "d4": 3,
    "s2": 4, "master": 4, "magister": 4, "msc": 4,
    "s3": 5, "phd": 5, "doctor": 5, "doktor": 5,
}


class InvalidWeights(ValueError):
    """Konfigurasi ``scoring_weights`` tidak valid."""


def validate_weights(weights: dict | None) -> dict[str, float]:
    """Bobot efektif (default + override), atau InvalidWeights dengan pesan yang bisa ditindaklanjuti."""
    merged = dict(DEFAULT_WEIGHTS)
    valid = ", ".join(DEFAULT_WEIGHTS)
    for key, val in (weights or {}).items():
        if key in LEGACY_IGNORED_WEIGHTS:
            continue
        if key not in DEFAULT_WEIGHTS:
            raise InvalidWeights(
                f"scoring_weights: kunci '{key}' tidak dikenal. Kunci valid: {valid}")
        if isinstance(val, bool) or not isinstance(val, int | float) or not math.isfinite(val) or val < 0:
            raise InvalidWeights(f"scoring_weights.{key}: harus angka hingga >= 0, bukan {val!r}")
        merged[key] = float(val)
    if sum(merged.values()) <= 0:
        raise InvalidWeights("scoring_weights: total bobot harus > 0 (minimal satu komponen positif)")
    return merged


def _degree_level(text: str) -> int | None:
    t = normalize_text(text)
    best = None
    for key, level in _DEGREE_LEVEL.items():
        if key in t.split() or (len(key) > 3 and key in t):
            best = max(best or 0, level)
    return best


def _skills(profile: CandidateProfile, job: JobListing) -> tuple[ComponentScore, list[str], list[str]]:
    mine = {normalize_skill(s) for s in profile.skills}
    for exp in profile.experiences:
        mine |= {normalize_skill(s) for s in exp.skills}
    required = {normalize_skill(s) for s in job.required_skills}
    preferred = {normalize_skill(s) for s in job.preferred_skills}
    if not required and not preferred:
        # Coba ekstrak dari deskripsi memakai skill milik kandidat sebagai kosakata (konservatif).
        required = set(extract_skills(job.description, mine)) if job.description else set()
        if not required:
            return ComponentScore(name="skills", score=None, weight=0,
                                  detail="Lowongan tidak mencantumkan skill terstruktur."), [], []
    matched_req = sorted(required & mine)
    missing_req = sorted(required - mine)
    matched_pref = sorted(preferred & mine)
    if required:
        base = len(matched_req) / len(required)
        if preferred:
            base = 0.8 * base + 0.2 * (len(matched_pref) / len(preferred))
    else:
        base = len(matched_pref) / len(preferred)
    detail = f"{len(matched_req)}/{len(required)} skill wajib cocok"
    if preferred:
        detail += f", {len(matched_pref)}/{len(preferred)} skill preferensi"
    return (ComponentScore(name="skills", score=round(base, 4), weight=0, detail=detail),
            sorted(set(matched_req) | set(matched_pref)), missing_req)


def _title(profile: CandidateProfile, job: JobListing) -> ComponentScore:
    if not profile.desired_roles:
        return ComponentScore(name="title", score=None, weight=0, detail="Posisi incaran belum diisi.")
    jt = set(normalize_text(job.title).split())
    best = 0.0
    for role in profile.desired_roles:
        rt = set(normalize_text(role).split())
        if rt:
            best = max(best, len(rt & jt) / len(rt))
    return ComponentScore(name="title", score=round(best, 4), weight=0,
                          detail=f"Kemiripan kata judul dengan posisi incaran: {best:.0%}")


def _experience(profile: CandidateProfile, job: JobListing) -> ComponentScore:
    if job.min_experience_years is None:
        return ComponentScore(name="experience", score=None, weight=0,
                              detail="Syarat pengalaman tidak dicantumkan.")
    have, need = profile.total_experience_years, job.min_experience_years
    if need <= 0 or have >= need:
        return ComponentScore(name="experience", score=1.0, weight=0,
                              detail=f"Pengalaman {have:g} th memenuhi syarat {need:g} th.")
    return ComponentScore(name="experience", score=round(have / need, 4), weight=0,
                          detail=f"Pengalaman {have:g} th, diminta {need:g} th.")


def _education(profile: CandidateProfile, job: JobListing) -> ComponentScore:
    need = _degree_level(job.education_requirement) if job.education_requirement else None
    if need is None:
        return ComponentScore(name="education", score=None, weight=0,
                              detail="Syarat pendidikan tidak dicantumkan.")
    levels = [lv for e in profile.education if (lv := _degree_level(e.degree)) is not None]
    if not levels:
        return ComponentScore(name="education", score=None, weight=0,
                              detail="Jenjang pendidikan kandidat belum diisi.")
    ok = max(levels) >= need
    return ComponentScore(name="education", score=1.0 if ok else 0.5, weight=0,
                          detail="Jenjang pendidikan memenuhi syarat." if ok
                          else "Jenjang pendidikan di bawah syarat.")


def _location(profile: CandidateProfile, job: JobListing) -> ComponentScore:
    arr = job.work_arrangement
    prefs = set(profile.work_arrangements)
    if arr == WorkArrangement.REMOTE and (not prefs or WorkArrangement.REMOTE in prefs):
        return ComponentScore(name="location", score=1.0, weight=0, detail="Remote sesuai preferensi.")
    if arr == WorkArrangement.UNKNOWN and not job.location and not job.country:
        return ComponentScore(name="location", score=None, weight=0,
                              detail="Lokasi lowongan tidak diketahui.")
    countries = {normalize_text(c) for c in profile.preferred_countries}
    locs = {normalize_text(c) for c in profile.preferred_locations}
    jc, jl = normalize_text(job.country), normalize_text(job.location)
    if arr != WorkArrangement.UNKNOWN and prefs and arr not in prefs:
        return ComponentScore(name="location", score=0.3, weight=0,
                              detail=f"Pola kerja {arr.value} tidak termasuk preferensi.")
    if (jl and any(p and p in jl for p in locs)) or (jc and jc in countries):
        return ComponentScore(name="location", score=1.0, weight=0, detail="Lokasi sesuai preferensi.")
    if not locs and not countries:
        return ComponentScore(name="location", score=None, weight=0, detail="Preferensi lokasi belum diisi.")
    if profile.relocation_ok:
        return ComponentScore(name="location", score=0.6, weight=0,
                              detail="Di luar preferensi, tetapi bersedia relokasi.")
    return ComponentScore(name="location", score=0.2, weight=0, detail="Lokasi di luar preferensi.")


def _salary(profile: CandidateProfile, job: JobListing) -> ComponentScore:
    top = job.salary_max or job.salary_min
    if top is None or profile.salary_min is None:
        return ComponentScore(name="salary", score=None, weight=0, detail="Data gaji tidak lengkap.")
    if job.currency and profile.currency and job.currency != profile.currency:
        return ComponentScore(name="salary", score=None, weight=0,
                              detail=f"Mata uang berbeda ({job.currency} vs {profile.currency}); "
                                     "tidak dibandingkan.")
    if top >= profile.salary_min:
        return ComponentScore(name="salary", score=1.0, weight=0, detail="Rentang gaji memenuhi harapan.")
    return ComponentScore(name="salary", score=round(top / profile.salary_min, 4), weight=0,
                          detail="Gaji maksimum di bawah harapan.")


def _language(profile: CandidateProfile, job: JobListing) -> ComponentScore:
    if not job.language_requirement:
        return ComponentScore(name="language", score=None, weight=0,
                              detail="Syarat bahasa tidak dicantumkan.")
    mine = {normalize_text(x) for x in profile.languages}
    need = {normalize_text(x) for x in job.language_requirement}
    hit = len(need & mine) / len(need)
    return ComponentScore(name="language", score=round(hit, 4), weight=0,
                          detail=f"{len(need & mine)}/{len(need)} bahasa yang diminta dikuasai.")


def assess_eligibility(profile: CandidateProfile, job: JobListing) -> tuple[Eligibility, str, str | None]:
    """Kelayakan legal bekerja → (status, penjelasan, blocker). Murni dari izin kerja yang DIDEKLARASIKAN.

    Preferensi negara dan status remote tidak pernah dianggap izin kerja. Bila ragu → UNKNOWN.
    """
    if not job.country:
        return (Eligibility.UNKNOWN,
                "Negara perekrut/pemberi kerja tidak diketahui; kelayakan tidak dapat ditentukan.", None)
    if not profile.work_authorizations:
        return (Eligibility.UNKNOWN,
                "Izin kerja legal belum dideklarasikan di profil (work_authorizations).", None)
    auth = {normalize_text(c) for c in profile.work_authorizations}
    if normalize_text(job.country) in auth:
        return Eligibility.ELIGIBLE, f"Izin kerja terdeklarasi mencakup {job.country}.", None
    remote = job.work_arrangement == WorkArrangement.REMOTE
    if job.visa_sponsorship.value == "yes" or remote:
        why = "ada sponsor visa" if job.visa_sponsorship.value == "yes" else "pekerjaan remote lintas negara"
        return (Eligibility.EMPLOYER_CONFIRMATION_REQUIRED,
                f"Tidak ada izin kerja terdeklarasi untuk {job.country}; {why}. "
                "Konfirmasikan ke perusahaan sebelum melamar.", None)
    blocker = (f"Tidak ada izin kerja untuk {job.country} dan sponsor visa "
               f"{'tidak tersedia' if job.visa_sponsorship.value == 'no' else 'tidak diketahui'}.")
    return Eligibility.INELIGIBLE, blocker, blocker


_ELIGIBILITY_SCORE = {Eligibility.ELIGIBLE: 1.0, Eligibility.EMPLOYER_CONFIRMATION_REQUIRED: 0.5,
                      Eligibility.INELIGIBLE: 0.0, Eligibility.UNKNOWN: None}


def score_job(
    job: JobListing,
    profile: CandidateProfile,
    weights: dict[str, float] | None = None,
    *,
    job_ref: str | None = None,
) -> MatchResult:
    w = validate_weights(weights)
    skills_c, matched, missing = _skills(profile, job)
    elig, elig_note, blocker = assess_eligibility(profile, job)
    # Komponen informatif saja (bobot 0): kelayakan tidak menaikkan/menurunkan skor relevansi.
    auth_c = ComponentScore(name="work_authorization", score=_ELIGIBILITY_SCORE[elig], weight=0,
                            detail=elig_note)
    comps = [skills_c, _title(profile, job), _experience(profile, job), _education(profile, job),
             _location(profile, job), _salary(profile, job), _language(profile, job), auth_c]
    comps = [c.model_copy(update={"weight": w.get(c.name, 0.0)}) for c in comps]
    active = [c for c in comps if c.score is not None and c.weight > 0]
    total_weight = sum(c.weight for c in active)
    total = 100 * sum(c.score * c.weight for c in active) / total_weight if total_weight else 0.0

    reasons_apply, reasons_low = [], []
    for c in comps:
        if c.score is None:
            reasons_low.append(f"{c.name}: {c.detail} (dikecualikan dari skor)")
        elif c.score >= 0.8:
            reasons_apply.append(f"{c.name}: {c.detail}")
        elif c.score < 0.5:
            reasons_low.append(f"{c.name}: {c.detail}")
    if missing:
        reasons_low.append("Skill wajib belum dimiliki: " + ", ".join(missing))
    return MatchResult(
        job_ref=job_ref or f"{job.source}:{job.external_id}",
        total=round(total, 1),
        components=comps,
        blockers=[blocker] if blocker else [],
        eligibility=elig,
        eligibility_note=elig_note,
        matched_skills=matched,
        missing_skills=missing,
        reasons_apply=reasons_apply,
        reasons_low=reasons_low,
    )
