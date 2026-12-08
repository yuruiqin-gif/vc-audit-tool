import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from vc_audit.api import app
from vc_audit.cross_check import cross_check
from vc_audit.models import CrossCheckRequest

LAST_ROUND = {
    "method": "last_round",
    "company_name": "Basis AI",
    "last_post_money_valuation": 100_000_000,
    "last_round_date": "2024-06-01",
}  # -> $150M (range $135M-$165M) with the fake index


def comps(revenue):
    # Fake peers have a median multiple of 8x (quartiles 6x-10x).
    return {"method": "comps", "company_name": "Basis AI", "sector": "saas", "ltm_revenue": revenue}


def request(*valuations, **extra):
    return CrossCheckRequest.model_validate(
        {"company_name": "Basis AI", "valuations": list(valuations), **extra}
    )


def test_methods_that_agree_are_consistent(service):
    result = cross_check(service, request(LAST_ROUND, comps(18_000_000)))  # $144M
    assert result.status == "consistent"
    assert result.divergence_pct == pytest.approx(6 / 147, abs=1e-4)
    assert result.ranges_overlap
    assert len(result.valuations) == 2


def test_methods_that_disagree_need_review(service):
    result = cross_check(service, request(LAST_ROUND, comps(5_000_000)))  # $40M
    assert result.status == "review_required"
    assert not result.ranges_overlap
    assert result.lowest_estimate == pytest.approx(40_000_000)
    assert "disagree" in result.summary


def test_tolerance_is_configurable(service):
    result = cross_check(service, request(LAST_ROUND, comps(18_000_000), tolerance_pct=0.01))
    assert result.status == "review_required"


def test_needs_two_different_methods():
    with pytest.raises(ValidationError):
        request(LAST_ROUND)
    with pytest.raises(ValidationError):
        request(LAST_ROUND, LAST_ROUND)


def test_rejects_mixed_companies():
    with pytest.raises(ValidationError):
        request(LAST_ROUND, {**comps(1_000_000), "company_name": "Inflo"})


def test_cross_check_endpoint():
    body = {
        "company_name": "Basis AI",
        "valuations": [
            {**LAST_ROUND, "last_round_date": "2025-03-14", "as_of_date": "2026-11-30"},
            {**comps(18_000_000), "as_of_date": "2026-11-30"},
        ],
    }
    response = TestClient(app).post("/cross-checks", json=body)
    assert response.status_code == 200
    assert response.json()["status"] in {"consistent", "review_required"}
