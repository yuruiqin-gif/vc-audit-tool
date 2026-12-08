"""Domain errors.

Every expected failure is a ``VCAuditError`` subclass so the API and CLI can
turn it into a clear message instead of a stack trace.
"""


class VCAuditError(Exception):
    """Base exception for valuation errors."""

    #: HTTP status the API layer should use for this error.
    status_code = 400


class InsufficientDataError(VCAuditError):
    """The data needed to value the company exists but is not adequate
    (e.g. too few comparable companies, no index price before a date)."""

    status_code = 422


class DataSourceError(VCAuditError):
    """An external data source failed or returned something unreadable."""

    status_code = 503
