"""Interactive input for valuations.

Asks the auditor what evidence they have for the company and chooses the
workflow from the answers:

    funding round only      -> last-round valuation
    revenue only            -> comparable-companies valuation
    both                    -> both, plus the second-opinion check
    neither                 -> explains that no supported method applies

The questions only build a request; the same validated models and service do
the valuation, so guided results are identical to file or API results.

``ask`` and ``say`` are injected so the conversation can be tested without a
terminal.
"""

from __future__ import annotations

from datetime import date
from typing import Callable, Optional, TypeVar

from .cross_check import cross_check
from .models import CrossCheckRequest, CrossCheckResult, ValuationResult
from .service import ValuationService, parse_request

T = TypeVar("T")
Ask = Callable[[str], str]
Say = Callable[[str], None]

_SUFFIXES = {"k": 1e3, "m": 1e6, "b": 1e9}


def parse_amount(text: str) -> float:
    """Accept '120000000', '120,000,000', '$120M', '1.5b', '-6M'."""
    cleaned = text.strip().lower().replace("$", "").replace(",", "").replace(" ", "")
    scale = _SUFFIXES.get(cleaned[-1:], 1)
    if scale != 1:
        cleaned = cleaned[:-1]
    return float(cleaned) * scale


def parse_money(text: str) -> float:
    """Like ``parse_amount`` but must be greater than zero."""
    value = parse_amount(text)
    if value <= 0:
        raise ValueError("must be greater than zero")
    return value


def parse_percent(text: str) -> float:
    """Return a fraction below 1.

    A trailing '%' always means percent ('0.5%' -> 0.005). Without it, values
    of 1 or more are read as percent ('20' -> 0.2) and smaller ones as a
    fraction ('0.2' -> 0.2).
    """
    cleaned = text.strip()
    value = float(cleaned.rstrip("%"))
    fraction = value / 100 if cleaned.endswith("%") or value >= 1 else value
    if not 0 <= fraction < 1:
        raise ValueError("must be between 0% and 99%")
    return fraction


def parse_yes_no(text: str) -> bool:
    answer = text.strip().lower()
    if answer in {"y", "yes"}:
        return True
    if answer in {"n", "no"}:
        return False
    raise ValueError("answer y or n")


def run_guided(
    service: ValuationService,
    sectors: list[str],
    ask: Ask = input,
    say: Say = print,
    today: Callable[[], date] = date.today,
) -> Optional[ValuationResult | CrossCheckResult]:
    """Interview the auditor and return the result, or None if nothing applies."""

    def prompt(question: str, parse: Callable[[str], T], default: Optional[str] = None) -> T:
        """Ask until the answer parses; an empty answer takes the default."""
        hint = f" [{default}]" if default is not None else ""
        while True:
            raw = ask(f"{question}{hint}: ").strip() or (default or "")
            try:
                return parse(raw)
            except ValueError as exc:
                say(f"  Sorry, I couldn't use that ({exc}). Try again.")

    def non_empty(text: str) -> str:
        if not text.strip():
            raise ValueError("required")
        return text.strip()

    def known_sector(text: str) -> str:
        sector = text.strip().lower()
        if sector not in sectors:
            raise ValueError(f"choose one of: {', '.join(sectors)}")
        return sector

    def round_date(text: str) -> date:
        value = date.fromisoformat(text.strip())
        if value > as_of:
            raise ValueError(
                f"the round must be on or before the valuation date, {as_of.isoformat()}"
            )
        return value

    company = prompt("Company name", non_empty)
    as_of = prompt("Valuation date (YYYY-MM-DD)", date.fromisoformat, today().isoformat())
    common = {"company_name": company, "as_of_date": as_of.isoformat()}
    requests: list[dict] = []

    if prompt("Has the company raised a priced funding round? (y/n)", parse_yes_no):
        requests.append(
            {
                **common,
                "method": "last_round",
                "last_post_money_valuation": prompt(
                    "  Post-money valuation at that round (e.g. 120M)", parse_money
                ),
                "last_round_date": prompt(
                    "  Date of that round (YYYY-MM-DD)", round_date
                ).isoformat(),
            }
        )

    if prompt("Do you know its revenue for the last 12 months? (y/n)", parse_yes_no):
        requests.append(
            {
                **common,
                "method": "comps",
                "ltm_revenue": prompt("  Last-12-months revenue (e.g. 10M)", parse_money),
                "sector": prompt(f"  Sector ({', '.join(sectors)})", known_sector),
                "net_debt": prompt(
                    "  Net debt: debt minus cash, negative if net cash (e.g. -5M)",
                    parse_amount,
                    "0",
                ),
                "illiquidity_discount": prompt(
                    "  Illiquidity discount (e.g. 20%)", parse_percent, "0"
                ),
            }
        )

    if not requests:
        say(
            "\nNeither a funding round nor revenue is available, so no supported "
            "method applies. Obtain one of these before valuing the company."
        )
        return None

    if len(requests) == 1:
        say(f"\nOne source of evidence: using the '{requests[0]['method']}' method.\n")
        return service.value(parse_request(requests[0]))

    say("\nTwo sources of evidence: running both methods and a second-opinion check.\n")
    return cross_check(
        service,
        CrossCheckRequest.model_validate({"company_name": company, "valuations": requests}),
    )
