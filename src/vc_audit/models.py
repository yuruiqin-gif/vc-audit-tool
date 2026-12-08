"""Input and output schemas.

Requests are a discriminated union on ``method`` so each methodology declares
exactly the inputs it needs and validation errors point at the right field.
The result schema is shared by every methodology: whatever model produced the
number, an auditor always gets the same four things back (value, assumptions,
sources, derivation).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator


# --------------------------------------------------------------------------
# Requests
# --------------------------------------------------------------------------
class _BaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_name: str = Field(min_length=1, description="Portfolio company name.")
    as_of_date: Optional[date] = Field(
        default=None,
        description="Valuation (measurement) date. Defaults to today.",
    )


class LastRoundRequest(_BaseRequest):
    """Last funding round, adjusted for public-market movement since."""

    method: Literal["last_round"]
    last_post_money_valuation: float = Field(gt=0, description="USD.")
    last_round_date: date
    index: str = Field(
        default="NASDAQ_COMPOSITE",
        description="Public index used as the market proxy.",
    )
    sensitivity_pct: float = Field(
        default=0.10,
        ge=0,
        le=1,
        description="Half-width of the reported range around the point estimate.",
    )

    @model_validator(mode="after")
    def _round_not_after_valuation_date(self) -> "LastRoundRequest":
        if self.as_of_date and self.last_round_date > self.as_of_date:
            raise ValueError("last_round_date must be on or before as_of_date")
        return self


class CompsRequest(_BaseRequest):
    """Comparable public companies: peer EV/Revenue applied to LTM revenue,
    bridged from enterprise value to equity value."""

    method: Literal["comps"]
    sector: str = Field(min_length=1)
    ltm_revenue: float = Field(gt=0, description="Last-twelve-months revenue, USD.")
    peer_tickers: Optional[list[str]] = Field(
        default=None,
        description="Override the sector screen with an explicit peer set.",
    )
    statistic: Literal["median", "mean"] = "median"
    net_debt: Optional[float] = Field(
        default=None,
        description="Debt minus cash, USD (negative for net cash). Subtracted "
        "from enterprise value to reach equity value. Treated as 0 if omitted.",
    )
    illiquidity_discount: float = Field(
        default=0.0,
        ge=0,
        lt=1,
        description="Discount for lack of marketability applied to the result.",
    )


ValuationRequest = Annotated[
    Union[LastRoundRequest, CompsRequest], Field(discriminator="method")
]


# --------------------------------------------------------------------------
# Result
# --------------------------------------------------------------------------
class Citation(BaseModel):
    """Where a piece of data came from."""

    source: str
    detail: str
    retrieved: Optional[str] = None
    mocked: bool = False


class Assumption(BaseModel):
    """A judgement or default that influenced the result."""

    name: str
    value: Any
    rationale: str


class AuditStep(BaseModel):
    """One step of the derivation, with the numbers that went in and came out."""

    order: int
    description: str
    inputs: dict[str, Any] = Field(default_factory=dict)
    output: dict[str, Any] = Field(default_factory=dict)


class ValuationResult(BaseModel):
    run_id: str
    generated_at: datetime
    company_name: str
    method: str
    method_version: str
    as_of_date: date
    currency: str = "USD"

    fair_value: float
    fair_value_low: float
    fair_value_high: float

    explanation: str
    assumptions: list[Assumption]
    citations: list[Citation]
    steps: list[AuditStep]
    warnings: list[str]

    #: The inputs as used (defaults such as the valuation date filled in), and
    #: a hash of those inputs, the method version and the data sources cited.
    #: Two results with the same hash came from the same inputs and data.
    inputs: dict[str, Any]
    input_hash: str


# --------------------------------------------------------------------------
# Second-opinion check (same company, several methodologies)
# --------------------------------------------------------------------------
class CrossCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_name: str = Field(min_length=1)
    valuations: list[ValuationRequest] = Field(
        min_length=2, description="One request per methodology to compare."
    )
    tolerance_pct: float = Field(
        default=0.25,
        gt=0,
        description="Largest divergence between methods accepted without review.",
    )

    @model_validator(mode="after")
    def _same_company_distinct_methods(self) -> "CrossCheckRequest":
        names = {v.company_name for v in self.valuations}
        if names != {self.company_name}:
            raise ValueError("every valuation must be for company_name")
        methods = [v.method for v in self.valuations]
        if len(set(methods)) != len(methods):
            raise ValueError("each valuation must use a different method")
        dates = {v.as_of_date for v in self.valuations}
        if len(dates) > 1:
            raise ValueError("every valuation must use the same as_of_date")
        return self


class CrossCheckResult(BaseModel):
    company_name: str
    status: Literal["consistent", "review_required"]
    divergence_pct: float
    tolerance_pct: float
    ranges_overlap: bool
    lowest_estimate: float
    highest_estimate: float
    summary: str
    #: The full, individually auditable result of each methodology.
    valuations: list[ValuationResult]
