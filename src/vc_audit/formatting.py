"""Human-readable number formatting shared by explanations and the CLI."""

from __future__ import annotations


def money(value: float) -> str:
    """Format USD compactly: 80000000 -> '$80.00M'."""
    for threshold, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(value) >= threshold:
            return f"${value / threshold:,.2f}{suffix}"
    return f"${value:,.2f}"


def pct(value: float, signed: bool = True) -> str:
    """Format a ratio as a percentage: 0.1234 -> '+12.3%'."""
    return f"{value * 100:+.1f}%" if signed else f"{value * 100:.1f}%"
