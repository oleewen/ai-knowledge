"""Schema 2 resolution, exact lock replay and official Git index."""


class PackageResolveError(Exception):
    """Resolution failed. ``chain`` and the message are both an `A/B` style path."""

    def __init__(self, chain: str):
        super().__init__(chain)
        self.chain = chain


from . import v2  # noqa: E402
from .v2 import Candidate, CliCandidate, Plan, dump_lock, replay, solve  # noqa: E402

__all__ = [
    "PackageResolveError", "v2", "Candidate", "CliCandidate",
    "Plan", "dump_lock", "replay", "solve",
]
