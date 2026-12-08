"""Verifikasi lowongan: status URL, tanda expired, dan skor kesegaran.

Prinsip: URL yang hidup hanya menghasilkan ``URL_ALIVE``. ``SOURCE_CONFIRMED`` hanya datang dari
sumber resmi (API/feed) dan tidak pernah diturunkan oleh pengecekan URL biasa.
"""

from __future__ import annotations

import re
from datetime import datetime

from jobhunter.core.domain.models import JobListing, JobStatus, VerificationStatus, utcnow

_EXPIRED_RE = re.compile(
    "|".join([
        r"no longer (accepting|available)", r"position (has been )?filled", r"job (is )?closed",
        r"this job has expired", r"posting (has )?expired", r"applications? (are )?closed",
        r"lowongan (telah|sudah) (ditutup|berakhir)", r"tidak lagi menerima",
    ]),
    re.IGNORECASE,
)


def looks_expired(text: str) -> bool:
    return bool(_EXPIRED_RE.search(text or ""))


def freshness_score(
    published_at: datetime | None,
    now: datetime | None = None,
    half_life_days: float = 30.0,
) -> float | None:
    """0..1, meluruh eksponensial menurut umur. ``None`` bila tanggal terbit tidak diketahui."""
    if published_at is None:
        return None
    now = now or utcnow()
    age_days = max(0.0, (now - published_at).total_seconds() / 86400)
    return round(0.5 ** (age_days / half_life_days), 4)


def apply_url_check(
    job: JobListing,
    http_status: int | None,
    body_text: str = "",
    *,
    error: str | None = None,
    now: datetime | None = None,
) -> JobListing:
    """Terapkan hasil pengecekan URL ke lowongan; mengembalikan salinan baru dengan bukti."""
    now = now or utcnow()
    evidence = {**job.verification_evidence, "checked_at": now.isoformat(), "http_status": http_status}
    status, vstatus = job.status, job.verification_status

    if error is not None:
        # Gagal menjangkau URL: tandai tautan bermasalah, tetapi jangan menyimpulkan lowongan expired.
        evidence["error"] = error
        vstatus = VerificationStatus.BROKEN
    elif http_status in (404, 410):
        status, vstatus = JobStatus.REMOVED, VerificationStatus.BROKEN
    elif http_status is not None and http_status >= 500:
        evidence["note"] = "Server error sementara; status lowongan tidak disimpulkan."
    elif http_status is not None and 200 <= http_status < 400:
        if looks_expired(body_text):
            status, vstatus = JobStatus.EXPIRED, VerificationStatus.EXPIRED
            evidence["expired_text"] = True
        else:
            status = JobStatus.ACTIVE
            if vstatus != VerificationStatus.SOURCE_CONFIRMED:
                vstatus = VerificationStatus.URL_ALIVE

    if job.expires_at is not None and job.expires_at < now:
        status, vstatus = JobStatus.EXPIRED, VerificationStatus.EXPIRED
        evidence["expired_by_date"] = job.expires_at.isoformat()

    return job.model_copy(update={
        "status": status,
        "verification_status": vstatus,
        "verification_evidence": evidence,
        "last_checked_at": now,
        "freshness_score": freshness_score(job.published_at, now),
    })


def apply_blocked_url(job: JobListing, reason: str, *, now: datetime | None = None) -> JobListing:
    """URL ditolak kebijakan keamanan (mis. alamat privat). Ini BUKAN bukti lowongan rusak/expired:
    status verifikasi tidak diubah, hanya dicatat sebagai bukti agar pengguna tahu URL tidak diperiksa."""
    now = now or utcnow()
    evidence = {**job.verification_evidence, "checked_at": now.isoformat(), "blocked_by_policy": reason}
    return job.model_copy(update={"verification_evidence": evidence, "last_checked_at": now})
