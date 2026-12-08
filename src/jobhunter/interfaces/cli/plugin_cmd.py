from __future__ import annotations

from pathlib import Path

import typer

from jobhunter.config import Settings
from jobhunter.core.ports.connector import ConnectorError
from jobhunter.infra.plugins.loader import PluginError
from jobhunter.infra.plugins.manifest import ManifestError, directory_checksum, load_manifest
from jobhunter.infra.plugins.sandbox import detect_sandbox
from jobhunter.interfaces.cli.context import (
    available_connectors,
    console,
    err_console,
    require_init,
)

app = typer.Typer(no_args_is_help=True)


@app.command("sources")
def sources() -> None:
    """Daftar sumber lowongan yang aktif dan yang dinonaktifkan."""
    settings = Settings.load()
    require_init(settings)
    active = available_connectors(settings)
    for name, conn in active.items():
        try:
            caps = conn.capabilities()
        except ConnectorError as exc:
            console.print(f"[red]rusak[/red]      {name:<20} {exc}")
            continue
        console.print(f"[green]aktif[/green]      {name:<20} akses: {caps.access_method}")
    for name in settings.disabled_sources:
        console.print(f"[yellow]nonaktif[/yellow]   {name}")


@app.command("disable")
def disable(name: str, reason: str = typer.Option("", "--reason")) -> None:
    """Nonaktifkan sumber yang bermasalah."""
    settings = Settings.load()
    require_init(settings)
    if name not in settings.disabled_sources:
        settings.disabled_sources.append(name)
        settings.save()
    console.print(f"{name} dinonaktifkan. {reason}")


@app.command("enable")
def enable(name: str) -> None:
    settings = Settings.load()
    require_init(settings)
    if name in settings.disabled_sources:
        settings.disabled_sources.remove(name)
        settings.save()
    console.print(f"{name} diaktifkan.")


@app.command("set-boards")
def set_boards(boards: list[str] = typer.Argument(..., help="Board token Greenhouse, mis. 'gitlab'.")) -> None:
    """Atur daftar perusahaan (board token Greenhouse) yang dipantau."""
    settings = Settings.load()
    require_init(settings)
    settings.plugin_config.setdefault("greenhouse", {})["boards"] = boards
    settings.save()
    console.print(f"Board Greenhouse: {', '.join(boards)}")


@app.command("set-lever")
def set_lever(sites: list[str] = typer.Argument(..., help="Site token Lever, mis. 'netflix' (dari jobs.lever.co/<site>).")) -> None:
    """Atur daftar perusahaan (site Lever) yang dipantau."""
    settings = Settings.load()
    require_init(settings)
    settings.plugin_config.setdefault("lever", {})["sites"] = sites
    settings.save()
    console.print(f"Site Lever: {', '.join(sites)}")


@app.command("trust")
def trust(path: Path = typer.Argument(..., exists=True, file_okay=False)) -> None:
    """Tinjau izin plugin lalu setujui. Persetujuan terikat pada checksum isi plugin."""
    settings = Settings.load()
    require_init(settings)
    try:
        m = load_manifest(path)
    except ManifestError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(1) from exc
    p = m.permissions
    console.print(f"[bold]{m.name}[/bold] v{m.version} ({m.kind})")
    console.print(f"Jaringan: {', '.join(p.network) or '-'}  |  Filesystem: {', '.join(p.filesystem) or '-'}  |  "
                  f"Secret: {', '.join(p.secrets) or '-'}  |  Browser: {p.browser}")
    if m.compliance:
        console.print(f"Akses: {m.compliance.access_method}  |  Ketentuan: {m.compliance.terms_url or '(tidak dicantumkan)'}")
    sb = detect_sandbox()
    console.print("[bold]Isolasi saat plugin dijalankan[/bold]")
    console.print("  [green]aktif[/green]   subproses terpisah, env bersih (tanpa secret kecuali yang dideklarasikan), "
                  "folder kerja sementara, batas memori/CPU/berkas/waktu, hasil divalidasi sebagai data tidak tepercaya")
    if sb.network_isolation:
        net = "diputus total" if not p.network else "TIDAK dibatasi per host (plugin mendeklarasikan jaringan)"
        console.print(f"  [green]aktif[/green]   isolasi jaringan OS ({sb.mechanism}): {net}")
    else:
        console.print("  [red]tidak ada[/red] isolasi jaringan: daftar host di manifest TIDAK dipaksakan")
    if sb.filesystem_isolation:
        console.print(f"  [green]aktif[/green]   isolasi filesystem OS ({sb.mechanism}): hanya path minimal yang terbaca")
    else:
        console.print("  [red]tidak ada[/red] isolasi filesystem: plugin tetap berjalan sebagai Anda dan DAPAT membaca "
                      "file Anda (mis. CV, ~/.ssh)")
    if not (sb.network_isolation and sb.filesystem_isolation):
        console.print("[yellow]PERINGATAN:[/yellow] tanpa sandbox OS penuh, isolasi ini adalah batas kepercayaan, BUKAN "
                      "kontrol keamanan terhadap kode yang sengaja berniat jahat. Setujui hanya jika Anda sudah membaca "
                      "kodenya atau memercayai pembuatnya.")
    if not typer.confirm("Setujui plugin ini?"):
        raise typer.Exit(1)
    settings.trusted_plugins[m.id] = directory_checksum(path)
    settings.plugin_dirs[m.id] = str(path.resolve())
    settings.save()
    console.print(f"Plugin '{m.id}' disetujui.")


@app.command("check")
def check(path: Path = typer.Argument(..., exists=True, file_okay=False)) -> None:
    """Validasi manifest plugin tanpa menjalankannya."""
    try:
        m = load_manifest(path)
    except (ManifestError, PluginError) as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(1) from exc
    console.print(f"[green]Manifest valid:[/green] {m.id} v{m.version} ({m.kind})")
