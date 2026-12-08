"""Perintah sederhana untuk alur sehari-hari: mulai, cari, lamar, lacak, sumber.

Semua perintah di sini hanya merangkai layanan yang sudah ada. Approval gate tetap berlaku:
persetujuan hanya terjadi setelah Anda menjawab 'ya' secara langsung.
"""

from __future__ import annotations

from pathlib import Path

import typer
from rich.table import Table

from jobhunter.adapters.connectors.remotive import ATTRIBUTION
from jobhunter.adapters.parsers.cv_parser import parse_cv_file
from jobhunter.config import Settings
from jobhunter.core.domain.catalog import CATALOG
from jobhunter.core.domain.models import CandidateProfile, WorkArrangement, utcnow
from jobhunter.core.domain.states import ApplicationStatus
from jobhunter.core.ports.connector import SearchQuery
from jobhunter.core.services.applications import PLACEHOLDER_MARK
from jobhunter.core.services.capture import add_manual, capture_url
from jobhunter.core.services.search import rank_refs, run_search, verify_jobs
from jobhunter.core.services.sources import (
    add_sources,
    add_tokens,
    check_sources,
    remove_sources,
    selected_tokens,
)
from jobhunter.interfaces.cli.context import (
    available_connectors,
    build_ctx,
    console,
    err_console,
    esc,
    handle_errors,
)

MODE_CHOICES = {"1": [WorkArrangement.REMOTE], "2": [WorkArrangement.HYBRID, WorkArrangement.REMOTE],
                "3": [WorkArrangement.ONSITE], "4": []}


ELIGIBILITY_LABEL = {
    "eligible": "ya", "ineligible": "[red]tidak[/red]",
    "employer_confirmation_required": "[yellow]tanya perusahaan[/yellow]", "unknown": "[dim]belum jelas[/dim]",
}


def _csv(text: str) -> list[str]:
    return [x.strip() for x in text.split(",") if x.strip()]


# ---------------------------------------------------------------- mulai
@handle_errors
def mulai() -> None:
    """Pengaturan awal dengan tanya-jawab singkat (privasi, CV, preferensi, sumber lowongan)."""
    settings = Settings.load()
    if not settings.consent_at:
        console.print("[bold]Privasi data[/bold]\n- Semua data disimpan lokal di "
                      f"{settings.home}.\n- CV Anda tidak dikirim ke layanan AI mana pun.\n"
                      "- Jaringan hanya dipakai ke sumber lowongan yang Anda aktifkan.\n"
                      "- Hapus semua data kapan saja: jobhunter data-delete\n")
        if not typer.confirm("Setuju melanjutkan?"):
            raise typer.Exit(1)
        settings.consent_at = utcnow().isoformat()
        settings.save()
    ctx = build_ctx()

    try:
        ctx.store.get_profile()
        if not typer.confirm("Profil sudah ada. Timpa dengan yang baru?", default=False):
            console.print("Profil lama dipertahankan. Lanjut ke sumber lowongan.")
            profile = None
        else:
            profile = CandidateProfile(name="_")
    except Exception:
        profile = CandidateProfile(name="_")

    if profile is not None:
        cv = typer.prompt("Lokasi file CV (PDF/DOCX/TXT/MD), kosongkan jika tidak punya", default="",
                          show_default=False).strip().strip('"')
        if cv:
            profile = parse_cv_file(Path(cv))
            console.print(f"[green]CV dibaca.[/green] Skill terdeteksi: {esc(', '.join(profile.skills) or '-')}")
            console.print("[dim]Parser berbasis heuristik; periksa hasilnya dengan: jobhunter profile show[/dim]")
        else:
            profile = CandidateProfile(
                name=typer.prompt("Nama Anda"),
                skills=_csv(typer.prompt("Skill (pisahkan koma)", default="", show_default=False)))
        profile.desired_roles = _csv(typer.prompt(
            "Posisi yang dicari (pisahkan koma, mis. 'data analyst, python developer')",
            default=", ".join(profile.desired_roles), show_default=bool(profile.desired_roles)))
        mode = typer.prompt("Model kerja: 1=remote 2=hybrid/remote 3=onsite 4=bebas", default="4")
        profile.work_arrangements = MODE_CHOICES.get(mode.strip(), [])
        countries = [c.lower() for c in _csv(typer.prompt("Negara tujuan", default="Indonesia"))]
        profile.preferred_countries = countries
        # Negara tujuan ≠ izin kerja. Izin kerja legal hanya diisi bila pengguna menyatakannya sendiri.
        profile.residence_country = typer.prompt(
            "Negara tempat tinggal saat ini (boleh kosong)", default="", show_default=False).strip().lower()
        profile.work_authorizations = [c.lower() for c in _csv(typer.prompt(
            "Negara tempat Anda berhak bekerja secara legal (warga negara/izin kerja/visa), pisahkan koma. "
            "Kosongkan bila tidak yakin", default="", show_default=False))]
        ctx.store.save_profile(profile)
        console.print("[green]Profil disimpan.[/green]")

    settings = Settings.load()
    settings.search_prefs["magang"] = typer.confirm("Cari magang/internship saja?", default=False)
    settings.save()

    console.print("\n[bold]Sumber lowongan[/bold]  (perusahaan dari daftar bawaan + feed remote)")
    pick = typer.prompt("Pantau: remote / magang / semua / lewati", default="semua").strip().lower()
    keys: list[str] = [] if pick in ("lewati", "") else [pick]
    if typer.confirm("Aktifkan feed lowongan remote Remotive?", default=True):
        keys.append("remotive")
    if keys:
        entries, remotive = add_sources(settings, keys)
        console.print(f"Perusahaan ditambahkan: {len(entries)}" + ("  |  Remotive aktif" if remotive else ""))
    console.print("\n[green]Selesai.[/green] Coba: [bold]jobhunter cari[/bold]")


