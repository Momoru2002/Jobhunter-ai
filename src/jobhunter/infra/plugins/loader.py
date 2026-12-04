"""Plugin loader dengan pemeriksaan izin.

Catatan keamanan yang jujur: plugin dimuat IN-PROCESS. Izin (permissions) di manifest dipakai
untuk persetujuan pengguna dan pengecekan checksum, BUKAN sandbox yang dipaksakan OS.
Plugin pihak ketiga tetap dapat menjalankan kode Python apa pun, jadi pengguna hanya boleh
mempercayai plugin dari sumber yang ia periksa. Isolasi subprocess ada di roadmap (lihat SECURITY.md).
"""

from __future__ import annotations

import importlib.util
import inspect
import logging
import sys
from dataclasses import dataclass
from pathlib import Path

from jobhunter.core.ports.connector import JobSourceConnector
from jobhunter.infra.plugins.manifest import (
    ManifestError,
    PluginManifest,
    directory_checksum,
    load_manifest,
)

log = logging.getLogger("jobhunter.plugins")


class PluginError(Exception):
    pass


class PluginNotTrusted(PluginError):
    pass


@dataclass
class LoadedPlugin:
    manifest: PluginManifest
    path: Path
    checksum: str
    instance: object


def discover_manifests(*roots: Path) -> list[tuple[PluginManifest, Path]]:
    found = []
    for root in roots:
        root = Path(root)
        if not root.exists():
            continue
        for toml in sorted(root.glob("*/plugin.toml")):
            try:
                found.append((load_manifest(toml), toml.parent))
            except ManifestError as exc:
                log.warning("manifest dilewati", extra={"path": str(toml), "error": str(exc)})
    return found


def load_plugin(path: Path, trusted: dict[str, str], config: dict | None = None) -> LoadedPlugin:
    """Muat plugin dari folder. ``trusted`` memetakan plugin id -> checksum yang disetujui pengguna.

    Plugin ditolak bila belum disetujui atau isinya berubah sejak disetujui.
    """
    path = Path(path)
    manifest = load_manifest(path)
    checksum = directory_checksum(path)
    approved = trusted.get(manifest.id)
    if approved is None:
        raise PluginNotTrusted(
            f"Plugin '{manifest.id}' belum disetujui. Tinjau izinnya lalu jalankan: "
            f"jobhunter plugin trust {path}"
        )
    if approved != checksum:
        raise PluginNotTrusted(
            f"Isi plugin '{manifest.id}' berubah sejak disetujui. Tinjau ulang dan setujui lagi."
        )

    module_name, class_name = manifest.entry_point.split(":", 1)
    module_file = path / (module_name.replace(".", "/") + ".py")
    if not module_file.exists():
        pkg_init = path / module_name.replace(".", "/") / "__init__.py"
        module_file = pkg_init if pkg_init.exists() else module_file
    if not module_file.exists():
        raise PluginError(f"Modul entry point tidak ditemukan: {module_file}")

    unique = f"jobhunter_plugin_{manifest.id.replace('-', '_')}"
    spec = importlib.util.spec_from_file_location(unique, module_file)
    if spec is None or spec.loader is None:
        raise PluginError(f"Tidak bisa memuat {module_file}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[unique] = module
    try:
        spec.loader.exec_module(module)
        cls = getattr(module, class_name)
    except Exception as exc:  # error plugin tidak boleh menjatuhkan core
        sys.modules.pop(unique, None)
        raise PluginError(f"Gagal memuat plugin '{manifest.id}': {exc}") from exc

    if manifest.kind == "job_source" and not (
        inspect.isclass(cls) and issubclass(cls, JobSourceConnector)
    ):
        raise PluginError(f"'{class_name}' harus turunan JobSourceConnector")

    try:
        instance = cls(**(config or {}))
    except Exception as exc:
        raise PluginError(f"Gagal membuat instance plugin '{manifest.id}': {exc}") from exc

    if manifest.kind == "job_source":
        caps = instance.capabilities()
        if caps.auto_submit and not (manifest.compliance and manifest.compliance.auto_submit):
            raise PluginError("Connector mengaktifkan auto_submit tetapi manifest tidak mendeklarasikannya")
    return LoadedPlugin(manifest=manifest, path=path, checksum=checksum, instance=instance)
