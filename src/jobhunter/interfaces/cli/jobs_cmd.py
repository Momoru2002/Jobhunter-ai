from __future__ import annotations

import typer
from rich.table import Table

from jobhunter.core.domain.models import JobListing, WorkArrangement
from jobhunter.core.ports.connector import SearchQuery
from jobhunter.core.services.search import match_jobs, run_search, verify_jobs
from jobhunter.interfaces.cli.context import (
    available_connectors,
    build_ctx,
    console,
    err_console,
    esc,
    handle_errors,
)

app = typer.Typer(no_args_is_help=True)


def _table(rows: list[tuple[str, JobListing, float | None]], title: str) -> Table:
    t = Table(title=title, show_lines=False)
    for col in ("Ref", "Posisi", "Perusahaan", "Lokasi", "Status", "Verifikasi", "Match"):
        t.add_column(col)
    for ref, job, score in rows:
        t.add_row(esc(ref), esc(job.title), esc(job.company_name), esc(job.location or "-"),
                  job.status.value, job.verification_status.value,
                  f"{score:.0f}" if score is not None else "-")
    return t


@handle_errors
def search(
    role: str = typer.Option("", "--role", help="Kata kunci posisi, mis. 'python developer'."),
    country: str = typer.Option("", "--country", help="Filter negara/lokasi (cocokkan teks)."),
    remote: bool = typer.Option(False, "--remote", help="Hanya lowongan remote."),
    visa_sponsorship: bool = typer.Option(False, "--visa-sponsorship", help="Hanya yang menawarkan sponsor visa."),
    source: str = typer.Option("", "--source", help="Batasi ke satu sumber (lihat: plugin sources)."),
    limit: int = typer.Option(50, "--limit", min=1, max=500),
) -> None:
    """Cari lowongan dari sumber yang aktif lalu simpan hasilnya."""
    ctx = build_ctx()
    conns = available_connectors(ctx.settings)
    if source:
        if source not in conns:
            err_console.print(f"[red]Sumber '{esc(source)}' tidak tersedia.[/red] "
                              f"Tersedia: {esc(', '.join(conns) or '-')}")
            raise typer.Exit(1)
        conns = {source: conns[source]}
    if not conns:
        err_console.print("[red]Tidak ada sumber aktif.[/red]")
        raise typer.Exit(1)
    with console.status(f"Mencari di {', '.join(conns)} ..."):
        summary = run_search(list(conns.values()), SearchQuery(keywords=role, limit=limit), ctx.store)

    rows = []
    for ref in dict.fromkeys(summary.refs):
        _, job = ctx.store.get_job(ref)
        if remote and job.work_arrangement != WorkArrangement.REMOTE:
            continue
        if country and country.lower() not in f"{job.location} {job.country}".lower():
            continue
        if visa_sponsorship and job.visa_sponsorship.value != "yes":
            continue
        rows.append((ref, job, ctx.store.get_match(ref).total if ctx.store.get_match(ref) else None))

    console.print("[bold]JOBHUNTER AI — HASIL PENCARIAN[/bold]")
    if rows:
        console.print(_table(rows, "Hasil"))
    elif summary.errors and not summary.discovered:
        console.print("[red]Pencarian gagal:[/red] tidak ada sumber yang berhasil dihubungi (lihat peringatan di bawah).")
    else:
        console.print("Tidak ada lowongan yang cocok dengan filter.")
    confirmed = sum(1 for _, j, _ in rows if j.verification_status.value == "source_confirmed")
    console.print(f"Ditemukan dari sumber: {summary.discovered}  |  Baru: {summary.new}  |  "
                  f"Diperbarui: {summary.updated}  |  Tampil: {len(rows)}  |  Dikonfirmasi sumber: {confirmed}")
    if visa_sponsorship:
        console.print("[yellow]Catatan:[/yellow] sebagian besar sumber tidak menyediakan data sponsor visa, "
                      "sehingga statusnya 'unknown' dan tidak ditampilkan di filter ini.")
    for e in summary.errors:
        err_console.print(f"[yellow]Peringatan:[/yellow] {esc(e)}")
    if summary.errors and not summary.discovered:
        raise typer.Exit(1)  # semua sumber gagal: jangan dilaporkan sukses ke skrip
    if rows:
        console.print("Langkah berikut: jobhunter match")


