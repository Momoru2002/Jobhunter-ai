from __future__ import annotations

from pathlib import Path

import typer

from jobhunter.core.domain.states import ApplicationMode, ApplicationStatus
from jobhunter.interfaces.cli.context import build_ctx, console, err_console, esc, handle_errors

app = typer.Typer(no_args_is_help=True)


@app.command()
@handle_errors
def prepare(
    ref: str,
    mode: ApplicationMode = typer.Option(ApplicationMode.MANUAL, "--mode",
                                         help="Saat ini hanya 'manual' yang tersedia."),
) -> None:
    """Buat CV dan cover letter dari profil (tanpa mengarang), lalu jalankan guardrail."""
    ctx = build_ctx()
    res = ctx.apps.prepare(ref, mode)
    g = res.guardrail
    console.print(f"[green]Dokumen versi {res.version} dibuat untuk {ref.upper()}.[/green]")
    if g.ok:
        console.print("Guardrail: [green]lolos[/green] — hanya memuat fakta dari profil Anda.")
    else:
        console.print("Guardrail: [red]ADA KLAIM TIDAK DIDUKUNG[/red]")
        for label, items in (("skill", g.unsupported_skills), ("perusahaan", g.unsupported_companies),
                             ("sertifikasi", g.unsupported_certifications), ("jabatan", g.unsupported_titles),
                             ("periode", g.unsupported_periods), ("pendidikan", g.unsupported_education),
                             ("angka/metrik", g.unsupported_metrics),
                             ("perlu konfirmasi Anda (--attest)", g.review_required)):
            if items:
                console.print(f"  - {label}: {esc(', '.join(items))}")
    if res.has_placeholder:
        console.print("[yellow]Cover letter punya bagian placeholder yang harus Anda isi sendiri.[/yellow]\n"
                      f"  jobhunter application export {ref.upper()} ./dokumen  → edit  → "
                      f"jobhunter application update-doc {ref.upper()} cover_letter ./dokumen/cover_letter.md")
    console.print(f"Tinjau: jobhunter application review {ref.upper()}")


@app.command()
@handle_errors
def review(ref: str) -> None:
    """Tampilkan dokumen versi terbaru."""
    docs = build_ctx().apps.latest_documents(ref)
    for kind, d in docs.items():
        console.rule(f"{kind} (v{d.version})")
        console.print(d.content, markup=False)


@app.command()
@handle_errors
def export(
    ref: str,
    directory: Path = typer.Argument(Path(".")),
    fmt: str = typer.Option("md", "--format", help="Format keluaran: md atau docx."),
) -> None:
    """Tulis dokumen terbaru ke folder (Markdown, atau DOCX dengan --format docx)."""
    if fmt not in ("md", "docx"):
        err_console.print("[red]Error:[/red] --format harus 'md' atau 'docx'")
        raise typer.Exit(1)
    docs = build_ctx().apps.latest_documents(ref)
    directory.mkdir(parents=True, exist_ok=True)
    for kind, d in docs.items():
        out = directory / f"{kind}.{fmt}"
        if fmt == "docx":
            from jobhunter.core.services.documents import markdown_to_docx

            markdown_to_docx(d.content, out)
        else:
            out.write_text(d.content, encoding="utf-8")
        console.print(f"{out}  (v{d.version})")


@app.command("update-doc")
@handle_errors
def update_doc(ref: str, kind: str = typer.Argument(..., help="cv atau cover_letter"),
               file: Path = typer.Argument(..., exists=True),
               attest: list[str] = typer.Option(
                   [], "--attest", help="Nyatakan bahwa klaim tak pasti ini benar (mis. nama perusahaan). "
                                        "Tercatat di audit; tidak berlaku untuk klaim yang bertentangan dengan profil.")
               ) -> None:
    """Simpan hasil suntingan Anda sebagai versi baru (guardrail dijalankan ulang)."""
    if kind not in ("cv", "cover_letter"):
        err_console.print("[red]kind harus 'cv' atau 'cover_letter'[/red]")
        raise typer.Exit(1)
    ctx = build_ctx()
    version = ctx.apps.update_document(ref, kind, file.read_text(encoding="utf-8"), attest_claims=attest)
    console.print(f"{kind} v{version} disimpan. Jika sebelumnya disetujui, persetujuan dibatalkan.")
    g = ctx.apps.latest_documents(ref)[kind].guardrail
    if not g.get("ok", True):
        console.print("[red]Guardrail: ada klaim tidak didukung/tak terverifikasi.[/red] "
                      f"Jalankan 'jobhunter application review {ref.upper()}' dan perbaiki, atau gunakan --attest "
                      "untuk klaim tak pasti yang memang benar.")
        for k, v in g.items():
            if k.startswith(("unsupported_", "review_")) and v:
                console.print(f"  - {k}: {esc(', '.join(v))}")


@app.command()
@handle_errors
def approve(ref: str, yes: bool = typer.Option(False, "--yes", help="Lewati prompt (Anda tetap bertanggung jawab).")) -> None:
    """Setujui dokumen terbaru. Menghasilkan token sekali pakai untuk `mark-applied`."""
    ctx = build_ctx()
    docs = ctx.apps.latest_documents(ref)
    console.print(f"Anda akan menyetujui: {esc(', '.join(f'{k} v{d.version}' for k, d in docs.items()))}")
    if not yes:
        typed = typer.prompt("Ketik SETUJU untuk menyetujui isi dokumen ini")
        if typed != "SETUJU":
            console.print("Dibatalkan.")
            raise typer.Exit(1)
    token = ctx.apps.approve(ref, actor="user")
    console.print("[green]Disetujui.[/green] Kirim lamaran sendiri lewat URL lowongan, lalu catat dengan:")
    # soft_wrap: jangan memotong baris, agar token tetap utuh dan mudah disalin di terminal sempit.
    console.print(f"  jobhunter application mark-applied {ref.upper()} --token {token}",
                  soft_wrap=True, markup=False, highlight=False)
    console.print("[dim]Token ini hanya tampil sekali dan hanya berlaku sekali.[/dim]")


@app.command("mark-applied")
@handle_errors
def mark_applied(ref: str, token: str = typer.Option(..., "--token"),
                 method: str = typer.Option("manual", "--method", help="Mis. website perusahaan, email.")) -> None:
    """Catat bahwa Anda SUDAH mengirim lamaran sendiri. JobHunter tidak mengirim apa pun."""
    build_ctx().apps.mark_applied(ref, token, method)
    console.print(f"{esc(ref.upper())} dicatat sebagai terkirim ({esc(method)}).")


@app.command("set-status")
@handle_errors
def set_status(ref: str, status: ApplicationStatus, note: str = typer.Option("", "--note")) -> None:
    """Ubah status pelacakan (assessment, interview, offer, rejected, ...)."""
    build_ctx().apps.set_status(ref, status, note)
    console.print(f"{ref.upper()} → {status.value}")


@app.command()
@handle_errors
def status(ref: str) -> None:
    """Status lamaran, versi dokumen, dan riwayat kejadian."""
    info = build_ctx().apps.info(ref)
    console.print(f"[bold]{ref.upper()}[/bold]  status: {info['status']}  mode: {info['mode']}")
    console.print(f"Dokumen: {esc(', '.join(f'{k} v{v}' for k, v in info['doc_versions']) or '-')}")
    if info["applied_at"]:
        console.print(f"Terkirim: {info['applied_at']:%Y-%m-%d %H:%M} ({esc(info['method'])})")
    for when, kind, actor in info["events"]:
        console.print(f"  {when:%Y-%m-%d %H:%M}  {kind}  [{actor}]")
