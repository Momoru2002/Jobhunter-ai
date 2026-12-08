"""Guardrail anti-fabrikasi untuk dokumen hasil generate atau hasil suntingan pengguna.

Klaim DIEKSTRAK DARI TEKS dokumen lalu dicocokkan dengan master profile:

* skill (kosakata dikenal), perusahaan, jabatan, periode, pendidikan, sertifikasi, metrik angka;
* klaim pekerjaan dalam prosa bebas ("bekerja sebagai X di Y") yang tidak dapat dipetakan ke profil
  → ``review_required`` (fail closed). Pengguna boleh meng-*attest* klaim yang TIDAK PASTI ini secara
  eksplisit (tercatat di audit); klaim yang terbukti bertentangan dengan profil tidak bisa di-attest.

Batasan jujur: ini pemindaian pola konservatif, bukan verifikasi fakta penuh. Tidak adanya temuan
bukan bukti bahwa dokumen benar; hanya berarti tidak ada klaim terdeteksi yang bertentangan dengan profil.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from pydantic import BaseModel, Field

from jobhunter.core.domain.models import CandidateProfile
from jobhunter.core.domain.normalize import extract_skills, normalize_skill, normalize_text


class GuardrailReport(BaseModel):
    ok: bool = True
    unsupported_skills: list[str] = Field(default_factory=list)
    unsupported_companies: list[str] = Field(default_factory=list)
    unsupported_certifications: list[str] = Field(default_factory=list)
    unsupported_titles: list[str] = Field(default_factory=list)
    unsupported_periods: list[str] = Field(default_factory=list)
    unsupported_education: list[str] = Field(default_factory=list)
    unsupported_metrics: list[str] = Field(default_factory=list)
    review_required: list[str] = Field(default_factory=list)  # tak dapat diverifikasi; butuh attest
    attested_claims: list[str] = Field(default_factory=list)
    evidence: dict[str, str] = Field(default_factory=dict)  # klaim -> rujukan bukti di profil


_HEADING = re.compile(r"^#{1,4}\s*(?P<title>.+?)\s+[—–-]\s+(?P<company>.+?)\s*\((?P<period>[^)]*)\)\s*$")
_PERIOD = re.compile(r"^\s*(?P<s>\d{4}|\?)\s*[–—-]\s*(?P<e>\d{4}|sekarang|now|present)\s*$", re.I)
_SECTION = re.compile(r"^##\s+(?P<name>.+?)\s*$")
_METRIC = re.compile(r"\b\d+(?:[.,]\d+)?\s?(?:%|persen\b|x\b|juta\b|ribu\b|jt\b|million\b|k\b|ms\b"
                     r"|users?\b|pengguna\b)", re.I)
# "Node.js" boleh; titik akhir kalimat tidak ikut
_TOKEN = r"[A-Z][\w&\-]*(?:\.[\w&\-]+)*"
_PROPER = rf"{_TOKEN}(?:\s+{_TOKEN})*"
_EMPLOY_ID = re.compile(
    rf"\b(?:bekerja|magang|bergabung|menjabat|berkarier)\b[^.\n]*?\bdi\s+(?P<c>{_PROPER})")
_EMPLOY_EN = re.compile(
    rf"\b(?:worked|working|interned|employed|joined)\b[^.\n]*?\b(?:at|for|with)\s+(?P<c>{_PROPER})")


def _profile_skills(profile: CandidateProfile) -> set[str]:
    skills = {normalize_skill(s) for s in profile.skills}
    for exp in profile.experiences:
        skills |= {normalize_skill(s) for s in exp.skills}
    return skills


def _compact(text: str) -> str:
    return re.sub(r"\s+", "", text.lower().replace(",", "."))


def _profile_corpus(profile: CandidateProfile) -> str:
    parts = [profile.summary, profile.headline] + [e.description for e in profile.experiences]
    return _compact(" ".join(parts))


def _dedupe(items: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(items))


def check_document(
    text: str,
    profile: CandidateProfile,
    vocabulary: Iterable[str],
    claimed_companies: Iterable[str] = (),
    claimed_certifications: Iterable[str] = (),
    *,
    known_entities: Iterable[str] = (),
    attested: Iterable[str] = (),
) -> GuardrailReport:
    """Periksa dokumen terhadap profil.

    ``known_entities``: nama tambahan yang sah disebut (mis. perusahaan lowongan yang dilamar).
    ``attested``: klaim tak pasti yang dinyatakan benar oleh pengguna (hanya menghapus ``review_required``).
    """
    vocab = {normalize_skill(v) for v in vocabulary}
    mine = _profile_skills(profile)
    # Nama entitas terverifikasi (sertifikasi/perusahaan/institusi di profil) bukan klaim skill:
    # "AWS Cloud Practitioner" yang sah tidak boleh memicu skill "aws" yang tidak dimiliki.
    scan = text
    for name in [*profile.certifications, *(e.company for e in profile.experiences),
                 *(e.institution for e in profile.education)]:
        if name:
            scan = re.sub(re.escape(name), " ", scan, flags=re.I)
    unsupported_skills = [s for s in extract_skills(scan, vocab) if s not in mine]

    companies = {normalize_text(e.company): i for i, e in enumerate(profile.experiences)}
    certs = {normalize_text(c): i for i, c in enumerate(profile.certifications)}
    institutions = {normalize_text(e.institution): i for i, e in enumerate(profile.education)
                    if e.institution}
    known = set(companies) | set(institutions) | {normalize_text(k) for k in known_entities if k}
    evidence: dict[str, str] = {}

    bad_companies = [c for c in claimed_companies if normalize_text(c) not in companies]
    bad_certs = [c for c in claimed_certifications if normalize_text(c) not in certs]
    bad_titles: list[str] = []
    bad_periods: list[str] = []
    bad_education: list[str] = []

    section = ""
    for line in text.splitlines():
        stripped = line.strip()
        if (m := _SECTION.match(stripped)):
            section = normalize_text(m.group("name"))
            continue
        if (m := _HEADING.match(stripped)) and not stripped.startswith("# "):
            company, title, period = m.group("company").strip(), m.group("title").strip(), m.group("period")
            idx = companies.get(normalize_text(company))
            if idx is None:
                bad_companies.append(company)
                continue
            evidence[f"company:{normalize_text(company)}"] = f"experiences[{idx}]"
            exps = [e for e in profile.experiences if normalize_text(e.company) == normalize_text(company)]
            if not any(normalize_text(e.title) == normalize_text(title) for e in exps):
                bad_titles.append(f"{title} — {company}")
            pm = _PERIOD.match(period)
            if pm and not any(_period_matches(pm, e) for e in exps):
                bad_periods.append(f"{company} ({period.strip()})")
        elif stripped.startswith(("- ", "* ")):
            item = stripped[2:].strip()
            if section == "sertifikasi":
                key = normalize_text(item)
                if key in certs:
                    evidence[f"certification:{key}"] = f"certifications[{certs[key]}]"
                else:
                    bad_certs.append(item)
            elif section == "pendidikan":
                norm = normalize_text(item)
                hit = next((i for i, e in enumerate(profile.education) if _education_matches(norm, e)), None)
                if hit is None:
                    bad_education.append(item)
                else:
                    evidence[f"education:{norm}"] = f"education[{hit}]"

    corpus = _profile_corpus(profile)
    bad_metrics = [m.group(0).strip() for m in _METRIC.finditer(text) if _compact(m.group(0)) not in corpus]

    review: list[str] = []
    for pattern in (_EMPLOY_ID, _EMPLOY_EN):
        for m in pattern.finditer(text):
            entity = m.group("c").strip()
            ne = normalize_text(entity)
            if not any(k and re.search(rf"(?<!\w){re.escape(k)}(?!\w)", ne) for k in known):
                review.append(entity)
    attested_norm = {normalize_text(a): a for a in attested}
    attested_hit = [a for a in _dedupe(review) if normalize_text(a) in attested_norm]
    review_left = [r for r in _dedupe(review) if normalize_text(r) not in attested_norm]

    bad_companies, bad_certs = _dedupe(bad_companies), _dedupe(bad_certs)
    fields = dict(
        unsupported_skills=unsupported_skills, unsupported_companies=bad_companies,
        unsupported_certifications=bad_certs, unsupported_titles=_dedupe(bad_titles),
        unsupported_periods=_dedupe(bad_periods), unsupported_education=_dedupe(bad_education),
        unsupported_metrics=_dedupe(bad_metrics),
    )
    return GuardrailReport(
        ok=not (any(fields.values()) or review_left),
        review_required=review_left, attested_claims=attested_hit, evidence=evidence, **fields,
    )


def _period_matches(pm: re.Match[str], exp) -> bool:
    s, e = pm.group("s"), pm.group("e").lower()
    if s != "?" and exp.start_year is not None and int(s) != exp.start_year:
        return False
    if s != "?" and exp.start_year is None:
        return False
    if e in ("sekarang", "now", "present"):
        return exp.end_year is None
    return exp.end_year is not None and int(e) == exp.end_year


def _education_matches(norm_item: str, edu) -> bool:
    """Bullet pendidikan sah bila SEMUA bagian terisi (institusi, jenjang, bidang) dari satu entri profil
    muncul di dalamnya; jenjang/bidang yang diubah pengguna (mis. S1 → S3) tidak lolos."""
    parts = [normalize_text(x) for x in (edu.institution, edu.degree, edu.field) if x]
    return bool(parts) and all(re.search(rf"(?<!\w){re.escape(p)}(?!\w)", norm_item) for p in parts)
