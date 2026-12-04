"""Konfigurasi aplikasi. Disimpan sebagai YAML di ``$JOBHUNTER_HOME`` (default ``~/.jobhunter``)."""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field


def default_home() -> Path:
    return Path(os.environ.get("JOBHUNTER_HOME", Path.home() / ".jobhunter"))


class Settings(BaseModel):
    home: Path = Field(default_factory=default_home, exclude=True)
    consent_at: str | None = None
    trusted_plugins: dict[str, str] = Field(default_factory=dict)  # plugin id -> checksum disetujui
    plugin_dirs: dict[str, str] = Field(default_factory=dict)  # plugin id -> folder
    disabled_sources: list[str] = Field(default_factory=list)
    plugin_paths: list[str] = Field(default_factory=list)
    plugin_config: dict[str, dict] = Field(default_factory=dict)
    scoring_weights: dict[str, float] = Field(default_factory=dict)
    search_prefs: dict = Field(default_factory=dict)  # mis. {"magang": true} dari `jobhunter mulai`

    @property
    def db_path(self) -> Path:
        return self.home / "jobhunter.db"

    @property
    def config_path(self) -> Path:
        return self.home / "config.yaml"

    @property
    def plugins_dir(self) -> Path:
        return self.home / "plugins"

    @classmethod
    def load(cls, home: Path | None = None) -> Settings:
        home = Path(home) if home else default_home()
        path = home / "config.yaml"
        data: dict = {}
        if path.exists():
            loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            if not isinstance(loaded, dict):
                raise ValueError(f"Format config tidak valid: {path}")
            data = loaded
        return cls(home=home, **data)

    def ensure_dirs(self) -> None:
        self.home.mkdir(parents=True, exist_ok=True)
        self.plugins_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.home, 0o700)
        except OSError:  # pragma: no cover - platform tanpa chmod (mis. Windows)
            pass

    def save(self) -> None:
        self.ensure_dirs()
        text = yaml.safe_dump(self.model_dump(mode="json"), sort_keys=True, allow_unicode=True)
        self.config_path.write_text(text, encoding="utf-8")
