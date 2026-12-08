"""Model domain: lowongan, profil kandidat, hasil verifikasi, hasil match."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


def utcnow() -> datetime:
    return datetime.now(UTC)


class WorkArrangement(StrEnum):
    REMOTE = "remote"
    HYBRID = "hybrid"
    ONSITE = "onsite"
    UNKNOWN = "unknown"


class JobStatus(StrEnum):
    ACTIVE = "active"
    EXPIRED = "expired"
    REMOVED = "removed"
    UNKNOWN = "unknown"


class VerificationStatus(StrEnum):
    """Status verifikasi eksplisit. URL hidup BUKAN berarti terverifikasi penuh."""

    UNVERIFIED = "unverified"
    URL_ALIVE = "url_alive"
    SOURCE_CONFIRMED = "source_confirmed"
    BROKEN = "broken"
    EXPIRED = "expired"


class VisaSponsorship(StrEnum):
    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


class Eligibility(StrEnum):
    """Kelayakan legal bekerja — terpisah dari relevansi pekerjaan. Tidak pernah ditebak positif."""

    ELIGIBLE = "eligible"
    INELIGIBLE = "ineligible"
    EMPLOYER_CONFIRMATION_REQUIRED = "employer_confirmation_required"
    UNKNOWN = "unknown"


class JobListing(BaseModel):
    """Struktur standar lowongan setelah normalisasi."""

    source: str
    external_id: str
    title: str
    company_name: str
    description: str = ""
    application_url: str = ""
    canonical_url: str = ""
    company_website: str = ""
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    employment_type: str = ""
    work_arrangement: WorkArrangement = WorkArrangement.UNKNOWN
    location: str = ""
    country: str = ""
    salary_min: float | None = None
    salary_max: float | None = None
    currency: str = ""
    min_experience_years: float | None = None
    education_requirement: str = ""
    language_requirement: list[str] = Field(default_factory=list)
    visa_sponsorship: VisaSponsorship = VisaSponsorship.UNKNOWN
    published_at: datetime | None = None
    expires_at: datetime | None = None
    fetched_at: datetime = Field(default_factory=utcnow)
    last_checked_at: datetime | None = None
    status: JobStatus = JobStatus.UNKNOWN
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED
    verification_evidence: dict = Field(default_factory=dict)
    freshness_score: float | None = None

    @field_validator("title", "company_name")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("tidak boleh kosong")
        return v


class Experience(BaseModel):
    company: str
    title: str
    start_year: int | None = None
    end_year: int | None = None
    description: str = ""
    skills: list[str] = Field(default_factory=list)

    @property
    def years(self) -> float:
        if self.start_year is None:
            return 0.0
        end = self.end_year or utcnow().year
        return float(max(0, end - self.start_year))


class Education(BaseModel):
    institution: str
    degree: str = ""  # mis. "S1", "Bachelor", "Diploma"
    field: str = ""
    end_year: int | None = None


class CandidateProfile(BaseModel):
    """Master profile. Satu-satunya sumber fakta yang boleh dipakai dokumen hasil generate."""

    name: str
    email: str = ""
    headline: str = ""
    summary: str = ""
    skills: list[str] = Field(default_factory=list)
    experiences: list[Experience] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    desired_roles: list[str] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)
    preferred_countries: list[str] = Field(default_factory=list)
    work_arrangements: list[WorkArrangement] = Field(default_factory=list)
    salary_min: float | None = None
    currency: str = ""
    residence_country: str = ""  # tempat tinggal saat ini; BUKAN bukti izin kerja
    # Negara tempat kandidat berhak bekerja secara legal (warga negara/izin kerja/visa), dideklarasikan
    # eksplisit oleh pengguna. Jangan diisi dari preferred_countries atau dari status remote.
    work_authorizations: list[str] = Field(default_factory=list)
    relocation_ok: bool = False

    @property
    def total_experience_years(self) -> float:
        return sum(e.years for e in self.experiences)


class ComponentScore(BaseModel):
    name: str
    score: float | None  # 0..1, None = data tidak tersedia (komponen dikecualikan)
    weight: float
    detail: str


class MatchResult(BaseModel):
    """Skor kecocokan — BUKAN probabilitas diterima."""

    job_ref: str
    total: float  # 0..100
    components: list[ComponentScore]
    blockers: list[str] = Field(default_factory=list)
    eligibility: Eligibility = Eligibility.UNKNOWN
    eligibility_note: str = ""
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    reasons_apply: list[str] = Field(default_factory=list)
    reasons_low: list[str] = Field(default_factory=list)
    disclaimer: str = "Skor kecocokan berdasarkan data yang tersedia, bukan prediksi diterima kerja."
