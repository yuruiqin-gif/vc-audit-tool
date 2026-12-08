"""Contract every valuation methodology implements."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Protocol

from ..audit import AuditTrail


@dataclass(frozen=True)
class MethodOutput:
    fair_value: float
    fair_value_low: float
    fair_value_high: float
    explanation: str


class ValuationMethod(Protocol):
    #: Matches the ``method`` discriminator on the request.
    name: str
    #: Bumped whenever the calculation changes, so old results stay explainable.
    version: str

    def run(self, request: Any, as_of: date, trail: AuditTrail) -> MethodOutput:
        """Value the company as of ``as_of``, recording every step on ``trail``."""
        ...
