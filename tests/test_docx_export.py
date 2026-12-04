from __future__ import annotations

from docx import Document

from jobhunter.core.services.documents import build_cv, markdown_to_docx


def test_cv_exported_to_docx(tmp_path, profile, job):
    out = tmp_path / "cv.docx"
    markdown_to_docx(build_cv(profile, job), out)
    doc = Document(str(out))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "Budi Santoso" in text and "Python" in text
    assert "**" not in text and "# " not in text


def test_bold_and_bullets(tmp_path):
    out = tmp_path / "x.docx"
    markdown_to_docx("## Judul\n**tebal** biasa\n- butir satu\n", out)
    doc = Document(str(out))
    paras = doc.paragraphs
    assert paras[0].text == "Judul"
    assert paras[1].runs[0].bold is True and paras[1].text == "tebal biasa"
    assert paras[2].style.name == "List Bullet"
