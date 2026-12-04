"""Manifest plugin (plugin.toml) beserta validasinya."""

from __future__ import annotations

import hashlib
import tomllib
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError, field_validator

SUPPORTED_API_VERSION = "1"
PLUGIN_KINDS = {"job_source", "ai_provider", "embedding", "document_parser",
                "browser_handler", "notification", "export"}
ACCESS_METHODS = {"public_api", "rss", "partner_api", "authorized_browser"}


class ManifestError(Exception):
    pass


class Permissions(BaseModel):
    network: list[str] = Field(default_factory=list)
    filesystem: list[str] = Field(default_factory=list)
    secrets: list[str] = Field(default_factory=list)
    browser: bool = False


class Compliance(BaseModel):
    access_method: str
    terms_url: str = ""
    robots_respected: bool = False
    auto_submit: bool = False

    @field_validator("access_method")
    @classmethod
    def _method(cls, v: str) -> str:
        if v not in ACCESS_METHODS:
            raise ValueError(f"access_method harus salah satu dari {sorted(ACCESS_METHODS)}")
        return v


class PluginManifest(BaseModel):
    id: str
    name: str
    version: str
    kind: str
    api_version: str
    entry_point: str  # "package.module:ClassName"
    docs: str = ""
    permissions: Permissions = Field(default_factory=Permissions)
    compliance: Compliance | None = None
    dependencies: list[str] = Field(default_factory=list)
    config_schema: dict = Field(default_factory=dict)

    @field_validator("kind")
    @classmethod
    def _kind(cls, v: str) -> str:
        if v not in PLUGIN_KINDS:
            raise ValueError(f"kind harus salah satu dari {sorted(PLUGIN_KINDS)}")
        return v

    @field_validator("entry_point")
    @classmethod
    def _entry(cls, v: str) -> str:
        if ":" not in v:
            raise ValueError("entry_point harus berformat 'module:Class'")
        return v


def load_manifest(path: Path) -> PluginManifest:
    path = Path(path)
    if path.is_dir():
        path = path / "plugin.toml"
    if not path.exists():
        raise ManifestError(f"Manifest tidak ditemukan: {path}")
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise ManifestError(f"plugin.toml tidak valid: {exc}") from exc
    plugin = dict(data.get("plugin", {}))
    plugin["permissions"] = data.get("permissions", {})
    if "compliance" in data:
        plugin["compliance"] = data["compliance"]
    plugin["dependencies"] = data.get("dependencies", {}).get("packages", [])
    plugin["config_schema"] = data.get("config_schema", {})
    try:
        manifest = PluginManifest(**plugin)
    except ValidationError as exc:
        raise ManifestError(f"Manifest {path} tidak valid:\n{exc}") from exc
    if manifest.api_version != SUPPORTED_API_VERSION:
        raise ManifestError(
            f"api_version '{manifest.api_version}' tidak didukung (butuh '{SUPPORTED_API_VERSION}')"
        )
    if manifest.kind == "job_source" and manifest.compliance is None:
        raise ManifestError("Plugin job_source wajib mendeklarasikan bagian [compliance]")
    return manifest


def directory_checksum(root: Path) -> str:
    """Checksum seluruh berkas plugin, untuk mendeteksi perubahan setelah izin diberikan."""
    h = hashlib.sha256()
    for file in sorted(Path(root).rglob("*")):
        if file.is_file() and "__pycache__" not in file.parts:
            h.update(str(file.relative_to(root)).encode())
            h.update(file.read_bytes())
    return h.hexdigest()
