"""Deteksi duplikat: kunci eksak, lalu kemiripan fuzzy (judul + perusahaan + lokasi)."""

from __future__ import annotations

import hashlib
from difflib import SequenceMatcher

from jobhunter.core.domain.models import JobListing
from jobhunter.core.domain.normalize import canonical_url, normalize_text

FUZZY_THRESHOLD = 0.88


def exact_key(job: JobListing) -> str:
    return f"{job.source}:{job.external_id}"


def url_key(job: JobListing) -> str:
    url = canonical_url(job.application_url or job.canonical_url)
    return hashlib.sha256(url.encode()).hexdigest() if url else ""


def _company(job: JobListing) -> str:
    name = normalize_text(job.company_name)
    for suffix in (" inc", " ltd", " llc", " gmbh", " pt", " tbk", " corp", " co"):
        name = name.removesuffix(suffix)
    return name.strip()


def company_key(job: JobListing) -> str:
    """Kunci blocking: perusahaan ternormalisasi. Hanya lowongan berkunci sama yang dibandingkan fuzzy."""
    return _company(job)


def similarity(a: JobListing, b: JobListing) -> float:
    """0..1. Perusahaan harus sama persis (setelah normalisasi); judul dan lokasi dibandingkan fuzzy."""
    if _company(a) != _company(b):
        return 0.0
    title = SequenceMatcher(None, normalize_text(a.title), normalize_text(b.title)).ratio()
    la, lb = normalize_text(a.location), normalize_text(b.location)
    if la and lb:
        loc = SequenceMatcher(None, la, lb).ratio()
        return 0.75 * title + 0.25 * loc
    return title


def is_duplicate(a: JobListing, b: JobListing, threshold: float = FUZZY_THRESHOLD) -> bool:
    if exact_key(a) == exact_key(b):
        return True
    ka, kb = url_key(a), url_key(b)
    if ka and ka == kb:
        return True
    return similarity(a, b) >= threshold


def group_duplicates(jobs: list[JobListing], threshold: float = FUZZY_THRESHOLD) -> list[list[int]]:
    """Kelompokkan indeks lowongan yang duplikat (union-find sederhana)."""
    parent = list(range(len(jobs)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(jobs)):
        for j in range(i + 1, len(jobs)):
            if is_duplicate(jobs[i], jobs[j], threshold):
                parent[find(j)] = find(i)
    groups: dict[int, list[int]] = {}
    for i in range(len(jobs)):
        groups.setdefault(find(i), []).append(i)
    return list(groups.values())
