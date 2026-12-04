"""Parser CV berbasis heuristik (tanpa LLM). Hasilnya DRAF yang wajib diperiksa pengguna.

Mendukung PDF (pypdf), DOCX (python-docx), TXT/MD. Ekstraksi hanya untuk hal yang bisa
dikenali dengan andal: email, skill dari kosakata, tahun pendidikan/gelar sederhana, bahasa.
Pengalaman kerja TIDAK ditebak otomatis; pengguna melengkapinya di profile.yaml.
"""

from __future__ import annotations

import re
from pathlib import Path

from jobhunter.core.domain.models import CandidateProfile, Education
from jobhunter.core.domain.normalize import extract_skills
from jobhunter.core.domain.skills_vocab import SKILL_VOCABULARY

MAX_BYTES = 10 * 1024 * 1024
_MAGIC = {".pdf": b"%PDF-", ".docx": b"PK\x03\x04"}
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_DEGREE = re.compile(
    r"\b(S1|S2|S3|D3|D4|Bachelor(?:'s)?|Master(?:'s)?|Sarjana|Magister|Diploma|PhD)\b[^\n]{0,80}",
    re.IGNORECASE,
)
_LANGS = ["indonesia", "english", "inggris", "mandarin", "japanese", "jepang", "german", "jerman",
          "arabic", "arab", "malay", "melayu"]
_LANG_CANON = {"inggris": "english", "jepang": "japanese", "jerman": "german", "arab": "arabic",
               "melayu": "malay"}


class CVParseError(Exception):
    pass


def read_text(path: Path) -> str:
    path = Path(path)
    if not path.exists():
        raise CVParseError(f"File tidak ditemukan: {path}")
    if path.stat().st_size > MAX_BYTES:
        raise CVParseError("File terlalu besar (maks 10 MB)")
    ext = path.suffix.lower()
    if ext not in {".pdf", ".docx", ".txt", ".md"}:
        raise CVParseError(
            f"Format {ext or '(tanpa ekstensi)'} tidak didukung. Gunakan PDF, DOCX, TXT, atau MD"
        )
    head = path.read_bytes()[:8]
    if ext in _MAGIC and not head.startswith(_MAGIC[ext]):
        raise CVParseError(f"Isi file tidak cocok dengan ekstensi {ext}")
    if ext == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise CVParseError("Butuh paket pypdf: pip install 'jobhunter-ai[docs]'") from exc
        text = "\n".join((p.extract_text() or "") for p in PdfReader(str(path)).pages)
        if not text.strip():
            raise CVParseError("PDF tidak berisi teks (mungkin hasil scan). OCR belum didukung")
        return text
    if ext == ".docx":
        try:
            import docx
        except ImportError as exc:
            raise CVParseError("Butuh paket python-docx: pip install 'jobhunter-ai[docs]'") from exc
        return "\n".join(p.text for p in docx.Document(str(path)).paragraphs)
    return path.read_text(encoding="utf-8", errors="replace")


def parse_cv_text(text: str, fallback_name: str = "") -> CandidateProfile:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    name = fallback_name or (lines[0] if lines and len(lines[0]) <= 60 and "@" not in lines[0] else "")
    email = next(iter(_EMAIL.findall(text)), "")
    skills = sorted(extract_skills(text, SKILL_VOCABULARY))
    education = []
    for m in _DEGREE.finditer(text):
        education.append(Education(institution="", degree=m.group(1), field=m.group(0).strip()))
        if len(education) >= 3:
            break
    low = text.lower()
    langs = sorted({_LANG_CANON.get(x, x) for x in _LANGS if re.search(rf"\b{x}\b", low)})
    return CandidateProfile(name=name or "Nama belum terbaca", email=email, skills=skills,
                            education=education, languages=langs)


def parse_cv_file(path: Path) -> CandidateProfile:
    return parse_cv_text(read_text(path))
