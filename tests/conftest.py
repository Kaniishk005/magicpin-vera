from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from vera.app import create_app
from vera.config import Settings


@pytest.fixture
def client(tmp_path) -> Iterator[TestClient]:
    settings = Settings(
        database_path=tmp_path / "state.sqlite3",
        team_name="Test Team",
        team_members=["Tester"],
        model="none",
        approach="backend foundation",
        contact_email="test@example.com",
        version="0.1.0-test",
        submitted_at="2026-04-26T08:00:00Z",
    )
    with TestClient(create_app(settings=settings)) as test_client:
        yield test_client


@pytest.fixture
def context_body():
    def make(
        scope: str,
        context_id: str,
        version: int = 1,
        payload: dict | None = None,
    ) -> dict:
        return {
            "scope": scope,
            "context_id": context_id,
            "version": version,
            "payload": payload or {"id": context_id},
            "delivered_at": "2026-04-26T09:45:00Z",
        }

    return make

