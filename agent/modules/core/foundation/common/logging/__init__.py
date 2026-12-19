"""Single-line diagnostics. The caller controls exit status."""
import json
import re
import sys

_SECRET = re.compile(r"password|passwd|secret|token|authorization|cookie|api[_-]?key", re.I)


def _clean(value):
    if isinstance(value, dict):
        return {k: "[redacted]" if _SECRET.search(k) else _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(x) for x in value]
    if isinstance(value, str):
        value = re.sub(r"(?i)(https?://)[^/\s@]+@", r"\1[redacted]@", value)
        return re.sub(r"(?i)(bearer\s+|(?:password|token|secret|api[_-]?key)\s*[:=]\s*)[^\s&]+",
                      r"\1[redacted]", value)
    return value


def emit(level, message, *, stream=None, fields=None):
    if level not in {"debug", "info", "warning", "error"}:
        raise ValueError(level)
    record = dict(level=level, message=_clean(message), fields=_clean(fields or {}))
    line = json.dumps(record, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"
    target = sys.stderr if stream is None else stream
    if target.write(line) != len(line):
        raise OSError("short log write")
    target.flush()
