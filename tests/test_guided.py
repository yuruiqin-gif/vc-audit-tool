import pytest

from vc_audit.guided import parse_money, parse_percent, run_guided
from vc_audit.models import CrossCheckResult, ValuationResult

SECTORS = ["fintech", "saas"]


def interview(service, answers):
    """Run guided mode with scripted answers; returns (result, messages)."""
    replies = iter(answers)
    said = []
    result = run_guided(service, SECTORS, ask=lambda _: next(replies), say=said.append)
    return result, said


def test_parse_money_accepts_common_formats():
    assert parse_money("120000000") == 120_000_000
    assert parse_money("$120,000,000") == 120_000_000
    assert parse_money("120M") == 120_000_000
    assert parse_money("1.5b") == 1_500_000_000
    with pytest.raises(ValueError):
        parse_money("-5")


def test_parse_percent_accepts_percent_or_fraction():
    assert parse_percent("20%") == pytest.approx(0.2)
    assert parse_percent("20") == pytest.approx(0.2)
    assert parse_percent("0.2") == pytest.approx(0.2)
    assert parse_percent("0") == 0
    assert parse_percent("0.5%") == pytest.approx(0.005)


def test_round_only_uses_last_round(service):
    result, _ = interview(service, ["Acme", "", "y", "100M", "2024-06-01", "n"])
    assert isinstance(result, ValuationResult)
    assert result.method == "last_round"
    assert result.fair_value == pytest.approx(150_000_000)


def test_revenue_only_uses_comps(service):
    result, _ = interview(service, ["Acme", "", "n", "y", "10M", "saas", "", "25%"])
    assert isinstance(result, ValuationResult)
    assert result.method == "comps"
    assert result.fair_value == pytest.approx(60_000_000)


def test_both_runs_second_opinion_check(service):
    answers = ["Acme", "", "y", "100M", "2024-06-01", "y", "18M", "saas", "", ""]
    result, _ = interview(service, answers)
    assert isinstance(result, CrossCheckResult)
    assert result.status == "consistent"


def test_neither_explains_and_returns_nothing(service):
    result, said = interview(service, ["Acme", "", "n", "n"])
    assert result is None
    assert any("no supported method" in m for m in said)


def test_bad_answers_are_asked_again(service):
    answers = ["Acme", "", "maybe", "y", "lots", "100M", "2024-06-01", "n"]
    result, said = interview(service, answers)
    assert result.fair_value == pytest.approx(150_000_000)
    assert sum("Try again" in m for m in said) == 2


def test_round_after_valuation_date_is_asked_again(service):
    answers = ["Acme", "2025-01-01", "y", "100M", "2025-02-02", "2024-06-01", "n"]
    result, said = interview(service, answers)
    assert result.method == "last_round"
    assert any("on or before the valuation date" in m for m in said)


def test_net_cash_is_added_in_guided_comps(service):
    result, _ = interview(service, ["Acme", "", "n", "y", "10M", "saas", "-5M", "0"])
    assert result.fair_value == pytest.approx(85_000_000)  # 8x * $10M + $5M cash
