"""Mock data providers backed by JSON fixtures.

The fixtures are synthetic (fictional companies, made-up index levels) and are
labelled as mocked in every citation, so no output can be mistaken for real
market data.
"""

from __future__ import annotations

import json
from bisect import bisect_right
from datetime import date
from pathlib import Path
from typing import Any

from ..errors import DataSourceError, InsufficientDataError
from ..models import Citation
from .providers import IndexObservation, PublicCompany

FIXTURES = Path(__file__).parent / "fixtures"


def _load(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise DataSourceError(f"Could not read data source {path.name}: {exc}") from exc


class MockIndexProvider:
    def __init__(self, path: Path = FIXTURES / "index_prices.json") -> None:
        self._path = path

    def get_close_on_or_before(self, index: str, on: date) -> IndexObservation:
        data = _load(self._path)
        series = data.get("indices", {}).get(index)
        if series is None:
            known = ", ".join(sorted(data.get("indices", {})))
            raise InsufficientDataError(f"Unknown index '{index}'. Available: {known}")

        try:
            observations = sorted(
                (date.fromisoformat(o["date"]), float(o["close"]))
                for o in series["observations"]
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise DataSourceError(f"Malformed index data for '{index}': {exc}") from exc

        position = bisect_right([d for d, _ in observations], on)
        if position == 0:
            raise InsufficientDataError(
                f"No {index} observation on or before {on.isoformat()}"
            )
        obs_date, close = observations[position - 1]
        meta = data.get("_meta", {})
        return IndexObservation(
            index=index,
            name=series.get("name", index),
            date=obs_date,
            close=close,
            citation=Citation(
                source=meta.get("source", "Mock index data"),
                detail=f"{series.get('name', index)} closing levels",
                retrieved=meta.get("retrieved"),
                mocked=True,
            ),
        )


class MockCompsProvider:
    def __init__(self, path: Path = FIXTURES / "public_comps.json") -> None:
        self._path = path

    def list_companies(self) -> list[PublicCompany]:
        data = _load(self._path)
        meta = data.get("_meta", {})
        citation = Citation(
            source=meta.get("source", "Mock comps data"),
            detail=f"Enterprise value and revenue, {meta.get('financials_period', 'LTM')}",
            retrieved=meta.get("retrieved"),
            mocked=True,
        )
        try:
            return [
                PublicCompany(
                    ticker=c["ticker"],
                    name=c["name"],
                    sector=c["sector"],
                    enterprise_value=float(c["enterprise_value"]),
                    ltm_revenue=float(c["ltm_revenue"]),
                    citation=citation,
                )
                for c in data["companies"]
            ]
        except (KeyError, TypeError, ValueError) as exc:
            raise DataSourceError(f"Malformed comps data: {exc}") from exc
