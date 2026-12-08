"""Valuation workflow: validated request -> methodology -> auditable result.

This is the single entry point used by both the API and the CLI.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import date, datetime, timezone
from typing import Any, Callable

from pydantic import TypeAdapter

from .audit import AuditTrail
from .data.mock import MockCompsProvider, MockIndexProvider
from .errors import VCAuditError
from .methods import ValuationMethod, build_registry
from .models import ValuationRequest, ValuationResult

_REQUEST_ADAPTER: TypeAdapter[Any] = TypeAdapter(ValuationRequest)


def parse_request(payload: dict[str, Any]) -> Any:
    """Validate a raw dict into the request model for its ``method``."""
    return _REQUEST_ADAPTER.validate_python(payload)


class ValuationService:
    def __init__(
        self,
        registry: dict[str, ValuationMethod],
        today: Callable[[], date] = date.today,
    ) -> None:
        self._registry = registry
        self._today = today

    @classmethod
    def with_mock_data(cls) -> "ValuationService":
        return cls(build_registry(MockIndexProvider(), MockCompsProvider()))

    def methods(self) -> dict[str, str]:
        """Available methodology names and their versions."""
        return {name: m.version for name, m in self._registry.items()}

    def value(self, request: Any) -> ValuationResult:
        method = self._registry.get(request.method)
        if method is None:
            raise VCAuditError(f"Unsupported method '{request.method}'")

        as_of = request.as_of_date or self._today()
        trail = AuditTrail()
        if request.as_of_date is None:
            trail.assume(
                "as_of_date",
                as_of.isoformat(),
                "No valuation date supplied; defaulted to today.",
            )

        output = method.run(request, as_of, trail)

        inputs = request.model_dump(mode="json")
        inputs["as_of_date"] = as_of.isoformat()  # record the date actually used
        fingerprint = {
            "inputs": inputs,
            "method": method.name,
            "method_version": method.version,
            "data_sources": [c.model_dump(mode="json") for c in trail.citations],
        }
        return ValuationResult(
            run_id=str(uuid.uuid4()),
            generated_at=datetime.now(timezone.utc),
            company_name=request.company_name,
            method=method.name,
            method_version=method.version,
            as_of_date=as_of,
            fair_value=round(output.fair_value, 2),
            fair_value_low=round(output.fair_value_low, 2),
            fair_value_high=round(output.fair_value_high, 2),
            explanation=output.explanation,
            assumptions=trail.assumptions,
            citations=trail.citations,
            steps=trail.steps,
            warnings=trail.warnings,
            inputs=inputs,
            input_hash=_hash(fingerprint),
        )


def _hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()