# ---------------------------------------------------------------- cari
@handle_errors
def cari(
    kata: list[str] = typer.Argument(None, help="Kata kunci, mis. 'data analyst'. Kosong = ikuti profil."),
    remote: bool = typer.Option(False, "--remote", help="Hanya lowongan remote."),
    magang: bool = typer.Option(False, "--magang", help="Hanya magang/internship."),
    negara: str = typer.Option("", "--negara", help="Filter negara/lokasi, mis. 'Indonesia' atau 'Singapore'."),
    top: int = typer.Option(10, "--top", min=1, max=100, help="Jumlah hasil teratas."),
    cepat: bool = typer.Option(False, "--cepat", help="Lewati pengecekan URL."),
) -> None:
    """Cari, verifikasi, dan cocokkan lowongan sekaligus; tampilkan yang paling cocok."""
    ctx = build_ctx()
    try:
        _, profile = ctx.store.get_profile()
    except Exception:
        err_console.print("[red]Profil belum ada.[/red] Jalankan: [bold]jobhunter mulai[/bold]")
        raise typer.Exit(1) from None

    magang = magang or bool(ctx.settings.search_prefs.get("magang"))
    queries = [" ".join(kata)] if kata else (profile.desired_roles[:3] or [""])
    conns = available_connectors(ctx.settings)
    if not any(selected_tokens(ctx.settings, a) for a in ("greenhouse", "lever")) \
            and "remotive" not in conns and len(conns) <= 1:
        err_console.print("[red]Belum ada sumber lowongan.[/red] "
                          "Jalankan: [bold]jobhunter sumber tambah semua remotive[/bold]")
        raise typer.Exit(1)

    refs: list[str] = []
    errors: list[str] = []
    discovered = 0
    with console.status(f"Mencari: {', '.join(q or '(semua)' for q in queries)} ..."):
        for q in queries:
            s = run_search(list(conns.values()), SearchQuery(keywords=q, limit=100), ctx.store)
            refs += s.refs
            errors += s.errors
            discovered += s.discovered
    refs = list(dict.fromkeys(refs))

    if not cepat:
        unconfirmed = [r for r in refs if ctx.store.get_job(r)[1].verification_status.value != "source_confirmed"]
        if unconfirmed:
            with console.status(f"Memeriksa {len(unconfirmed)} URL ..."):
                verify_jobs(unconfirmed, ctx.store)

    rows = rank_refs(ctx.store, refs, ctx.settings.scoring_weights or None, remote=remote,
                     internship=magang, country=negara)

    console.print("[bold]JOBHUNTER AI — LOWONGAN UNTUK ANDA[/bold]  [dim](skor = kecocokan, bukan peluang diterima)[/dim]")
    if rows:
        t = Table()
        for col in ("Ref", "Skor", "Posisi", "Perusahaan", "Lokasi", "Remote", "Izin kerja", "Status"):
            t.add_column(col)
        for ref, m, job in rows[:top]:
            status = "[red]BLOCKER[/red]" if m.blockers else job.verification_status.value
            t.add_row(ref, f"{m.total:.0f}", esc(job.title), esc(job.company_name), esc(job.location or "-"),
                      "ya" if job.work_arrangement == WorkArrangement.REMOTE else "-",
                      ELIGIBILITY_LABEL[m.eligibility], status)
        console.print(t)
        console.print(f"Menampilkan {min(top, len(rows))} dari {len(rows)} yang lolos filter "
                      f"(ditemukan {discovered}).")
        console.print("Detail: [bold]jobhunter jobs inspect JOB-xxx[/bold]  |  "
                      "Lamar: [bold]jobhunter lamar JOB-xxx[/bold]")
    elif discovered == 0 and errors:
        console.print("[red]Tidak ada sumber yang berhasil dihubungi.[/red]")
    else:
        console.print("Tidak ada lowongan yang cocok. Coba kata kunci lain, hapus filter, atau tambah sumber: "
                      "jobhunter sumber tambah semua")
    if any(j.source == "remotive" for _, _, j in rows):
        console.print(f"[dim]{ATTRIBUTION}[/dim]")
    for e in errors:
        err_console.print(f"[yellow]Peringatan:[/yellow] {esc(e)}")


