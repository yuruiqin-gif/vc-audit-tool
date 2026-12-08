from datetime import date

import pytest

from vc_audit.data.mock import MockCompsProvider, MockIndexProvider
from vc_audit.methods import build_registry
from vc_audit.models import Citation
from vc_audit.data.providers import IndexObservation, PublicCompany
from vc_audit.service import ValuationService

CITE = Citation(source="test", detail="test data", mocked=True)


class FakeIndex:
    """Index at 100 before 2025-01-01, 150 from then on."""

    def get_close_on_or_before(self, index, on):
        if on >= date(2025, 1, 1):
            return IndexObservation(index, "Test Index", date(2025, 1, 1), 150.0, CITE)
        return IndexObservation(index, "Test Index", date(2024, 1, 1), 100.0, CITE)


class FakeComps:
    def __init__(self, multiples=(4.0, 6.0, 8.0, 10.0, 12.0)):
        self._multiples = multiples

    def list_companies(self):
        return [
            PublicCompany(f"T{i}", f"Test {i}", "saas", m * 100.0, 100.0, CITE)
            for i, m in enumerate(self._multiples)
        ]


@pytest.fixture
def service():
    return ValuationService(
        build_registry(FakeIndex(), FakeComps()), today=lambda: date(2025, 6, 30)
    )


@pytest.fixture
def mock_service():
    return ValuationService(
        build_registry(MockIndexProvider(), MockCompsProvider()),
        today=lambda: date(2026, 11, 30),
    )
