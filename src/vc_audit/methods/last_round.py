"""Last Round (Market-Adjusted) valuation.

    fair value = last post-money valuation x (index at valuation date / index at round date)
"""

from __future__ import annotations

from datetime import date

from ..audit import AuditTrail
from ..data.providers import IndexDataProvider
from ..formatting import money, pct
from ..models import LastRoundRequest
from .base import MethodOutput

#: Index data older than this relative to the date requested gets a warning.
MAX_PRICE_GAP_DAYS = 35
#: A round older than this is weak evidence of current value.
STALE_ROUND_DAYS = 540


class LastRoundMethod:
    name = "last_round"
    version = "1.0.0"

    def __init__(self, index_provider: IndexDataProvider) -> None:
        self._index = index_provider

    def run(
        self, request: LastRoundRequest, as_of: date, trail: AuditTrail
    ) -> MethodOutput:
        # 1. Ingest: index level at the round date and at the valuation date.
        start = self._index.get_close_on_or_before(request.index, request.last_round_date)
        end = self._index.get_close_on_or_before(request.index, as_of)
        trail.cite(start.citation)
        trail.cite(end.citation)
        trail.step(
            f"Look up {start.name} at the round date and the valuation date",
            inputs={
                "index": request.index,
                "last_round_date": request.last_round_date.isoformat(),
                "as_of_date": as_of.isoformat(),
            },
            output={
                "start_observation": {"date": start.date.isoformat(), "close": start.close},
                "end_observation": {"date": end.date.isoformat(), "close": end.close},
            },
        )
        for label, wanted, got in (
            ("round date", request.last_round_date, start.date),
            ("valuation date", as_of, end.date),
        ):
            gap = (wanted - got).days
            if gap > MAX_PRICE_GAP_DAYS:
                trail.warn(
                    f"Nearest index observation to the {label} ({wanted.isoformat()}) "
                    f"is {gap} days earlier ({got.isoformat()})."
                )

        # 2. Calculate: percentage change in the index.
        change = end.close / start.close - 1
        trail.step(
            "Compute index change between the two observations",
            inputs={"start_close": start.close, "end_close": end.close},
            output={"index_change": round(change, 6)},
        )

        # 3. Apply: move the last-round valuation by the same percentage.
        fair_value = request.last_post_money_valuation * (1 + change)
        low = fair_value * (1 - request.sensitivity_pct)
        high = fair_value * (1 + request.sensitivity_pct)
        trail.step(
            "Apply index change to the last post-money valuation",
            inputs={
                "last_post_money_valuation": request.last_post_money_valuation,
                "index_change": round(change, 6),
            },
            output={"fair_value": round(fair_value, 2)},
        )
        trail.step(
            "Derive range from the sensitivity band",
            inputs={"sensitivity_pct": request.sensitivity_pct},
            output={"low": round(low, 2), "high": round(high, 2)},
        )

        trail.assume(
            "market_proxy",
            request.index,
            "The company's value is assumed to move one-for-one with this index "
            "(beta of 1); no company-specific performance adjustment is made.",
        )
        trail.assume(
            "last_round_is_fair_value",
            True,
            "The last round is treated as an arm's-length price at its date; "
            "deal terms such as liquidation preferences are not adjusted for.",
        )
        trail.assume(
            "sensitivity_pct",
            request.sensitivity_pct,
            "Range is the point estimate plus or minus this band.",
        )

        age = (as_of - request.last_round_date).days
        if age > STALE_ROUND_DAYS:
            trail.warn(
                f"Last round is {age} days old; consider corroborating with "
                "another methodology (e.g. comps)."
            )

        explanation = (
            f"Last post-money valuation of {money(request.last_post_money_valuation)} "
            f"({request.last_round_date.isoformat()}) adjusted by the {pct(change)} "
            f"change in {start.name} from {start.date.isoformat()} "
            f"({start.close:,.2f}) to {end.date.isoformat()} ({end.close:,.2f}), "
            f"giving {money(fair_value)}."
        )
        return MethodOutput(fair_value, low, high, explanation)
