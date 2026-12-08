from datetime import date

import pytest
from pydantic import ValidationError

from vc_audit.errors import InsufficientDataError
from vc_audit.service import parse_request

BASE = {
    "method": "last_round",
    "company_name": "Basis AI",
    "last_post_money_valuation": 100_000_000,
    "last_round_date": "2024-06-01",
}


def test_applies_index_change_to_last_round(service):
    result = service.value(parse_request(BASE))
    # Index moved 100 -> 150 (+50%), so $100M becomes $150M.
    assert result.fair_value == pytest.approx(150_000_000)
    assert result.fair_value_low == pytest.approx(135_000_000)
    assert result.fair_value_high == pytest.approx(165_000_000)


def test_result_is_auditable(service):
    result = service.value(parse_request(BASE))
    assert [s.order for s in result.steps] == [1, 2, 3, 4]
    assert result.citations and result.citations[0].mocked
    assert {a.name for a in result.assumptions} >= {"market_proxy", "as_of_date"}
    assert "+50.0%" in result.explanation
    assert result.as_of_date == date(2025, 6, 30)


def test_same_inputs_give_same_hash(service):
    first = service.value(parse_request(BASE))
    second = service.value(parse_request(dict(BASE)))
    assert first.input_hash == second.input_hash
    assert first.run_id != second.run_id


def test_warns_when_round_is_stale(service):
    result = service.value(parse_request({**BASE, "last_round_date": "2022-01-01"}))
    assert any("days old" in w for w in result.warnings)


def test_rejects_round_after_valuation_date():
    with pytest.raises(ValidationError):
        parse_request({**BASE, "as_of_date": "2024-01-01"})


def test_rejects_non_positive_valuation():
    with pytest.raises(ValidationError):
        parse_request({**BASE, "last_post_money_valuation": 0})


def test_unknown_index_is_a_clear_error(mock_service):
    with pytest.raises(InsufficientDataError, match="Unknown index"):
        mock_service.value(parse_request({**BASE, "index": "FTSE"}))


def test_no_index_data_before_round_date(mock_service):
    with pytest.raises(InsufficientDataError, match="on or before"):
        mock_service.value(parse_request({**BASE, "last_round_date": "2019-01-01"}))


def test_hash_reflects_the_valuation_date_actually_used(service):
    defaulted = service.value(parse_request(BASE))  # today is 2025-06-30 in tests
    explicit = service.value(parse_request({**BASE, "as_of_date": "2025-06-30"}))
    other_day = service.value(parse_request({**BASE, "as_of_date": "2025-03-31"}))
    assert defaulted.inputs["as_of_date"] == "2025-06-30"
    assert defaulted.input_hash == explicit.input_hash
    assert defaulted.input_hash != other_day.input_hash
