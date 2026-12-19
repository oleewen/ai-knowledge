"""Compatibility loader: transaction handling lives in distribution/installation."""
import sys
from pathlib import Path as _Path

_agent = _Path(__file__).resolve().parents[4]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))

from modules.platform.distribution import installation as _installation  # noqa: E402

globals().update({name: value for name, value in vars(_installation).items() if not name.startswith("__")})

_state = _installation._state
_remove = _installation._remove


def _main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "restore":
        _installation.rollback_transaction(argv[1])
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
