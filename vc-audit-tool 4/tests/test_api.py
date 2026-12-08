from fastapi.testclient import TestClient

from vc_audit.api import app

client = TestClient(app)


def test_health_and_methods():
    assert client.get("/health").json() == {"status": "ok"}
    assert set(client.get("/methods").json()) == {"last_round", "comps"}


def test_valuation_endpoint_returns_audit_trail():
    response = client.post(
        "/valuations",
        json={
            "method": "comps",
            "company_name": "Inflo",
            "sector": "saas",
            "ltm_revenue": 10_000_000,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["fair_value"] > 0
    assert body["steps"] and body["citations"] and body["assumptions"]


def test_invalid_input_is_422():
    response = client.post("/valuations", json={"method": "comps", "company_name": "X"})
    assert response.status_code == 422


def test_domain_error_is_reported_cleanly():
    response = client.post(
        "/valuations",
        json={
            "method": "comps",
            "company_name": "X",
            "sector": "biotech",
            "ltm_revenue": 1_000_000,
        },
    )
    assert response.status_code == 422
    assert response.json()["error"] == "InsufficientDataError"