# ---------------------------------------------------------------- lamar
@handle_errors
def lamar(
    ref: str,
    folder: Path = typer.Option(Path("dokumen"), "--folder", help="Folder tujuan file CV/cover letter."),
) -> None:
    """Siapkan dokumen, tinjau, setujui, lalu catat — satu alur. Anda yang mengirim lamarannya."""
    ctx = build_ctx()
    ref = ref.upper()
    _, job = ctx.store.get_job(ref)
    res = ctx.apps.prepare(ref)
    if not res.guardrail.ok:
        err_console.print("[red]Dokumen memuat klaim yang tidak ada di profil Anda.[/red] "
                          f"Perbaiki profil: jobhunter profile show. Detail: {res.guardrail}")
        raise typer.Exit(1)

    if res.has_placeholder:
        console.print("Cover letter butuh alasan pribadi Anda (sengaja tidak dikarang oleh JobHunter).")
        reason = typer.prompt("Mengapa Anda tertarik pada posisi/perusahaan ini? (kosongkan untuk berhenti)",
                              default="", show_default=False).strip()
        if not reason:
            console.print("Dihentikan. Jalankan ulang `jobhunter lamar` setelah siap.")
            raise typer.Exit(0)
        letter = ctx.apps.latest_documents(ref)["cover_letter"].content
        lines = [reason if PLACEHOLDER_MARK in ln else ln for ln in letter.splitlines()]
        ctx.apps.update_document(ref, "cover_letter", "\n".join(lines) + "\n")

    for kind, d in ctx.apps.latest_documents(ref).items():
        console.rule(f"{kind} (v{d.version})")
        console.print(d.content, markup=False)

    if not typer.confirm(f"Setujui dokumen ini untuk {job.title} di {job.company_name}?", default=False):
        console.print("Belum disetujui. Jalankan ulang kapan saja.")
        raise typer.Exit(0)
    token = ctx.apps.approve(ref)

    out = folder / ref
    out.mkdir(parents=True, exist_ok=True)
    for kind, d in ctx.apps.latest_documents(ref).items():
        (out / f"{kind}.md").write_text(d.content, encoding="utf-8")
        try:
            from jobhunter.core.services.documents import markdown_to_docx

            markdown_to_docx(d.content, out / f"{kind}.docx")
        except RuntimeError:
            pass
    console.print(f"[green]Disetujui.[/green] File ada di [bold]{out}[/bold]")
    console.print(f"Kirim lamaran SENDIRI di: {esc(job.application_url or '(URL tidak tersedia)')}")
    if typer.confirm("Sudah Anda kirim sekarang?", default=False):
        method = typer.prompt("Dikirim lewat apa?", default="website perusahaan")
        ctx.apps.mark_applied(ref, token, method)
        console.print(f"{ref} dicatat terkirim. Lacak: jobhunter lacak")
    else:
        console.print("Catat nanti dengan:")
        console.print(f"  jobhunter application mark-applied {ref} --token {token}",
                      soft_wrap=True, markup=False, highlight=False)
        console.print("[dim]Token hanya tampil sekali.[/dim]")


