"""Records calculations and assumptions during each valuation.

Each methodology writes its steps, assumptions, data sources and warnings to
an ``AuditTrail`` as it runs; the service copies the trail into the result.
"""

from __future__ import annotations

from typing import Any

from .models import Assumption, AuditStep, Citation


class AuditTrail:
    def __init__(self) -> None:
        self.steps: list[AuditStep] = []
        self.assumptions: list[Assumption] = []
        self.citations: list[Citation] = []
        self.warnings: list[str] = []

    def step(
        self,
        description: str,
        inputs: dict[str, Any] | None = None,
        output: dict[str, Any] | None = None,
    ) -> None:
        self.steps.append(
            AuditStep(
                order=len(self.steps) + 1,
                description=description,
                inputs=inputs or {},
                output=output or {},
            )
        )

    def assume(self, name: str, value: Any, rationale: str) -> None:
        self.assumptions.append(Assumption(name=name, value=value, rationale=rationale))

    def cite(self, citation: Citation) -> None:
        if citation not in self.citations:
            self.citations.append(citation)

    def warn(self, message: str) -> None:
        self.warnings.append(message)
