"""Command-line interface.

    vc-audit value sample_inputs/last_round.json          # readable report
    vc-audit value sample_inputs/comps.json --json        # full JSON result
    vc-audit cross-check sample_inputs/cross_check.json   # second-opinion check
    vc-audit guided                                       # answer questions instead
    vc-audit methods
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from .cross_check import cross_check
from .data.mock import MockCompsProvider
from .errors import VCAuditError
from .formatting import money, pct
from .guided import run_guided
from .models import CrossCheckRequest, CrossCheckResult, ValuationResult
from .service import ValuationService, parse_request


def render_report(result: ValuationResult) -> str:
    """Format a valuation result for the terminal."""
    lines = [
        f"FAIR VALUE ESTIMATE: {result.company_name}",
        f"Method: {result.method} v{result.method_version}   "
        f"As of: {result.as_of_date.isoformat()}",
        "",
        f"  Fair value : {money(result.fair_value)}",
        f"  Range      : {money(result.fair_value_low)} to {money(result.fair_value_high)}",
        "",
        "HOW IT WAS DERIVED",
        f"  {result.explanation}",
        "",
        "STEPS",
    ]
    for step in result.steps:
        lines.append(f"  {step.order}. {step.description}")
        lines.append(f"       -> {json.dumps(step.output)}")
    lines += ["", "ASSUMPTIONS"]
    lines += [f"  - {a.name} = {a.value}: {a.rationale}" for a in result.assumptions]
    lines += ["", "DATA SOURCES"]
    for c in result.citations:
        tag = " [mocked]" if c.mocked else ""
        retrieved = f", retrieved {c.retrieved}" if c.retrieved else ""
        lines.append(f"  - {c.source}{tag}: {c.detail}{retrieved}")
    if result.warnings:
        lines += ["", "WARNINGS"]
        lines += [f"  ! {w}" for w in result.warnings]
    lines += ["", f"Run {result.run_id}   Input hash {result.input_hash[:12]}"]
    return "\n".join(lines)


def render_cross_check(result: CrossCheckResult) -> str:
    """Format a second-opinion result for the terminal."""
    flag = "CONSISTENT" if result.status == "consistent" else "REVIEW REQUIRED"
    lines = [
        f"SECOND-OPINION CHECK: {result.company_name}   [{flag}]",
        "",
        f"  {'Method':<12} {'Fair value':>12}   Range",
    ]
    for v in result.valuations:
        lines.append(
            f"  {v.method:<12} {money(v.fair_value):>12}   "
            f"{money(v.fair_value_low)} to {money(v.fair_value_high)}"
        )
    lines += [
        "",
        f"  Divergence : {pct(result.divergence_pct, signed=False)} "
        f"(tolerance {pct(result.tolerance_pct, signed=False)})",
        f"  Ranges     : {'overlap' if result.ranges_overlap else 'do not overlap'}",
        "",
        f"  {result.summary}",
    ]
    for v in result.valuations:
        lines += ["", "-" * 72, render_report(v)]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vc-audit", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    value = sub.add_parser("value", help="Value a company from a JSON input file")
    value.add_argument("input", type=Path, help="Path to a JSON request ('-' for stdin)")
    value.add_argument("--json", action="store_true", help="Print the full JSON result")
    check = sub.add_parser(
        "cross-check", help="Value one company with several methods and compare"
    )
    check.add_argument("input", type=Path, help="Path to a JSON request ('-' for stdin)")
    check.add_argument("--json", action="store_true", help="Print the full JSON result")
    sub.add_parser("guided", help="Answer questions and let the tool pick the method")
    sub.add_parser("methods", help="List supported methodologies")
    args = parser.parse_args(argv)

    service = ValuationService.with_mock_data()
    if args.command == "methods":
        for name, version in service.methods().items():
            print(f"{name} (v{version})")
        return 0

    if args.command == "guided":
        return _guided(service)

    try:
        raw = sys.stdin.read() if str(args.input) == "-" else args.input.read_text()
        payload = json.loads(raw)
        if args.command == "cross-check":
            result = cross_check(service, CrossCheckRequest.model_validate(payload))
            report = render_cross_check(result)
        else:
            result = service.value(parse_request(payload))
            report = render_report(result)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Could not read input: {exc}", file=sys.stderr)
        return 2
    except ValidationError as exc:
        print(f"Invalid input:\n{_explain(exc)}", file=sys.stderr)
        return 2
    except VCAuditError as exc:
        print(f"Valuation failed: {exc}", file=sys.stderr)
        return 1

    print(result.model_dump_json(indent=2) if args.json else report)
    return 0


def _explain(exc: ValidationError) -> str:
    """One readable line per problem instead of pydantic's raw dump."""
    lines = []
    for error in exc.errors():
        field = ".".join(str(part) for part in error["loc"]) or "input"
        message = error["msg"].removeprefix("Value error, ")
        lines.append(f"  - {field}: {message}")
    return "\n".join(lines)


def _guided(service: ValuationService) -> int:
    try:
        sectors = sorted({c.sector for c in MockCompsProvider().list_companies()})
        result = run_guided(service, sectors)
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled.", file=sys.stderr)
        return 130
    except ValidationError as exc:
        print(f"Invalid input:\n{_explain(exc)}", file=sys.stderr)
        return 2
    except VCAuditError as exc:
        print(f"Valuation failed: {exc}", file=sys.stderr)
        return 1
    if result is None:
        return 1
    if isinstance(result, CrossCheckResult):
        print(render_cross_check(result))
    else:
        print(render_report(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
