from datetime import date

import pytest

from vc_audit.errors import InsufficientDataError
from vc_audit.methods import build_registry
from vc_audit.service import ValuationService, parse_request

from conftest import FakeComps, FakeIndex

BASE = {
    "method": "comps",
    "company_name": "Inflo",
    "sector": "saas",
    "ltm_revenue": 10_000_000,
}


def test_median_multiple_applied_to_revenue(service):
    result = service.value(parse_request(BASE))
    # Peer multiples 4, 6, 8, 10, 12 -> median 8x, quartiles 6x and 10x.
    assert result.fair_value == pytest.approx(80_000_000)
    assert result.fair_value_low == pytest.approx(60_000_000)
    assert result.fair_value_high == pytest.approx(100_000_000)
    assert "8.0x" in result.explanation


def test_illiquidity_discount_reduces_value(service):
    result = service.value(parse_request({**BASE, "illiquidity_discount": 0.25}))
    assert result.fair_value == pytest.approx(60_000_000)
    assert not any("No illiquidity discount" in w for w in result.warnings)


def test_explicit_peer_list_overrides_sector(service):
    request = parse_request({**BASE, "sector": "other", "peer_tickers": ["T0", "T1", "T2", "ZZZ"]})
    result = service.value(request)
    assert result.fair_value == pytest.approx(60_000_000)  # median of 4, 6, 8
    assert any("ZZZ" in w for w in result.warnings)


def test_too_few_peers_is_an_error(service):
    with pytest.raises(InsufficientDataError, match="at least 3"):
        service.value(parse_request({**BASE, "sector": "biotech"}))


def test_mean_statistic():
    service = ValuationService(
        build_registry(FakeIndex(), FakeComps((2.0, 4.0, 12.0))),
        today=lambda: date(2025, 6, 30),
    )
    result = service.value(parse_request({**BASE, "statistic": "mean"}))
    assert result.fair_value == pytest.approx(60_000_000)


def test_net_debt_bridges_enterprise_value_to_equity(service):
    result = service.value(parse_request({**BASE, "net_debt": 20_000_000}))
    # EV $80M less $20M net debt = $60M equity; range bridges the same way.
    assert result.fair_value == pytest.approx(60_000_000)
    assert result.fair_value_low == pytest.approx(40_000_000)
    assert "net debt" in result.explanation
    assert not any("Net debt not supplied" in w for w in result.warnings)


def test_missing_net_debt_is_flagged(service):
    result = service.value(parse_request(BASE))
    assert any("Net debt not supplied" in w for w in result.warnings)


def test_net_debt_larger_than_enterprise_value_is_an_error(service):
    with pytest.raises(InsufficientDataError, match="Net debt"):
        service.value(parse_request({**BASE, "net_debt": 70_000_000}))
