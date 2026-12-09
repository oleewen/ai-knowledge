"""Run local docs-okf and the official OKF validator.

Local validation needs Bash 5+. Bash 3.2 and a missing Bash 5+ are reported
and do not execute ``okf-validate.sh``. Official errors fail the run. Warning
codes ``W120`` and ``W125`` are recorded and do not fail a run whose error
count is zero. A missing official validator is ``NOT_RUN`` with exit code 2.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from okf_index.config import IndexConfig

_BASH_FALLBACKS = (
    "/opt/homebrew/bin/bash",
    "/usr/local/bin/bash",
    "/opt/local/bin/bash",
)
_OFFICIAL_RELATIVE = (
    Path("skills/okf-generate/scripts/validate.py"),
    Path("skills/okf/scripts/validate.py"),
)
_NON_BLOCKING_WARNING_CODES = frozenset({"W120", "W125"})


@dataclass(frozen=True)
class ValidationReport:
    """Local and official validation results for one document root."""

    local: dict[str, Any]
    official: dict[str, Any]
    official_path: Optional[str]


def _local_report(
    *,
    ok: bool,
    status: str,
    exit_code: int,
    errors: list[str],
    warnings: list[str],
    message: str,
) -> dict[str, Any]:
    return {
        "ok": ok,
        "status": status,
        "exit_code": exit_code,
        "errors": errors,
        "warnings": warnings,
        "message": message,
    }


def _official_report(
    *,
    ok: bool,
    status: str,
    exit_code: int,
    errors: Any,
    warnings: Any,
    codes: list[str],
    message: str,
) -> dict[str, Any]:
    return {
        "ok": ok,
        "status": status,
        "exit_code": exit_code,
        "errors": errors,
        "warnings": warnings,
        "codes": codes,
        "message": message,
    }


def _not_run(message: str) -> dict[str, Any]:
    return _official_report(
        ok=False,
        status="NOT_RUN",
        exit_code=2,
        errors=[],
        warnings=[],
        codes=[],
        message=message,
    )


def local_script_path(config: IndexConfig) -> Path:
    """Return ``{DOC_DIR}/{AGENT_DIR}/skills/docs-okf/scripts/okf-validate.sh``."""
    return (
        config.doc_root
        / config.agent_tree.name
        / "skills"
        / "docs-okf"
        / "scripts"
        / "okf-validate.sh"
    )


def _knowledge_arg(config: IndexConfig) -> str:
    try:
        return config.knowledge_root.resolve().relative_to(config.repo.resolve()).as_posix()
    except ValueError:
        return str(config.knowledge_root)


def _bash_version(executable: str) -> Optional[str]:
    try:
        result = subprocess.run(
            [executable, "-c", 'printf "%s" "$BASH_VERSION"'],
            capture_output=True,
            text=True,
            timeout=2,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    version = result.stdout.strip()
    return version or None


def _bash_major(version: str) -> Optional[int]:
    head = version.split(".", 1)[0]
    if head.isdigit():
        return int(head)
    return None


def _bash_candidates() -> list[str]:
    raw = [
        os.environ.get("KNOWLEDGE_VALIDATION_BASH"),
        os.environ.get("BASH"),
        shutil.which("bash"),
        *_BASH_FALLBACKS,
    ]
    candidates: list[str] = []
    seen: set[str] = set()
    for value in raw:
        if not value:
            continue
        path = Path(value).expanduser()
        key = str(path)
        if key in seen or not path.is_file():
            continue
        seen.add(key)
        candidates.append(key)
    return candidates


def _resolve_bash5() -> tuple[Optional[str], list[tuple[str, str]]]:
    """Return a Bash 5+ executable and every older Bash that was rejected."""
    rejected: list[tuple[str, str]] = []
    for candidate in _bash_candidates():
        version = _bash_version(candidate)
        if version is None:
            continue
        major = _bash_major(version)
        if major is not None and major >= 5:
            return candidate, rejected
        rejected.append((candidate, version))
    return None, rejected


def _bash_failure_message(rejected: list[tuple[str, str]]) -> str:
    if not rejected:
        return "需要 Bash 5+ 才能运行本地 docs-okf 校验；未找到 Bash 5+。未调用 okf-validate.sh。"
    found = "、".join("Bash %s（%s）" % (version, path) for path, version in rejected)
    return "需要 Bash 5+ 才能运行本地 docs-okf 校验；已发现 %s。未调用 okf-validate.sh。" % found


def _output_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.strip()]


def run_local(config: IndexConfig, consumer_roots: Optional[list[str]] = None) -> dict[str, Any]:
    """Run docs-okf ``okf-validate.sh`` with Bash 5+.

    Nonzero exits stay failures. Bash 3.2, or no Bash 5+ at all, returns a
    failure and does not start the local script. The public knowledge path is
    passed through; docs-okf derives the meta layer from the directory name.
    """
    bash, rejected = _resolve_bash5()
    if bash is None:
        return _local_report(
            ok=False,
            status="FAIL",
            exit_code=2,
            errors=[],
            warnings=[],
            message=_bash_failure_message(rejected),
        )

    script = local_script_path(config)
    if not script.is_file():
        return _local_report(
            ok=False,
            status="FAIL",
            exit_code=2,
            errors=[],
            warnings=[],
            message="缺少本地 docs-okf 校验脚本: %s" % script,
        )

    command = [
        bash,
        str(script),
        "--knowledge",
        _knowledge_arg(config),
    ]
    for consumer_root in consumer_roots or []:
        command.extend(["--consumer-root", consumer_root])
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            cwd=str(config.repo),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return _local_report(
            ok=False,
            status="FAIL",
            exit_code=1,
            errors=[str(exc)],
            warnings=[],
            message="本地 docs-okf 校验未能启动: %s" % exc,
        )

    errors = _output_lines(completed.stderr) or _output_lines(completed.stdout)
    if completed.returncode == 0:
        return _local_report(
            ok=True,
            status="PASS",
            exit_code=0,
            errors=[],
            warnings=[],
            message=completed.stdout.strip(),
        )
    message = completed.stderr.strip() or completed.stdout.strip() or (
        "本地 docs-okf 校验失败（exit %s）" % completed.returncode
    )
    return _local_report(
        ok=False,
        status="FAIL",
        exit_code=completed.returncode,
        errors=errors or [message],
        warnings=[],
        message=message,
    )


def _official_choice(config: IndexConfig, validator: Optional[Path]) -> tuple[Optional[Path], str]:
    if validator is not None:
        path = Path(validator).expanduser()
        if path.is_file():
            return path, ""
        return None, "指定的官方 OKF validator 不存在: %s" % path

    env = os.environ.get("OKF_VALIDATE_PY", "").strip()
    if env:
        path = Path(env).expanduser()
        if path.is_file():
            return path, ""
        return None, "OKF_VALIDATE_PY 指向的官方 validator 不存在: %s" % path

    for relative in _OFFICIAL_RELATIVE:
        path = config.agent_tree / relative
        if path.is_file():
            return path, ""
    return None, (
        "未找到官方 OKF validator（OKF_VALIDATE_PY、"
        "skills/okf-generate/scripts/validate.py、skills/okf/scripts/validate.py）"
    )


def _parse_json(stdout: str) -> Optional[dict[str, Any]]:
    text = stdout.strip()
    if not text:
        return None
    candidates = [text]
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        candidates.append(text[start : end + 1])
    for candidate in candidates:
        try:
            payload = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            return payload
    return None


def _count(value: object) -> Optional[int]:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, list):
        return len(value)
    return None


def _stored(value: object, count: int) -> Any:
    if isinstance(value, list):
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return count


def _append_code(codes: list[str], value: object) -> None:
    if not isinstance(value, str):
        return
    code = value.strip()
    if code and code not in codes:
        codes.append(code)


def _codes(payload: dict[str, Any]) -> list[str]:
    codes: list[str] = []
    raw_codes = payload.get("codes")
    if isinstance(raw_codes, list):
        for item in raw_codes:
            if isinstance(item, dict):
                _append_code(codes, item.get("code"))
            else:
                _append_code(codes, item)
    for key in ("warnings", "errors", "issues", "results"):
        items = payload.get(key)
        if not isinstance(items, list):
            continue
        for item in items:
            if isinstance(item, dict):
                _append_code(codes, item.get("code"))
            elif isinstance(item, str) and item[:1] in {"W", "E"}:
                _append_code(codes, item.split()[0])
    return codes


def _interpret_official(payload: dict[str, Any], exit_code: int) -> dict[str, Any]:
    error_count = _count(payload.get("errors"))
    if error_count is None:
        error_count = _count(payload.get("error_count"))
    if error_count is None:
        error_count = 0 if exit_code == 0 else 1
    warning_count = _count(payload.get("warnings"))
    if warning_count is None:
        warning_count = _count(payload.get("warning_count"))
    if warning_count is None:
        warning_count = 0

    codes = _codes(payload)
    ok = error_count == 0
    noted = [code for code in codes if code in _NON_BLOCKING_WARNING_CODES]
    if ok and warning_count:
        message = "官方 OKF validator 通过，含 %s 个 warning" % warning_count
        if noted:
            message = "%s（%s 不阻断）" % (message, ", ".join(noted))
        elif codes:
            message = "%s（%s）" % (message, ", ".join(codes))
    elif ok:
        message = "官方 OKF validator 通过"
    else:
        message = "官方 OKF validator 报告 %s 个 error" % error_count
    return _official_report(
        ok=ok,
        status="PASS" if ok else "FAIL",
        exit_code=exit_code,
        errors=_stored(payload.get("errors"), error_count),
        warnings=_stored(payload.get("warnings"), warning_count),
        codes=codes,
        message=message,
    )


def run_official(config: IndexConfig, validator: Optional[Path] = None) -> dict[str, Any]:
    """Run ``python3 <validator> <knowledge_root> --json``.

    Resolution order is the explicit path, ``OKF_VALIDATE_PY``, then
    ``okf-generate`` and ``okf`` under ``config.agent_tree``. Error count above
    zero fails. ``W120`` and ``W125`` do not. A missing validator is
    ``NOT_RUN`` and exit code 2.
    """
    path, missing = _official_choice(config, validator)
    if path is None:
        return _not_run(missing)

    command = ["python3", str(path), str(config.knowledge_root), "--json"]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            cwd=str(config.repo),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return _official_report(
            ok=False,
            status="FAIL",
            exit_code=1,
            errors=[],
            warnings=[],
            codes=[],
            message="官方 OKF validator 未能启动: %s" % exc,
        )

    payload = _parse_json(completed.stdout)
    if payload is None:
        detail = completed.stderr.strip() or completed.stdout.strip() or "未返回 JSON"
        return _official_report(
            ok=False,
            status="FAIL",
            exit_code=completed.returncode or 1,
            errors=[],
            warnings=[],
            codes=[],
            message="官方 OKF validator 输出无法解析: %s" % detail,
        )
    return _interpret_official(payload, completed.returncode)


def validate(
    config: IndexConfig,
    official_validator: Optional[Path] = None,
    consumer_roots: Optional[list[str]] = None,
) -> ValidationReport:
    """Run local and official validators without downgrading either result."""
    path, _missing = _official_choice(config, official_validator)
    return ValidationReport(
        local=run_local(config, consumer_roots=consumer_roots),
        official=run_official(config, official_validator),
        official_path=str(path) if path is not None else None,
    )
