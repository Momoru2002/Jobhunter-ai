"""Entry point CLI JobHunter AI."""

from __future__ import annotations

import typer

from jobhunter import __version__
from jobhunter.config import Settings
from jobhunter.core.domain.models import utcnow
from jobhunter.interfaces.cli import application_cmd, jobs_cmd, plugin_cmd, profile_cmd, simple_cmd
from jobhunter.interfaces.cli.context import build_ctx, console, handle_errors
from jobhunter.logging_setup import configure_logging

app = typer.Typer(
    name="jobhunter",
    help="JobHunter AI — toolkit personal untuk mencari, memverifikasi, mencocokkan, dan melacak lamaran kerja.",
    no_args_is_help=True,
    add_completion=False,
)
app.add_typer(profile_cmd.app, name="profile", help="Kelola profil kandidat (CV).")
app.add_typer(jobs_cmd.app, name="jobs", help="Lihat, simpan, dan verifikasi lowongan.")
app.add_typer(application_cmd.app, name="application", help="Siapkan dan lacak lamaran.")
app.add_typer(plugin_cmd.app, name="plugin", help="Kelola plugin dan sumber lowongan.")
app.command("mulai", help="Pengaturan awal lewat tanya-jawab (mulai di sini).")(simple_cmd.mulai)
app.command("cari", help="Cari + verifikasi + cocokkan lowongan sekaligus.")(simple_cmd.cari)
app.command("lamar", help="Siapkan, setujui, dan catat satu lamaran.")(simple_cmd.lamar)
app.command("tambah", help="Tambahkan lowongan dari URL atau manual.")(simple_cmd.tambah)
app.command("lacak", help="Lihat/ubah status semua lamaran.")(simple_cmd.lacak)
app.add_typer(simple_cmd.sumber_app, name="sumber")
app.command("search", help="(lanjutan) Cari lowongan saja.")(jobs_cmd.search)
app.command("match")(jobs_cmd.match)


@app.callback()
def main(verbose: bool = typer.Option(False, "--verbose", "-v", help="Tampilkan log terstruktur.")) -> None:
    configure_logging(verbose)


@app.command()
def version() -> None:
    """Tampilkan versi."""
    console.print(f"jobhunter-ai {__version__}")


@app.command()
def init(
    yes: bool = typer.Option(False, "--yes", help="Setujui kebijakan privasi tanpa bertanya (untuk skrip)."),
) -> None:
    """Inisialisasi folder data, database, dan persetujuan privasi."""
    settings = Settings.load()
    if settings.consent_at:
        console.print(f"Sudah diinisialisasi di [bold]{settings.home}[/bold].")
        return
    console.print(
        "[bold]Privasi data[/bold]\n"
        f"- Semua data (profil, lowongan, lamaran) disimpan lokal di {settings.home}.\n"
        "- JobHunter versi ini TIDAK mengirim CV Anda ke layanan AI mana pun.\n"
        "- Permintaan jaringan hanya ke sumber lowongan yang Anda aktifkan.\n"
        "- Hapus semua data kapan saja: jobhunter data-delete\n"
    )
    if not yes and not typer.confirm("Setuju melanjutkan?"):
        raise typer.Exit(1)
    settings.consent_at = utcnow().isoformat()
    settings.save()
    from jobhunter.infra.db.session import init_db, make_engine

    init_db(make_engine(settings.db_path))
    console.print(f"[green]Siap.[/green] Data di {settings.home}. Langkah berikut: jobhunter profile import CV.pdf")


@app.command("mcp")
def mcp_cmd() -> None:
    """Jalankan server MCP (stdio) agar Claude/klien AI lain bisa memakai JobHunter."""
    try:
        from jobhunter.interfaces.mcp.server import main as run_mcp

        run_mcp()
    except RuntimeError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(1) from exc


@app.command()
@handle_errors
def report() -> None:
    """Statistik lamaran dan conversion rate (dihitung dari data nyata)."""
    ctx = build_ctx()
    st = ctx.apps.stats()
    jobs = ctx.store.list_jobs(hide_duplicates=False)
    console.print("[bold]JOBHUNTER AI — LAPORAN[/bold]")
    console.print(f"Lowongan tersimpan: {len(jobs)}  |  Lamaran: {st['total']}")
    for status, n in sorted(st["by_status"].items()):
        console.print(f"  {status:<16}{n}")
    if st["response_rate"] is None:
        console.print("Response rate: belum ada lamaran terkirim")
    else:
        console.print(f"Response rate: {st['response_rate']:.0%} "
                      "(lamaran yang maju ke assessment/interview/offer dari semua yang dikirim)")


@app.command("data-delete")
def data_delete(yes: bool = typer.Option(False, "--yes", help="Lewati konfirmasi.")) -> None:
    """Hapus SELURUH data JobHunter di komputer ini (profil, lowongan, lamaran, konfigurasi)."""
    import shutil

    settings = Settings.load()
    if not settings.home.exists():
        console.print("Tidak ada data.")
        return
    if not yes:
        typed = typer.prompt(f"Ketik HAPUS untuk menghapus permanen {settings.home}")
        if typed != "HAPUS":
            console.print("Dibatalkan.")
            raise typer.Exit(1)
    shutil.rmtree(settings.home)
    console.print("[green]Semua data dihapus.[/green]")


if __name__ == "__main__":
    app()
