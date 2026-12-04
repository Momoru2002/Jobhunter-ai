from __future__ import annotations

import pytest

from jobhunter.adapters.parsers.cv_parser import CVParseError, parse_cv_file, parse_cv_text, read_text

from .conftest import FIXTURES


def test_parse_sample_cv():
    p = parse_cv_file(FIXTURES / "cv_sample.txt")
    assert p.name == "Budi Santoso" and p.email == "budi@example.com"
    assert {"python", "sql", "docker", "git", "fastapi", "javascript"} <= set(p.skills)
    assert "english" in p.languages
    assert p.education and p.education[0].degree.upper() == "S1"


def test_parser_does_not_invent_experience_or_certs():
    p = parse_cv_file(FIXTURES / "cv_sample.txt")
    assert p.experiences == [] and p.certifications == []


def test_only_skills_present_in_text_are_extracted():
    p = parse_cv_text("Jane\nI know Python only")
    assert p.skills == ["python"]


def test_rejects_unsupported_extension(tmp_path):
    f = tmp_path / "cv.exe"
    f.write_bytes(b"x")
    with pytest.raises(CVParseError, match="tidak didukung"):
        read_text(f)


def test_rejects_fake_pdf(tmp_path):
    f = tmp_path / "cv.pdf"
    f.write_bytes(b"not a pdf at all")
    with pytest.raises(CVParseError, match="tidak cocok"):
        read_text(f)


def test_rejects_fake_docx(tmp_path):
    f = tmp_path / "cv.docx"
    f.write_text("plain text pretending to be docx")
    with pytest.raises(CVParseError, match="tidak cocok"):
        read_text(f)


def test_rejects_oversized(tmp_path):
    f = tmp_path / "big.txt"
    f.write_bytes(b"a" * (10 * 1024 * 1024 + 1))
    with pytest.raises(CVParseError, match="terlalu besar"):
        read_text(f)


def test_missing_file(tmp_path):
    with pytest.raises(CVParseError, match="tidak ditemukan"):
        read_text(tmp_path / "nope.txt")


def test_docx_roundtrip(tmp_path):
    docx = pytest.importorskip("docx")
    d = docx.Document()
    d.add_paragraph("Siti Aminah")
    d.add_paragraph("siti@example.com")
    d.add_paragraph("Skill: Python, Docker")
    path = tmp_path / "cv.docx"
    d.save(path)
    p = parse_cv_file(path)
    assert p.name == "Siti Aminah" and {"python", "docker"} <= set(p.skills)
