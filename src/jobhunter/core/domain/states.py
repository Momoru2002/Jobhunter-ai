"""State machine lamaran + approval gate.

Aturan utama: status ``applied`` hanya bisa dicapai dari ``approved``, dan ``approved`` hanya
lewat token persetujuan yang dikeluarkan pengguna. Agen/MCP tidak bisa menyetujui sendiri.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from enum import StrEnum


class ApplicationStatus(StrEnum):
    SAVED = "saved"
    INTERESTED = "interested"
    PREPARING = "preparing"
    READY_TO_APPLY = "ready_to_apply"
    APPROVED = "approved"
    APPLIED = "applied"
    ASSESSMENT = "assessment"
    INTERVIEW = "interview"
    OFFER = "offer"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class ApplicationMode(StrEnum):
    MANUAL = "manual"
    ASSISTED = "assisted"
    AUTHORIZED = "authorized"


S = ApplicationStatus
TRANSITIONS: dict[ApplicationStatus, set[ApplicationStatus]] = {
    S.SAVED: {S.INTERESTED, S.PREPARING, S.WITHDRAWN},
    S.INTERESTED: {S.PREPARING, S.SAVED, S.WITHDRAWN},
    S.PREPARING: {S.READY_TO_APPLY, S.INTERESTED, S.WITHDRAWN},
    S.READY_TO_APPLY: {S.APPROVED, S.PREPARING, S.WITHDRAWN},
    S.APPROVED: {S.APPLIED, S.READY_TO_APPLY, S.WITHDRAWN},
    S.APPLIED: {S.ASSESSMENT, S.INTERVIEW, S.REJECTED, S.OFFER, S.WITHDRAWN},
    S.ASSESSMENT: {S.INTERVIEW, S.REJECTED, S.WITHDRAWN},
    S.INTERVIEW: {S.OFFER, S.REJECTED, S.WITHDRAWN},
    S.OFFER: {S.ACCEPTED, S.REJECTED, S.WITHDRAWN},
    S.ACCEPTED: set(),
    S.REJECTED: set(),
    S.WITHDRAWN: set(),
}


class TransitionError(Exception):
    """Perpindahan status tidak diizinkan."""


class ApprovalError(Exception):
    """Persetujuan tidak ada, tidak valid, atau sudah dipakai."""


def check_transition(current: ApplicationStatus, target: ApplicationStatus) -> None:
    if target not in TRANSITIONS[current]:
        allowed = ", ".join(sorted(s.value for s in TRANSITIONS[current])) or "(status akhir)"
        raise TransitionError(
            f"Tidak boleh pindah dari '{current.value}' ke '{target.value}'. Diizinkan: {allowed}"
        )


def new_approval_token() -> tuple[str, str]:
    """Kembalikan (token, hash). Hanya hash yang disimpan; token ditampilkan sekali ke pengguna."""
    token = secrets.token_urlsafe(24)
    return token, hash_token(token)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def verify_token(token: str, stored_hash: str | None) -> bool:
    if not token or not stored_hash:
        return False
    return hmac.compare_digest(hash_token(token), stored_hash)