# ---------------------------------------------------------------- lacak
@handle_errors
def lacak(
    ref: str = typer.Argument(None, help="Ref lowongan untuk mengubah status."),
    status: ApplicationStatus = typer.Argument(None, help="Status baru: interview, offer, rejected, ..."),
) -> None:
    """Lihat semua lamaran, atau ubah status satu lamaran: `jobhunter lacak JOB-001 interview`."""
    ctx = build_ctx()
    if ref and status:
        ctx.apps.set_status(ref, status)
        console.print(f"{ref.upper()} → {status.value}")
        return
    if ref:
        err_console.print("[red]Sebutkan status baru, mis.:[/red] jobhunter lacak " + ref.upper() + " interview")
        raise typer.Exit(1)
    apps = ctx.apps.list_applications()
    if not apps:
        console.print("Belum ada lamaran. Mulai dengan: jobhunter cari  →  jobhunter lamar JOB-xxx")
        return
    t = Table(title=f"{len(apps)} lamaran")
    for col in ("Ref", "Posisi", "Perusahaan", "Status"):
        t.add_column(col)
    for r, title, company, st in apps:
        t.add_row(r, esc(title), esc(company), st)
    console.print(t)
    stats = ctx.apps.stats()
    if stats["response_rate"] is not None:
        console.print(f"Response rate: {stats['response_rate']:.0%} dari {stats['applied_total']} terkirim")


# ---------------------------------------------------------------- sumber
sumber_app = typer.Typer(help="Pilih perusahaan dan feed yang dipantau.", invoke_without_command=True)


@sumber_app.callback()
def sumber_daftar(ctx: typer.Context) -> None:
    """Tampilkan sumber terpilih dan daftar perusahaan bawaan."""
    if ctx.invoked_subcommand:
        return
    settings = Settings.load()
    from jobhunter.interfaces.cli.context import require_init

    require_init(settings)
    t = Table(title="Perusahaan bawaan (belum diverifikasi — jalankan: jobhunter sumber cek)")
    for col in ("", "Id", "Perusahaan", "ATS", "Tag"):
        t.add_column(col)
    for e in CATALOG:
        on = e.token in selected_tokens(settings, e.ats)
        t.add_row("[green]✓[/green]" if on else "", e.id, e.name, e.ats, ", ".join(e.tags))
    console.print(t)
    rem = settings.plugin_config.get("remotive", {}).get("enabled")
    console.print(f"Remotive (feed remote): {'[green]aktif[/green]' if rem else 'nonaktif'}")
    console.print("Tambah: [bold]jobhunter sumber tambah remote magang remotive[/bold]  "
                  "(id, tag, 'semua', atau 'remotive')")


@sumber_app.command("tambah")
def sumber_tambah(kunci: list[str] = typer.Argument(..., help="Id perusahaan, tag (remote/intern/...), semua, remotive.")) -> None:
    """Tambahkan sumber dari daftar bawaan."""
    settings = Settings.load()
    from jobhunter.interfaces.cli.context import require_init

    require_init(settings)
    kunci = ["intern" if k.lower() == "magang" else k for k in kunci]
    entries, remotive = add_sources(settings, kunci)
    if not entries and not remotive:
        err_console.print("[red]Tidak ada yang cocok.[/red] Lihat pilihan: jobhunter sumber")
        raise typer.Exit(1)
    console.print(f"Ditambahkan: {', '.join(e.id for e in entries) or '-'}" + ("  +remotive" if remotive else ""))


