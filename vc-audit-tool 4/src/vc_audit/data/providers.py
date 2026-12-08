"""Data-provider interfaces.

Valuation logic depends only on these protocols. The mock implementations in
``mock.py`` can be swapped for real market-data clients without touching any
methodology. Every value a provider returns carries the ``Citation`` it should
be attributed to.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Protocol

from ..models import Citation


@dataclass(frozen=True)
class IndexObservation:
    index: str
    name: str
    date: date
    close: float
    citation: Citation


@dataclass(frozen=True)
class PublicCompany:
    ticker: str
    name: str
    sector: str
    enterprise_value: float
    ltm_revenue: float
    citation: Citation


class IndexDataProvider(Protocol):
    def get_close_on_or_before(self, index: str, on: date) -> IndexObservation:
        """Latest close on or before ``on``.

        Raises ``InsufficientDataError`` if the index is unknown or has no
        observation that early, ``DataSourceError`` if the source fails.
        """
        ...


class CompsDataProvider(Protocol):
    def list_companies(self) -> list[PublicCompany]:
        """All public companies available for peer selection.

        Raises ``DataSourceError`` if the source fails.
        """
        ...
