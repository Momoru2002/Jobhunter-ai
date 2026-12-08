"""Konteks bersama CLI: settings, database, store, dan registry connector."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import typer
from rich.console import Console
from rich.markup import escape as esc

from jobhunter.adapters.connectors.ashby import AshbyConnector
from jobhunter.adapters.connectors.greenhouse import GreenhouseConnector
from jobhunter.adapters.connectors.lever import LeverConnector
from jobhunter.adapters.connectors.remotive import RemotiveConnector
from jobhunter.adapters.connectors.workable import WorkableConnector
from jobhunter.config import Settings
from jobhunter.core.ports.connector import JobSourceConnector
from jobhunter.core.services.applications import ApplicationService
from jobhunter.core.services.store import NotFound, Store
from jobhunter.infra.db.session import init_db, make_engine, make_session_factory
from jobhunter.infra.plugins.isolated import IsolatedConnector
from jobhunter.infra.plugins.loader import PluginError

console = Console()
err_console = Console(stderr=True)
log = logging.getLogger("jobhunter.cli")


@dataclass
class Ctx:
    settings: Settings
    store: Store
    apps: ApplicationService


def require_init(settings: Settings) -> None:
    if not settings.consent_at:
        err_console.print("[red]JobHunter belum diinisialisasi.[/red] Jalankan: [bold]jobhunter init[/bold]")
        raise typer.Exit(1)


def build_ctx() -> Ctx:
    settings = Settings.load()
    require_init(settings)
    engine = make_engine(settings.db_path)
    init_db(engine)
    store = Store(make_session_factory(engine))
    return Ctx(settings=settings, store=store, apps=ApplicationService(store))


def available_connectors(settings: Settings) -> dict[str, JobSourceConnector]:
    """Connector bawaan + plugin yang sudah disetujui pengguna dan tidak dinonaktifkan."""
    conns: dict[str, JobSourceConnector] = {}
    gh_cfg = settings.plugin_config.get("greenhouse", {})
    conns["greenhouse"] = GreenhouseConnector(boards=gh_cfg.get("boards", []))
    lv_cfg = settings.plugin_config.get("lever", {})
    if lv_cfg.get("sites"):  # opsional: aktif hanya setelah pengguna menambahkan site
        conns["lever"] = LeverConnector(sites=lv_cfg["sites"])
    if (boards := settings.plugin_config.get("ashby", {}).get("boards")):
        conns["ashby"] = AshbyConnector(boards=boards)
    if (accts := settings.plugin_config.get("workable", {}).get("accounts")):
        conns["workable"] = WorkableConnector(accounts=accts)
    if settings.plugin_config.get("remotive", {}).get("enabled"):
        conns["remotive"] = RemotiveConnector()
    for pid, folder in settings.plugin_dirs.items():
        try:  # plugin pihak ketiga SELALU di subproses terisolasi (M8), tidak pernah in-process
            conns[pid] = IsolatedConnector(Path(folder), settings.trusted_plugins, settings.plugin_config.get(pid))
        except PluginError as exc:
            err_console.print(f"[yellow]Plugin '{pid}' dilewati:[/yellow] {exc}")
    return {k: v for k, v in conns.items() if k not in settings.disabled_sources}


def handle_errors(fn):
    """Dekorator: ubah error domain yang diharapkan menjadi pesan ramah, bukan traceback."""
    from functools import wraps

    from jobhunter.adapters.parsers.cv_parser import CVParseError
    from jobhunter.core.domain.scoring import InvalidWeights
    from jobhunter.core.domain.states import ApprovalError, TransitionError
    from jobhunter.core.services.applications import ApplicationError
    from jobhunter.core.services.capture import CaptureError

    @wraps(fn)
    def wrapper(*a, **kw):
        try:
            return fn(*a, **kw)
        except (NotFound, ApplicationError, ApprovalError, TransitionError, CVParseError, CaptureError,
                InvalidWeights) as exc:
            err_console.print(f"[red]Error:[/red] {esc(str(exc))}")
            raise typer.Exit(1) from exc

    return wrapper
