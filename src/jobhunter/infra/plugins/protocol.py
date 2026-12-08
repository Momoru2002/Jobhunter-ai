"""Protokol JSON-lines antara JobHunter (induk) dan proses plugin (anak).

Induk -> anak: SATU baris permintaan di stdin (lalu stdin ditutup).
Anak -> induk: baris JSON di stdout, satu pesan per baris. SEMUA pesan dari anak adalah data TIDAK TEPERCAYA:
bentuknya divalidasi ketat (``extra="forbid"``, panjang dibatasi) dan pelanggaran = proses dimatikan.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator

PROTOCOL_VERSION = 1
ACCESS_METHODS = {"public_api", "rss", "partner_api", "authorized_browser"}


def _clip(v: object) -> object:
    return v[:500] if isinstance(v, str) else v


class _Msg(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CapabilitiesEvent(_Msg):
    event: Literal["capabilities"]
    access_method: str = Field(max_length=40)
    supports_status_check: bool = False
    auto_submit: bool = False

    @field_validator("access_method")
    @classmethod
    def _method(cls, v: str) -> str:
        if v not in ACCESS_METHODS:
            raise ValueError("access_method tidak dikenal")
        return v


class JobEvent(_Msg):
    event: Literal["job"]
    listing: dict


class SkipEvent(_Msg):
    event: Literal["skip"]
    reason: str = ""

    @field_validator("reason", mode="before")
    @classmethod
    def _c(cls, v: object) -> object:
        return _clip(v)


class ErrorEvent(_Msg):
    event: Literal["error"]
    message: str = ""

    @field_validator("message", mode="before")
    @classmethod
    def _c(cls, v: object) -> object:
        return _clip(v)


class DoneEvent(_Msg):
    event: Literal["done"]


Event = Annotated[
    CapabilitiesEvent | JobEvent | SkipEvent | ErrorEvent | DoneEvent, Field(discriminator="event")
]
_adapter: TypeAdapter = TypeAdapter(Event)


def parse_event(line: bytes) -> CapabilitiesEvent | JobEvent | SkipEvent | ErrorEvent | DoneEvent:
    """Parse + validasi satu baris. Melempar ``ValueError``/``ValidationError`` bila tidak sesuai skema."""
    return _adapter.validate_json(line)