@handle_errors
def match(
    job: str = typer.Option("", "--job", help="Hanya satu lowongan, mis. JOB-001."),
    min_score: float = typer.Option(0, "--min-score", min=0, max=100),
    explain: bool = typer.Option(False, "--explain", help="Tampilkan rincian skor per komponen."),
) -> None:
    """Hitung skor kecocokan lowongan terhadap profil. Ini BUKAN prediksi diterima kerja."""
    ctx = build_ctx()
    results = match_jobs(ctx.store, [job.upper()] if job else None, ctx.settings.scoring_weights or None)
    shown = [(r, m) for r, m in results if m.total >= min_score]
    console.print("[bold]JOBHUNTER AI — KECOCOKAN[/bold]  [dim](skor kecocokan, bukan prediksi diterima)[/dim]")
    for ref, m in shown:
        _, j = ctx.store.get_job(ref)
        flag = "  [red]BLOCKER[/red]" if m.blockers else ""
        console.print(f"{esc(ref)}  {m.total:5.1f}  {esc(j.title)} — {esc(j.company_name)}{flag}")
        if explain:
            for c in m.components:
                val = "n/a" if c.score is None else f"{c.score:.2f}"
                console.print(f"      {c.name:<18}{val:>5}  (bobot {c.weight:.2f})  {esc(c.detail)}")
            if m.missing_skills:
                console.print(f"      Skill belum dimiliki: {esc(', '.join(m.missing_skills))}")
            console.print(f"      Kelayakan kerja: {m.eligibility.value} — {esc(m.eligibility_note)}")
            for b in m.blockers:
                console.print(f"      [red]Blocker:[/red] {esc(b)}")
    if not shown:
        console.print("Tidak ada lowongan di atas ambang. Jalankan `jobhunter search` dulu atau turunkan --min-score.")


@app.command("list")
@handle_errors
def list_jobs(saved: bool = typer.Option(False, "--saved"),
              show_duplicates: bool = typer.Option(False, "--show-duplicates")) -> None:
    """Daftar lowongan tersimpan (duplikat lintas sumber disembunyikan secara default)."""
    ctx = build_ctx()
    rows = []
    for row, job in ctx.store.list_jobs(saved_only=saved, hide_duplicates=not show_duplicates):
        m = ctx.store.get_match(row.ref)
        rows.append((row.ref, job, m.total if m else None))
    if not rows:
        console.print("Belum ada lowongan. Jalankan: jobhunter search --role \"...\"")
        return
    console.print(_table(rows, f"{len(rows)} lowongan"))


@app.command()
@handle_errors
def inspect(ref: str) -> None:
    """Detail lowongan beserta status verifikasi dan bukti."""
    ctx = build_ctx()
    row, j = ctx.store.get_job(ref)
    console.print(f"[bold]{esc(row.ref)}  {esc(j.title)}[/bold] — {esc(j.company_name)}")
    console.print(f"Sumber: {esc(j.source)}  |  Lokasi: {esc(j.location or '-')}  |  "
                  f"Model: {j.work_arrangement.value}")
    console.print(f"Status: {j.status.value}  |  Verifikasi: {j.verification_status.value}  |  "
                  f"Freshness: {j.freshness_score if j.freshness_score is not None else 'tidak diketahui'}")
    console.print(f"Bukti verifikasi: {esc(str(j.verification_evidence or '-'))}")
    console.print(f"Skill wajib (perkiraan dari teks): {esc(', '.join(j.required_skills) or '-')}")
    console.print(f"Skill preferred (perkiraan dari teks): {esc(', '.join(j.preferred_skills) or '-')}")
    console.print(f"URL lamaran: {esc(j.application_url or '-')}")
    m = ctx.store.get_match(row.ref)
    if m:
        console.print(f"Match: {m.total:.1f}  (lihat rincian: jobhunter match --job {row.ref} --explain)")
    if row.dedup_group_id:
        console.print("[dim]Lowongan ini punya duplikat di sumber lain (jobhunter jobs list --show-duplicates).[/dim]")


@app.command()
@handle_errors
def save(ref: str) -> None:
    """Tandai lowongan sebagai tersimpan."""
    build_ctx().store.set_saved(ref, True)
    console.print(f"{ref.upper()} disimpan.")


@app.command()
@handle_errors
def verify(refs: list[str] = typer.Argument(None, help="Ref lowongan; kosong = semua.")) -> None:
    """Periksa URL lamaran (HTTP + tanda 'lowongan ditutup'). Hasilnya dicatat sebagai bukti."""
    ctx = build_ctx()
    targets = [r.upper() for r in refs] if refs else [row.ref for row, _ in ctx.store.list_jobs()]
    if not targets:
        console.print("Tidak ada lowongan untuk diperiksa.")
        return
    with console.status(f"Memeriksa {len(targets)} URL ..."):
        results = verify_jobs(targets, ctx.store)
    for ref, outcome in results:
        console.print(f"{ref}  {outcome}")
    console.print("[dim]'url_alive' hanya berarti URL merespons; bukan jaminan lowongan masih dibuka.[/dim]")
