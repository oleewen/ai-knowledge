"""Error taxonomy for the unified docs-ontology CLI.

The CLI must not report every ``ValueError`` as ``UNSUPPORTED``.  Only a request
that names a capability this build does not support is ``UNSUPPORTED``; an
unexpected internal invariant break is ``UNVERIFIED`` so a caller can never
read an internal error as a closed capability answer.  Configuration and
environment breaks are ``ConfigError`` and map to ``EXIT_USAGE`` (3).
"""
from __future__ import annotations


class UnsupportedRequestError(ValueError):
    """Raised for user input outside the supported capability surface."""


class ConfigError(ValueError):
    """Raised for configuration/environment errors (e.g. missing meta schema).

    The unified CLI maps this to ``EXIT_USAGE`` (exit code 3), never to a
    validation status (0/1/2) or query status (1/2).
    """


__all__ = ["UnsupportedRequestError", "ConfigError"]
