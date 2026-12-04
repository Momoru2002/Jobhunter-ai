"""Pembuat CV & cover letter berbasis template.

Tidak memakai LLM: dokumen hanya menyusun ulang fakta dari master profile (skill yang relevan
dengan lowongan ditaruh di depan). Karena tidak ada teks yang dikarang, hasilnya pasti lolos
guardrail; guardrail tetap dijalankan sebagai pagar pengaman bagi pengembangan berikutnya (LLM).
"""

from __future__ import annotations

from jobhunter.core.domain.models import CandidateProfile, JobListing
from jobhunter.core.domain.normalize import normalize_skill


def _ordered_skills(profile: CandidateProfile, job: JobListing) -> list[str]:
    wanted = {normalize_skill(s) for s in job.required_skills + job.preferred_skills}
    first = [s for s in profile.skills if normalize_skill(s) in wanted]
    rest = [s for s in profile.skills if normalize_skill(s) not in wanted]
    return first + rest


def build_cv(profile: CandidateProfile, job: JobListing) -> str:
    out = [f"# {profile.name}"]
    contact = " | ".join(x for x in [profile.email] if x)
    if contact:
        out.append(contact)
    if profile.headline:
        out.append(f"\n**{profile.headline}**")
    if profile.summary:
        out += ["\n## Ringkasan", profile.summary]
    skills = _ordered_skills(profile, job)
    if skills:
        out += ["\n## Keterampilan", ", ".join(skills)]
    if profile.experiences:
        out.append("\n## Pengalaman")
        for e in profile.experiences:
            period = f"{e.start_year or '?'}–{e.end_year or 'sekarang'}"
            out.append(f"### {e.title} — {e.company} ({period})")
            if e.description:
                out.append(e.description)
    if profile.education:
        out.append("\n## Pendidikan")
        for ed in profile.education:
            bits = [b for b in (ed.degree, ed.field, ed.institution) if b]
            out.append("- " + ", ".join(bits) + (f" ({ed.end_year})" if ed.end_year else ""))
    if profile.certifications:
        out += ["\n## Sertifikasi"] + [f"- {c}" for c in profile.certifications]
    if profile.languages:
        out += ["\n## Bahasa", ", ".join(profile.languages)]
    return "\n".join(out) + "\n"


def build_cover_letter(profile: CandidateProfile, job: JobListing) -> str:
    have = {normalize_skill(s) for s in profile.skills}
    relevant = [s for s in job.required_skills + job.preferred_skills if normalize_skill(s) in have]
    lines = [
        f"Kepada Tim Rekrutmen {job.company_name},",
        "",
        f"Saya tertarik pada posisi {job.title} di {job.company_name}.",
    ]
    if relevant:
        lines.append(f"Keterampilan saya yang relevan dengan posisi ini: {', '.join(relevant)}.")
    if profile.experiences:
        e = profile.experiences[0]
        lines.append(f"Saat ini/terakhir saya bekerja sebagai {e.title} di {e.company}.")
    elif profile.education:
        ed = profile.education[0]
        lines.append("Latar belakang pendidikan saya: " + ", ".join(
            b for b in (ed.degree, ed.field, ed.institution) if b) + ".")
    lines += ["", "[Tambahkan alasan pribadi Anda tertarik pada perusahaan ini — bagian ini sengaja "
              "dikosongkan agar tidak dikarang.]", "", "Hormat saya,", profile.name, ""]
    return "\n".join(lines)


def markdown_to_docx(markdown: str, path) -> None:
    """Tulis dokumen Markdown sederhana (judul, daftar, teks tebal) ke file DOCX.

    Membutuhkan ``python-docx`` (extra ``docs``). Hanya menata ulang teks yang sudah ada.
    """
    try:
        from docx import Document
    except ImportError as exc:  # pragma: no cover - tergantung instalasi
        raise RuntimeError("Ekspor DOCX butuh python-docx: pip install 'jobhunter-ai[docs]'") from exc

    def add_runs(par, text: str) -> None:
        for i, part in enumerate(text.split("**")):
            if part:
                par.add_run(part).bold = bool(i % 2)

    doc = Document()
    for line in markdown.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            level = min(len(stripped) - len(stripped.lstrip("#")), 4)
            doc.add_heading(stripped.lstrip("#").strip(), level=level)
        elif stripped.startswith(("- ", "* ")):
            add_runs(doc.add_paragraph(style="List Bullet"), stripped[2:])
        else:
            add_runs(doc.add_paragraph(), stripped)
    doc.save(str(path))
