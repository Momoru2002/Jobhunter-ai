from __future__ import annotations

from pathlib import Path

import typer
import yaml

from jobhunter.adapters.parsers.cv_parser import parse_cv_file
from jobhunter.core.domain.models import CandidateProfile
from jobhunter.interfaces.cli.context import build_ctx, console, err_console, esc, handle_errors

app = typer.Typer(no_args_is_help=True)


def _summary(p: CandidateProfile) -> None:
    console.print(f"[bold]{esc(p.name)}[/bold]  {esc(p.email)}")
    console.print(f"Skill ({len(p.skills)}): {esc(', '.join(p.skills) or '-')}")
    console.print(f"Pendidikan: {esc(', '.join(e.degree or e.field for e in p.education) or '-')}")
    console.print(f"Pengalaman: {len(p.experiences)} entri ({p.total_experience_years:g} th)")
    console.print(f"Bahasa: {esc(', '.join(p.languages) or '-')}")
    console.print(f"Posisi dicari: {esc(', '.join(p.desired_roles) or '-')}")


@app.command("import")
@handle_errors
def import_cv(file: Path = typer.Argument(..., help="CV dalam PDF, DOCX, TXT, atau MD.")) -> None:
    """Baca CV dan buat DRAF profil. Periksa dan lengkapi lewat `profile export` + `profile load`."""
    ctx = build_ctx()
    profile = parse_cv_file(file)
    ctx.store.save_profile(profile)
    console.print("[green]Draf profil disimpan.[/green] Parser berbasis heuristik; hasil ini perlu Anda periksa.")
    _summary(profile)
    console.print(
        "\n[yellow]Belum terisi otomatis:[/yellow] pengalaman kerja, posisi yang dicari, lokasi, gaji, izin kerja. "
        "Lengkapi: [bold]jobhunter profile export profile.yaml[/bold] → edit → [bold]jobhunter profile load profile.yaml[/bold]"
    )


@app.command()
@handle_errors
def show() -> None:
    """Tampilkan profil aktif."""
    _, p = build_ctx().store.get_profile()
    _summary(p)


@app.command()
@handle_errors
def export(path: Path = typer.Argument(Path("profile.yaml"))) -> None:
    """Tulis profil ke file YAML untuk disunting."""
    _, p = build_ctx().store.get_profile()
    path.write_text(yaml.safe_dump(p.model_dump(mode="json"), allow_unicode=True, sort_keys=False),
                    encoding="utf-8")
    console.print(f"Profil ditulis ke [bold]{path}[/bold]")


@app.command()
@handle_errors
def load(path: Path = typer.Argument(..., exists=True)) -> None:
    """Muat profil dari file YAML hasil suntingan."""
    ctx = build_ctx()
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        profile = CandidateProfile.model_validate(data)
    except Exception as exc:
        err_console.print(f"[red]Profil tidak valid:[/red] {esc(str(exc))}")
        raise typer.Exit(1) from exc
    ctx.store.save_profile(profile)
    console.print("[green]Profil diperbarui.[/green]")
    _summary(profile)
