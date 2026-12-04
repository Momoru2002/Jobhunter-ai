"""Port connector sumber lowongan. Core hanya bergantung pada interface ini."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from jobhunter.core.domain.models import JobListing


class ConnectorError(Exception):
    """Kegagalan connector yang dapat ditampilkan ke pengguna."""


@dataclass
class SearchQuery:
    keywords: str = ""
    country: str = ""
    remote_only: bool = False
    visa_sponsorship: bool = False
    limit: int = 50
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Capabilities:
    access_method: str  # public_api | rss | partner_api | authorized_browser
    supports_status_check: bool = False
    auto_submit: bool = False  # connector TIDAK boleh submit otomatis kecuali eksplisit diizinkan


class JobSourceConnector(ABC):
    """Setiap sumber lowongan mengimplementasikan interface ini."""

    name: str

    @abstractmethod
    def capabilities(self) -> Capabilities: ...

    @abstractmethod
    def discover(self, query: SearchQuery) -> AsyncIterator[dict]:
        """Ambil data mentah dari sumber. Harus menghormati rate limit & timeout."""

    @abstractmethod
    def normalize(self, raw: dict) -> JobListing:
        """Ubah data mentah ke ``JobListing`` standar."""
