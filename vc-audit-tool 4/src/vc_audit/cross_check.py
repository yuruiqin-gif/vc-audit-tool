"""Second-opinion check.

Values the same company with two or more methodologies and flags large
differences between the estimates.

Agreement is supporting evidence, not proof: both methods can share a flawed
input (the same market data, an unrepresentative peer set), so "consistent"
means "no red flag from this check", never "correct".

    divergence = (highest estimate - lowest estimate) / average estimate
"""

from __future__ import annotations

from statistics import fmean

from .formatting import money, pct
from .models import CrossCheckRequest, CrossCheckResult, ValuationResult
from .service import ValuationService


def cross_check(service: ValuationService, request: CrossCheckRequest) -> CrossCheckResult:
    results = [service.value(v) for v in request.valuations]

    lowest = min(results, key=lambda r: r.fair_value)
    highest = max(results, key=lambda r: r.fair_value)
    divergence = round(
        (highest.fair_value - lowest.fair_value) / fmean(r.fair_value for r in results),
        4,
    )
    overlap = _ranges_overlap(results)
    consistent = divergence <= request.tolerance_pct

    if consistent:
        verdict = (
            f"Methods agree within the {pct(request.tolerance_pct, signed=False)} "
            "tolerance. Agreement supports the estimate but does not prove it; "
            "the inputs to each method still need review."
        )
    else:
        verdict = (
            f"Methods disagree by more than the {pct(request.tolerance_pct, signed=False)} "
            f"tolerance; review the inputs to '{lowest.method}' and '{highest.method}' "
            "before relying on either."
        )
    summary = (
        f"{len(results)} methods value {request.company_name} between "
        f"{money(lowest.fair_value)} ({lowest.method}) and {money(highest.fair_value)} "
        f"({highest.method}), a divergence of {pct(divergence, signed=False)}. "
        f"Their ranges {'overlap' if overlap else 'do not overlap'}. {verdict}"
    )

    return CrossCheckResult(
        company_name=request.company_name,
        status="consistent" if consistent else "review_required",
        divergence_pct=divergence,
        tolerance_pct=request.tolerance_pct,
        ranges_overlap=overlap,
        lowest_estimate=lowest.fair_value,
        highest_estimate=highest.fair_value,
        summary=summary,
        valuations=results,
    )


def _ranges_overlap(results: list[ValuationResult]) -> bool:
    """True if there is a value that sits inside every method's range."""
    return max(r.fair_value_low for r in results) <= min(r.fair_value_high for r in results)
