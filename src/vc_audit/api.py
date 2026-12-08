"""HTTP API.

Run with:  uvicorn vc_audit.api:app --reload
Interactive docs are served at /docs.
"""

from __future__ import annotations

from fastapi import Body, FastAPI, Request
from fastapi.responses import JSONResponse

from .errors import VCAuditError
from .cross_check import cross_check
from .models import (
    CrossCheckRequest,
    CrossCheckResult,
    ValuationRequest,
    ValuationResult,
)
from .service import ValuationService

app = FastAPI(
    title="VC Audit Tool",
    description="Auditable fair-value estimates for private portfolio companies.",
    version="1.0.0",
)
service = ValuationService.with_mock_data()


@app.exception_handler(VCAuditError)
async def _domain_error(_: Request, exc: VCAuditError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": type(exc).__name__, "detail": str(exc)},
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/methods")
def methods() -> dict[str, str]:
    """Supported methodologies and their versions."""
    return service.methods()


@app.post("/valuations", response_model=ValuationResult)
def create_valuation(request: ValuationRequest = Body(...)) -> ValuationResult:
    """Estimate fair value and return the full audit trail."""
    return service.value(request)


@app.post("/cross-checks", response_model=CrossCheckResult)
def create_cross_check(request: CrossCheckRequest) -> CrossCheckResult:
    """Value one company with several methods and flag disagreement."""
    return cross_check(service, request)
