from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from jobhunter.core.domain.models import (
    CandidateProfile,
    Education,
    Experience,
    JobListing,
    WorkArrangement,
)
from jobhunter.core.services.applications import ApplicationService
from jobhunter.core.services.store import Store
from jobhunter.infra.db.session import init_db, make_engine, make_session_factory

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def store() -> Store:
    engine = make_engine(":memory:")
    init_db(engine)
    return Store(make_session_factory(engine))


@pytest.fixture
def apps(store: Store) -> ApplicationService:
    return ApplicationService(store)


@pytest.fixture
def profile() -> CandidateProfile:
    return CandidateProfile(
        name="Budi Santoso",
        email="budi@example.com",
        skills=["Python", "SQL", "Docker", "Git"],
        experiences=[Experience(company="Acme", title="Intern", start_year=2024, end_year=2025,
                                skills=["python"])],
        education=[Education(institution="Univ Contoh", degree="S1", field="Informatika")],
        languages=["indonesia", "english"],
        desired_roles=["python developer"],
        preferred_countries=["indonesia"],
        work_arrangements=[WorkArrangement.REMOTE],
        salary_min=8_000_000,
        currency="IDR",
        work_authorizations=["indonesia"],
    )


@pytest.fixture
def job() -> JobListing:
    return JobListing(
        source="greenhouse:acme", external_id="1001", title="Junior Python Developer",
        company_name="Acme", location="Remote - Indonesia", country="Indonesia",
        work_arrangement=WorkArrangement.REMOTE, required_skills=["python", "sql", "docker"],
        preferred_skills=["kubernetes"], min_experience_years=1, education_requirement="S1",
        application_url="https://boards.greenhouse.io/acme/jobs/1001",
    )


@pytest.fixture
def greenhouse_payload() -> dict:
    return json.loads((FIXTURES / "greenhouse_board.json").read_text(encoding="utf-8"))


PUBLIC_IP = "93.184.216.34"


async def public_resolver(host: str, port: int) -> list[str]:
    """Resolver DNS tiruan: semua nama -> satu IP publik (tes tidak boleh memakai DNS sungguhan)."""
    return [PUBLIC_IP]


def mock_transport(handler) -> httpx.MockTransport:
    return httpx.MockTransport(handler)
