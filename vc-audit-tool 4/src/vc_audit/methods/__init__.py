"""Valuation methodologies.

To add one (e.g. DCF): write a request model in ``models.py``, add a class
implementing ``ValuationMethod``, and register it in ``build_registry``.
"""

from __future__ import annotations

from ..data.providers import CompsDataProvider, IndexDataProvider
from .base import MethodOutput, ValuationMethod
from .comps import CompsMethod
from .last_round import LastRoundMethod

__all__ = ["MethodOutput", "ValuationMethod", "build_registry"]


def build_registry(
    index_provider: IndexDataProvider, comps_provider: CompsDataProvider
) -> dict[str, ValuationMethod]:
    methods: list[ValuationMethod] = [
        LastRoundMethod(index_provider),
        CompsMethod(comps_provider),
    ]
    return {m.name: m for m in methods}
