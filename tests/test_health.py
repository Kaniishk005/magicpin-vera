from __future__ import annotations


def test_health_returns_200_and_empty_counts(client):
    response = client.get("/v1/healthz")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["contexts_loaded"] == {
        "category": 0,
        "merchant": 0,
        "customer": 0,
        "trigger": 0,
    }


def test_metadata_matches_schema_and_configuration(client):
    response = client.get("/v1/metadata")

    assert response.status_code == 200
    assert response.json() == {
        "team_name": "Test Team",
        "team_members": ["Tester"],
        "model": "none",
        "approach": "backend foundation",
        "contact_email": "test@example.com",
        "version": "0.1.0-test",
        "submitted_at": "2026-04-26T08:00:00Z",
    }

