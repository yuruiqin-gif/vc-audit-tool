"""Comparable Company Analysis.

    enterprise value = peer EV/Revenue multiple x company LTM revenue
    equity value     = enterprise value - net debt
    fair value       = equity value x (1 - illiquidity discount)

The result is an equity value, so it is comparable with a post-money valuation.
"""

from __future__ import annotations

import statistics
from datetime import date

from ..audit import AuditTrail
from ..data.providers import CompsDataProvider, PublicCompany
from ..errors import InsufficientDataError
from ..formatting import money, pct
from ..models import CompsRequest
from .base import MethodOutput

#: Fewer peers than this is too thin a basis for a multiple.
MIN_PEERS = 3


class CompsMethod:
    name = "comps"
    version = "1.0.0"

    def __init__(self, comps_provider: CompsDataProvider) -> None:
        self._comps = comps_provider

    def run(self, request: CompsRequest, as_of: date, trail: AuditTrail) -> MethodOutput:
        # 1. Ingest: select the peer group.
        peers = self._select_peers(request, trail)

        # 2. Calculate: EV/Revenue per peer, then the group statistic.
        multiples = {p.ticker: p.enterprise_value / p.ltm_revenue for p in peers}
        values = sorted(multiples.values())
        central = (
            statistics.median(values)
            if request.statistic == "median"
            else statistics.fmean(values)
        )
        q1, _, q3 = statistics.quantiles(values, n=4, method="inclusive")
        trail.step(
            "Compute EV/Revenue for each peer",
            inputs={
                p.ticker: {"enterprise_value": p.enterprise_value, "ltm_revenue": p.ltm_revenue}
                for p in peers
            },
            output={t: round(m, 4) for t, m in multiples.items()},
        )
        trail.step(
            f"Take the peer-group {request.statistic} and interquartile range",
            inputs={"multiples": [round(v, 4) for v in values]},
            output={
                request.statistic: round(central, 4),
                "p25": round(q1, 4),
                "p75": round(q3, 4),
            },
        )

        # 3. Apply: multiple x revenue gives enterprise value.
        enterprise_value = central * request.ltm_revenue
        trail.step(
            "Apply multiple to company LTM revenue",
            inputs={"multiple": round(central, 4), "ltm_revenue": request.ltm_revenue},
            output={"enterprise_value": round(enterprise_value, 2)},
        )

        # 4. Bridge to equity value, then apply any illiquidity discount.
        net_debt = request.net_debt or 0.0
        keep = 1 - request.illiquidity_discount

        def to_fair_value(multiple: float) -> float:
            return (multiple * request.ltm_revenue - net_debt) * keep

        fair_value, low, high = to_fair_value(central), to_fair_value(q1), to_fair_value(q3)
        if low <= 0:
            raise InsufficientDataError(
                f"Net debt of {money(net_debt)} is not covered by the implied "
                "enterprise value across the peer range; comps cannot give a "
                "meaningful equity value."
            )
        trail.step(
            "Subtract net debt and apply illiquidity discount",
            inputs={
                "enterprise_value": round(enterprise_value, 2),
                "net_debt": net_debt,
                "illiquidity_discount": request.illiquidity_discount,
            },
            output={
                "equity_value": round(enterprise_value - net_debt, 2),
                "fair_value": round(fair_value, 2),
                "low": round(low, 2),
                "high": round(high, 2),
            },
        )

        trail.assume(
            "valuation_multiple",
            f"{request.statistic} EV/Revenue",
            "Revenue multiple is used because early-stage companies often have "
            "negative or immaterial EBITDA.",
        )
        trail.assume(
            "net_debt",
            net_debt,
            "Debt minus cash, subtracted from enterprise value to reach equity "
            "value (negative means net cash, which adds value).",
        )
        if request.net_debt is None:
            trail.warn(
                "Net debt not supplied; treated as 0, so enterprise value is "
                "used as equity value."
            )
        trail.assume(
            "illiquidity_discount",
            request.illiquidity_discount,
            "Discount for lack of marketability versus listed peers; supplied "
            "by the auditor (0 means none applied).",
        )
        trail.assume(
            "range_basis",
            "p25-p75 of peer multiples",
            "Range reflects dispersion across the peer group.",
        )
        if request.illiquidity_discount == 0:
            trail.warn(
                "No illiquidity discount applied; public multiples may overstate "
                "the value of a private holding."
            )

        discount_note = (
            f", less a {pct(request.illiquidity_discount, signed=False)} illiquidity discount"
            if request.illiquidity_discount
            else ""
        )
        if net_debt > 0:
            bridge_note = f", less {money(net_debt)} net debt"
        elif net_debt < 0:
            bridge_note = f", plus {money(-net_debt)} net cash"
        else:
            bridge_note = ""
        explanation = (
            f"Valuation based on peer-group {request.statistic} EV/Revenue multiple of "
            f"{central:.1f}x ({len(peers)} peers: {', '.join(sorted(multiples))}) applied "
            f"to {money(request.ltm_revenue)} LTM revenue for an enterprise value of "
            f"{money(enterprise_value)}{bridge_note}{discount_note}, "
            f"giving an equity value of {money(fair_value)}."
        )
        return MethodOutput(fair_value, low, high, explanation)

    def _select_peers(self, request: CompsRequest, trail: AuditTrail) -> list[PublicCompany]:
        universe = self._comps.list_companies()

        if request.peer_tickers:
            wanted = {t.upper() for t in request.peer_tickers}
            peers = [c for c in universe if c.ticker.upper() in wanted]
            missing = sorted(wanted - {c.ticker.upper() for c in peers})
            if missing:
                trail.warn(f"Requested peers not found in data source: {', '.join(missing)}")
            basis = "explicit peer list supplied by the auditor"
        else:
            sector = request.sector.strip().lower()
            peers = [c for c in universe if c.sector.lower() == sector]
            basis = f"all public companies in sector '{sector}'"

        usable = [c for c in peers if c.ltm_revenue > 0 and c.enterprise_value > 0]
        excluded = sorted(c.ticker for c in peers if c not in usable)
        if excluded:
            trail.warn(f"Peers excluded for non-positive EV or revenue: {', '.join(excluded)}")

        if len(usable) < MIN_PEERS:
            sectors = ", ".join(sorted({c.sector for c in universe}))
            raise InsufficientDataError(
                f"Found {len(usable)} usable peer(s); at least {MIN_PEERS} are required. "
                f"Sectors available: {sectors}"
            )

        for company in usable:
            trail.cite(company.citation)
        trail.step(
            "Select comparable public companies",
            inputs={"basis": basis, "universe_size": len(universe)},
            output={"peers": [f"{c.ticker} ({c.name})" for c in usable]},
        )
        trail.assume("peer_selection", basis, "Peers are assumed comparable in business model.")
        return usable
