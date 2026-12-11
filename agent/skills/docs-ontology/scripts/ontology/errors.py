"""Error taxonomy for the unified docs-ontology CLI.

The CLI must not report every ``ValueError`` as ``UNSUPPORTED``.  Only a request
that names a capability this build does not support is ``UNSUPPORTED``; an
unexpected internal invariant break is ``UNVERIFIED`` so a caller can never
read an internal error as a closed capability answer.
"""
from __future__ import annotations


class UnsupportedRequestError(ValueError):
    """Raised for user input outside the supported capability surface."""


__all__ = ["UnsupportedRequestError"]