@sumber_app.command("hapus")
def sumber_hapus(kunci: list[str] = typer.Argument(...)) -> None:
    """Hapus sumber (id perusahaan atau 'remotive')."""
    settings = Settings.load()
    from jobhunter.interfaces.cli.context import require_init

    require_init(settings)
    removed = remove_sources(settings, kunci)
    console.print(f"Dihapus: {', '.join(removed) or '-'}")


@sumber_app.command("cek")
def sumber_cek() -> None:
    """Tes token perusahaan terpilih ke API sungguhan; tampilkan yang gagal."""
    settings = Settings.load()
    from jobhunter.interfaces.cli.context import require_init

    require_init(settings)
    with console.status("Memeriksa sumber ..."):
        results = check_sources(settings)
    for r in results:
        mark = "[green]ok[/green]    " if r.ok else "[red]gagal[/red] "
        console.print(f"{mark} {r.ats}:{r.token}  {esc(r.detail)}")
    if not results:
        console.print("Belum ada perusahaan terpilih. Jalankan: jobhunter sumber tambah semua")
    elif any(not r.ok for r in results):
        console.print("Hapus yang gagal dengan: jobhunter sumber hapus <id>")


# ---------------------------------------------------------------- tambah
@handle_errors
def tambah(
    url: str = typer.Argument("", help="URL lowongan yang Anda buka sendiri (portal/halaman karier mana pun)."),
    judul: str = typer.Option("", "--judul", help="Isi manual bila halaman tidak bisa dibaca."),
    perusahaan: str = typer.Option("", "--perusahaan"),
    teks: Path = typer.Option(None, "--teks", exists=True, dir_okay=False, help="File deskripsi lowongan."),
    lokasi: str = typer.Option("", "--lokasi"),
    remote: bool = typer.Option(False, "--remote"),
    tipe: str = typer.Option("", "--tipe", help="Mis. internship, full time."),
) -> None:
    """Tambahkan lowongan dari URL (JobStreet, Glints, LinkedIn, situs karier...) atau manual, lalu cocokkan."""
    ctx = build_ctx()
    if judul and perusahaan:
        desc = teks.read_text(encoding="utf-8")[:50_000] if teks else ""
        added = [add_manual(ctx.store, title=judul, company=perusahaan, url=url, description=desc,
                            location=lokasi, employment_type=tipe, remote=remote)]
    elif url:
        added = capture_url(url, ctx.store)
    else:
        err_console.print("[red]Beri URL, atau --judul dan --perusahaan.[/red]")
        raise typer.Exit(1)
    rows = rank_refs(ctx.store, [c.ref for c in added], ctx.settings.scoring_weights or None) \
        if _has_profile(ctx) else []
    scores = {r: m for r, m, _ in rows}
    for c in added:
        m = scores.get(c.ref)
        console.print(f"[green]{c.ref}[/green]  {esc(c.job.title)} — {esc(c.job.company_name)}"
                      + (f"  skor {m.total:.0f}" if m else "") + ("" if c.is_new else "  (sudah ada, diperbarui)"))
        if not c.structured and url and not judul:
            console.print("  [yellow]Data terbatas[/yellow] (halaman tidak punya data lowongan terstruktur). "
                          "Periksa: jobhunter jobs inspect " + c.ref)
    console.print("Lamar: [bold]jobhunter lamar JOB-xxx[/bold]")


def _has_profile(ctx) -> bool:
    try:
        ctx.store.get_profile()
        return True
    except Exception:
        return False


@sumber_app.command("pasang")
def sumber_pasang(ats: str = typer.Argument(..., help="greenhouse | lever | ashby | workable"),
                  token: list[str] = typer.Argument(..., help="Token/slug perusahaan.")) -> None:
    """Pasang perusahaan buatan sendiri (di luar katalog), mis. `sumber pasang ashby notion`."""
    settings = Settings.load()
    from jobhunter.interfaces.cli.context import require_init

    require_init(settings)
    try:
        added = add_tokens(settings, ats.lower(), token)
    except ValueError as exc:
        err_console.print(f"[red]{esc(str(exc))}[/red]")
        raise typer.Exit(1) from exc
    console.print(f"Ditambahkan ke {ats}: {', '.join(added) or '(sudah ada)'}. Tes: jobhunter sumber cek")
