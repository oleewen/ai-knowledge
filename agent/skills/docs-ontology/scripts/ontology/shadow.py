"""Isolated shadow comparison between frozen docs-okf and docs-ontology.

The comparison copies every fixture into separate old/new temporary repos,
runs each engine against its own copy, and normalizes persisted results into
engine-neutral identity, relation, section, FTS, trust, error, and coverage
views. Temporary navigation files are hashed before and after the run; real
fixtures are also checked for source or navigation mutation.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from typing import Any, Iterable, Mapping, Optional, Sequence

from .source import scan_sections

_AGENT_TREE = Path(__file__).resolve().parents[4]
_SOURCE_REPO = _AGENT_TREE.parent
_TOOLS_DIR = _AGENT_TREE / "scripts/tools"
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

from knowledge_validation.trust_v2 import aggregate_status, score_entity  # noqa: E402

AK_IRI = "https://ai-knowledge.local/ontology#"
OFFICIAL_TIER = "unverified"
REFERENCE_STATUS = "NOT_RUN"
BLOCKING_CATEGORIES = frozenset({"identity", "relations", "fts", "trust"})
_METADATA_PREDICATES = frozenset(
    {
        AK_IRI + "id",
        AK_IRI + "fullId",
        AK_IRI + "type",
        AK_IRI + "metaClass",
        AK_IRI + "domainClass",
        AK_IRI + "hierarchy",
        AK_IRI + "title",
        AK_IRI + "description",
        AK_IRI + "timestamp",
        AK_IRI + "perspective",
        AK_IRI + "layerRank",
        AK_IRI + "level",
        AK_IRI + "tags",
    }
)
_TRUST_STATUSES = frozenset({"PASS", "UNVERIFIED", "FAIL", "NOT_RUN", "NOT_APPLICABLE", "LAYER_CROSS"})


@dataclass(frozen=True)
class ShadowFixture:
    """One old/new fixture pair. Equal paths mean the same fixture for both engines."""

    name: str
    old_repo: Path
    new_repo: Path
    queries: tuple[str, ...] = ()
    perspective: Optional[str] = None
    now: Optional[datetime] = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "old_repo", Path(self.old_repo))
        object.__setattr__(self, "new_repo", Path(self.new_repo))
        object.__setattr__(self, "queries", tuple(self.queries))


@dataclass(frozen=True)
class ShadowWaiver:
    """Explicit, frozen compatibility waiver for one trust input mapping."""

    name: str
    category: str
    old: str
    new: str


@dataclass(frozen=True)
class ShadowDifference:
    """One deterministic difference category."""

    category: str
    old: tuple[str, ...]
    new: tuple[str, ...]
    detail: str = ""
    waived: bool = False
    waiver: Optional[str] = None
    blocking: bool = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "blocking", self.category in BLOCKING_CATEGORIES)


@dataclass(frozen=True)
class ShadowReport:
    """Comparison result across one or more fixture pairs."""

    fixtures: tuple[str, ...]
    differences: tuple[ShadowDifference, ...]
    old_errors: tuple[str, ...]
    new_errors: tuple[str, ...]
    old_coverage: Mapping[str, str]
    new_coverage: Mapping[str, str]
    isolated: bool
    deterministic: bool
    retirement_ready: bool
    waivers: tuple[ShadowWaiver, ...] = ()
    search_errors: tuple[str, ...] = ()
    navigation_writes: tuple[str, ...] = ()
    source_writes: tuple[str, ...] = ()

    @property
    def raw_blocking_differences(self) -> tuple[ShadowDifference, ...]:
        return tuple(item for item in self.differences if item.blocking)

    @property
    def blocking_differences(self) -> tuple[ShadowDifference, ...]:
        return tuple(item for item in self.raw_blocking_differences if not item.waived)

    @property
    def non_blocking_differences(self) -> tuple[ShadowDifference, ...]:
        return tuple(item for item in self.differences if not item.blocking or item.waived)

    @property
    def blocking_count(self) -> int:
        return len(self.blocking_differences)

    @property
    def raw_blocking_count(self) -> int:
        return len(self.raw_blocking_differences)

    @property
    def blocking_categories(self) -> frozenset[str]:
        return frozenset(item.category for item in self.blocking_differences)

    @property
    def raw_blocking_categories(self) -> frozenset[str]:
        return frozenset(item.category for item in self.raw_blocking_differences)

    @property
    def ok(self) -> bool:
        return (
            self.blocking_count == 0
            and self.isolated
            and self.deterministic
            and self.retirement_ready
        )

    def differences_for(self, category: str) -> tuple[ShadowDifference, ...]:
        return tuple(item for item in self.differences if item.category == category)

    def to_dict(self) -> dict[str, Any]:
        return {
            "fixtures": list(self.fixtures),
            "ok": self.ok,
            "isolated": self.isolated,
            "deterministic": self.deterministic,
            "retirement_ready": self.retirement_ready,
            "raw_blocking_count": self.raw_blocking_count,
            "raw_blocking_categories": sorted(self.raw_blocking_categories),
            "blocking_count": self.blocking_count,
            "blocking_categories": sorted(self.blocking_categories),
            "waivers": [
                {
                    "name": item.name,
                    "category": item.category,
                    "old": item.old,
                    "new": item.new,
                }
                for item in self.waivers
            ],
            "search_errors": list(self.search_errors),
            "differences": [
                {
                    "category": item.category,
                    "blocking": item.blocking,
                    "waived": item.waived,
                    "waiver": item.waiver,
                    "old": list(item.old),
                    "new": list(item.new),
                    "detail": item.detail,
                }
                for item in self.differences
            ],
            "old_errors": list(self.old_errors),
            "new_errors": list(self.new_errors),
            "old_coverage": dict(sorted(self.old_coverage.items())),
            "new_coverage": dict(sorted(self.new_coverage.items())),
            "navigation_writes": list(self.navigation_writes),
            "source_writes": list(self.source_writes),
        }


@dataclass(frozen=True)
class _Engine:
    name: str
    agent_tree: Path
    script: Path


@dataclass(frozen=True)
class _Outcome:
    ok: bool
    returncode: int
    payload: Mapping[str, Any]
    stderr: str

    @property
    def errors(self) -> tuple[str, ...]:
        values: list[str] = []
        if isinstance(self.payload.get("warnings"), list):
            values.extend(str(item) for item in self.payload["warnings"])
        if isinstance(self.payload.get("errors"), list):
            for item in self.payload["errors"]:
                if isinstance(item, Mapping):
                    values.append(str(item.get("message") or item.get("code") or item))
                else:
                    values.append(str(item))
        if not self.ok:
            error = self.payload.get("error")
            if error:
                values.append(str(error))
            elif self.payload.get("status") and self.payload.get("status") != "PASS":
                values.append(str(self.payload.get("status")))
            if self.stderr.strip():
                values.append(self.stderr.strip())
        return tuple(sorted(set(values)))


@dataclass(frozen=True)
class _Snapshot:
    identities: frozenset[str]
    relations: frozenset[tuple[str, str, str]]
    sections: frozenset[tuple[str, str, int, int, str]]
    fts_hits: Mapping[str, tuple[str, ...]]
    trust: Mapping[str, str]
    trust_inputs: Mapping[str, tuple[str, str, str, Optional[str]]]
    coverage: Mapping[str, str]


def compare_engines(
    old_repo: str | Path,
    new_repo: str | Path,
    fixtures: ShadowFixture | str | Path | Sequence[ShadowFixture | str | Path],
) -> ShadowReport:
    """Compare docs-okf and docs-ontology in isolated temporary repositories."""

    old_engine = _resolve_engine(Path(old_repo), "okf")
    new_engine = _resolve_engine(Path(new_repo), "ontology")
    specs = _coerce_fixtures(fixtures)
    if not specs:
        raise ValueError("shadow fixtures 不能为空")

    differences: list[ShadowDifference] = []
    old_errors: list[str] = []
    new_errors: list[str] = []
    old_coverage: dict[str, str] = {}
    new_coverage: dict[str, str] = {}
    navigation_writes: list[str] = []
    source_writes: list[str] = []
    all_waivers: list[ShadowWaiver] = []
    search_errors: list[str] = []
    deterministic = True

    with tempfile.TemporaryDirectory(prefix="ontology-shadow-") as temp:
        temp_root = Path(temp)
        for index, fixture in enumerate(specs, start=1):
            fixture = _materialize_fixture(fixture, index)
            metadata = _fixture_metadata(fixture)
            queries = tuple(dict.fromkeys((*fixture.queries, *metadata["queries"])))
            perspective = fixture.perspective or str(metadata["perspective"])
            fixture_now: Optional[datetime] = fixture.now or metadata["now"]
            deterministic = deterministic and fixture_now is not None
            now = fixture_now or datetime.now(timezone.utc)
            waivers = tuple(metadata["waivers"])
            all_waivers.extend(waivers)

            old_source_before = _tree_signature(fixture.old_repo)
            new_source_before = _tree_signature(fixture.new_repo)
            old_nav_before = _navigation_signature(fixture.old_repo)
            new_nav_before = _navigation_signature(fixture.new_repo)

            safe = _safe_name(fixture.name, index)
            old_copy = _copy_fixture(fixture.old_repo, temp_root / "old" / safe)
            new_copy = _copy_fixture(fixture.new_repo, temp_root / "new" / safe)
            _prepare_copy(old_copy, old_engine, perspective)
            _prepare_copy(new_copy, new_engine, perspective)
            old_nav_copy_before = _navigation_signature(old_copy)
            new_nav_copy_before = _navigation_signature(new_copy)

            old_outcome = _run_okf(old_engine, old_copy)
            new_outcome = _run_ontology(new_engine, new_copy, perspective)
            old_fts_hits, old_search_ok, old_search_errors = _search_many(old_engine, old_copy, queries, "okf")
            new_fts_hits, new_search_ok, new_search_errors = _search_many(new_engine, new_copy, queries, "ontology")
            old_snapshot = _old_snapshot(
                old_copy / "docs/.knowledge-index/knowledge.sqlite3",
                old_fts_hits,
                now,
                old_outcome,
                old_search_ok,
            )
            new_snapshot = _new_snapshot(
                new_copy / "docs/.knowledge-index/ontology-shadow.sqlite3",
                new_fts_hits,
                now,
                new_outcome,
                new_search_ok,
            )

            prefix = fixture.name
            old_errors.extend("%s: %s" % (prefix, item) for item in old_outcome.errors)
            new_errors.extend("%s: %s" % (prefix, item) for item in new_outcome.errors)
            for key, value in old_snapshot.coverage.items():
                old_coverage["%s:%s" % (prefix, key)] = value
            for key, value in new_snapshot.coverage.items():
                new_coverage["%s:%s" % (prefix, key)] = value

            differences.extend(_compare_snapshots(old_snapshot, new_snapshot))
            if old_search_errors or new_search_errors:
                differences.append(
                    ShadowDifference(
                        "fts",
                        tuple("%s: %s" % (prefix, item) for item in old_search_errors),
                        tuple("%s: %s" % (prefix, item) for item in new_search_errors),
                        "search execution failed; empty hits are not a match",
                    )
                )
                search_errors.extend("%s: %s" % (prefix, item) for item in old_search_errors)
                search_errors.extend("%s: %s" % (prefix, item) for item in new_search_errors)
            differences.extend(_compare_trust(old_snapshot, new_snapshot, waivers))
            differences.extend(
                _set_difference(
                    "errors",
                    old_outcome.errors,
                    new_outcome.errors,
                    "engine errors and warnings",
                )
            )

            if _navigation_signature(old_copy) != old_nav_copy_before:
                navigation_writes.append("%s:old-copy" % prefix)
            if _navigation_signature(new_copy) != new_nav_copy_before:
                navigation_writes.append("%s:new-copy" % prefix)
            if _navigation_signature(fixture.old_repo) != old_nav_before:
                navigation_writes.append("%s:old-source" % prefix)
            if _navigation_signature(fixture.new_repo) != new_nav_before:
                navigation_writes.append("%s:new-source" % prefix)
            if _tree_signature(fixture.old_repo) != old_source_before:
                source_writes.append("%s:old-source" % prefix)
            if _tree_signature(fixture.new_repo) != new_source_before:
                source_writes.append("%s:new-source" % prefix)

    isolated = not navigation_writes and not source_writes
    unique_waivers = tuple(dict.fromkeys(all_waivers))
    # Retirement readiness must never be true while an unwaived blocking
    # difference exists; execution and isolation alone are not enough.
    blocking = tuple(item for item in differences if item.blocking and not item.waived)
    return ShadowReport(
        fixtures=tuple(item.name for item in specs),
        differences=tuple(differences),
        old_errors=tuple(sorted(set(old_errors))),
        new_errors=tuple(sorted(set(new_errors))),
        old_coverage=dict(old_coverage),
        new_coverage=dict(new_coverage),
        isolated=isolated,
        deterministic=deterministic,
        retirement_ready=deterministic and isolated and not search_errors and not blocking,

        waivers=unique_waivers,
        search_errors=tuple(sorted(set(search_errors))),
        navigation_writes=tuple(navigation_writes),
        source_writes=tuple(source_writes),
    )


def _resolve_engine(root: Path, kind: str) -> _Engine:
    root = root.expanduser().resolve()
    if kind == "okf":
        candidates = (
            root / "agent/skills/docs-okf/scripts/okf-index",
            root / ".agents/skills/docs-okf/scripts/okf-index",
            root / "skills/docs-okf/scripts/okf-index",
            root / "scripts/okf-index",
            _AGENT_TREE / "skills/docs-okf/scripts/okf-index",
        )
        name = "docs-okf"
    else:
        candidates = (
            root / "agent/skills/docs-ontology/scripts/knowledge_ontology.py",
            root / ".agents/skills/docs-ontology/scripts/knowledge_ontology.py",
            root / "skills/docs-ontology/scripts/knowledge_ontology.py",
            root / "scripts/knowledge_ontology.py",
            _AGENT_TREE / "skills/docs-ontology/scripts/knowledge_ontology.py",
        )
        name = "docs-ontology"
    script = next((path.resolve() for path in candidates if path.is_file()), None)
    if script is None:
        raise FileNotFoundError("找不到 %s 入口: %s" % (name, root))
    agent_tree = script.parents[3]
    return _Engine(name, agent_tree, script)


def _coerce_fixtures(fixtures: Any) -> list[ShadowFixture]:
    if isinstance(fixtures, ShadowFixture):
        return [fixtures]
    if isinstance(fixtures, (str, Path)):
        fixtures = [fixtures]
    output: list[ShadowFixture] = []
    for index, item in enumerate(fixtures, start=1):
        if isinstance(item, ShadowFixture):
            output.append(item)
        elif isinstance(item, Mapping):
            old = Path(item.get("old") or item.get("old_repo"))
            new = Path(item.get("new") or item.get("new_repo") or old)
            output.append(
                ShadowFixture(
                    str(item.get("name") or "fixture-%d" % index),
                    old,
                    new,
                    tuple(item.get("queries") or ()),
                    item.get("perspective"),
                    _parse_datetime(item.get("now")),
                )
            )
        else:
            path = Path(item)
            output.append(ShadowFixture(path.name or "fixture-%d" % index, path, path))
    return output


def _materialize_fixture(fixture: ShadowFixture, index: int) -> ShadowFixture:
    for path in (fixture.old_repo, fixture.new_repo):
        if not path.is_dir():
            raise FileNotFoundError("shadow fixture 仓库不存在: %s" % path)
    return ShadowFixture(
        fixture.name or "fixture-%d" % index,
        fixture.old_repo.resolve(),
        fixture.new_repo.resolve(),
        fixture.queries,
        fixture.perspective,
        fixture.now,
    )


def _fixture_metadata(fixture: ShadowFixture) -> dict[str, Any]:
    queries: list[str] = []
    perspective = "business"
    now: Optional[datetime] = None
    waivers: list[ShadowWaiver] = []
    for repo in (fixture.new_repo, fixture.old_repo):
        path = repo / "shadow.json"
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if not isinstance(data, Mapping):
            continue
        perspective = str(data.get("perspective") or perspective)
        queries.extend(str(item) for item in data.get("queries") or ())
        now = _parse_datetime(data.get("now")) or now
        for item in data.get("trust_identity_waivers") or ():
            if not isinstance(item, Mapping):
                continue
            name = str(item.get("name") or "").strip()
            old = str(item.get("old") or "").strip()
            new = str(item.get("new") or "").strip()
            if not name or old not in _TRUST_STATUSES or new not in _TRUST_STATUSES:
                raise ValueError("非法 trust_identity_waiver: %r" % (item,))
            waivers.append(ShadowWaiver(name, "trust", old, new))
    if not queries:
        queries = ["shadowneedle"]
    return {
        "queries": tuple(dict.fromkeys(queries)),
        "perspective": perspective,
        "now": now,
        "waivers": tuple(dict.fromkeys(waivers)),
    }


def _parse_datetime(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _safe_name(value: str, index: int) -> str:
    text = re.sub(r"[^A-Za-z0-9_.-]+", "-", value).strip(".-")
    return "%02d-%s" % (index, text or "fixture")


def _copy_fixture(source: Path, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, destination)
    return destination


def _prepare_copy(repo: Path, engine: _Engine, perspective: str) -> None:
    _write_agent_overlay(repo, engine)
    _rewrite_docsconfig(repo)
    if engine.name == "docs-ontology":
        _write_domain_seed(repo, engine)
    (repo / "shadow.runtime.json").write_text(
        json.dumps({"perspective": perspective}, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _write_domain_seed(repo: Path, engine: _Engine) -> None:
    values = _read_key_values(repo / ".docsconfig")
    doc_dir = values.get("DOC_DIR") or "docs"
    repo_dir = values.get("REPO_DIR") or repo.name
    target = repo / doc_dir / "ontology" / "schema.json"
    if target.exists():
        return
    template = engine.agent_tree / "ontology" / "schema-template.json"
    meta = engine.agent_tree / "ontology" / "schema.json"
    if not template.is_file() or not meta.is_file():
        raise FileNotFoundError("shadow ontology seed requires agent/ontology schema files")
    text = template.read_text(encoding="utf-8")
    text = text.replace("{{REPO_DIR}}", repo_dir)
    text = text.replace("{{META_SCHEMA_SHA256}}", hashlib.sha256(meta.read_bytes()).hexdigest())
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def _write_agent_overlay(repo: Path, engine: _Engine) -> None:
    overlay = repo / ".shadow-agent"
    agent_dir = overlay / "agent"
    agent_dir.mkdir(parents=True, exist_ok=True)
    for name in ("skills", "scripts"):
        source = engine.agent_tree / name
        target = agent_dir / name
        if target.exists() or target.is_symlink():
            continue
        target.symlink_to(source, target_is_directory=True)
    (agent_dir / "configs").write_text("WORK_SPACE=%s\n" % repo.parent, encoding="utf-8")


def _rewrite_docsconfig(repo: Path) -> None:
    path = repo / ".docsconfig"
    values = _read_key_values(path)
    doc_dir = values.get("DOC_DIR") or "docs"
    knowledge_type = values.get("KNOWLEDGE_TYPE") or "company"
    lines = (
        "AGENT_ROOT=%s" % (repo / ".shadow-agent"),
        "AGENT_DIR=agent",
        "REPO_DIR=%s" % repo.name,
        "DOC_DIR=%s" % doc_dir,
        "KNOWLEDGE_TYPE=%s" % knowledge_type,
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _read_key_values(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _run(command: Sequence[str], cwd: Path) -> _Outcome:
    result = subprocess.run(
        list(command),
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    payload: Mapping[str, Any] = {}
    text = result.stdout.strip()
    if text:
        try:
            value = json.loads(text)
            if isinstance(value, Mapping):
                payload = value
        except json.JSONDecodeError:
            payload = {"raw": text}
    ok = result.returncode == 0 and bool(payload.get("ok")) if "ok" in payload else result.returncode == 0
    if "status" in payload:
        ok = result.returncode == 0 and payload.get("status") in {"PASS", "NOT_APPLICABLE", "LAYER_CROSS"}
    return _Outcome(ok, result.returncode, payload, result.stderr)


def _run_okf(engine: _Engine, repo: Path) -> _Outcome:
    return _run(
        (sys.executable, "-B", str(engine.script), "build", "--repo", str(repo), "--json"),
        repo,
    )


def _run_ontology(engine: _Engine, repo: Path, perspective: str) -> _Outcome:
    # The unified CLI rejects a single-perspective build: a persisted index must
    # pass SHACL for all five perspectives.  ``perspective`` stays in the
    # signature because the fixture runtime still records it.
    db_path = repo / "docs/.knowledge-index/ontology-shadow.sqlite3"
    return _run(
        (
            sys.executable,
            "-B",
            str(engine.script),
            "build",
            "--docs-dir",
            str(repo / "docs"),
            "--db-path",
            str(db_path),
            "--json",
        ),
        repo,
    )



def _search_many(
    engine: _Engine,
    repo: Path,
    queries: Sequence[str],
    kind: str,
) -> tuple[dict[str, tuple[str, ...]], bool, tuple[str, ...]]:
    results: dict[str, tuple[str, ...]] = {}
    errors: list[str] = []
    ok = True
    for query in queries:
        if kind == "okf":
            command = (
                sys.executable,
                "-B",
                str(engine.script),
                "search",
                "--repo",
                str(repo),
                "--json",
                "--limit",
                "10000",
                "--",
                query,
            )
        else:
            command = (
                sys.executable,
                "-B",
                str(engine.script),
                "search",
                "--docs-dir",
                str(repo / "docs"),
                "--db-path",
                str(repo / "docs/.knowledge-index/ontology-shadow.sqlite3"),
                "--json",
                "--limit",
                "10000",
                "--",
                query,
            )
        outcome = _run(command, repo)
        ok = ok and outcome.ok
        if not outcome.ok:
            detail = "; ".join(outcome.errors) or "unknown search failure"
            errors.append("%s search %r failed: %s" % (kind, query, detail))
        paths = []
        raw_results = outcome.payload.get("results")
        if isinstance(raw_results, list):
            for item in raw_results:
                if isinstance(item, Mapping) and item.get("path"):
                    paths.append(_normalize_search_path(item["path"], kind))
        results[query] = tuple(sorted(set(paths)))
    return results, ok, tuple(errors)


def _old_snapshot(
    db_path: Path,
    fts_hits: Mapping[str, tuple[str, ...]],
    now: datetime,
    outcome: _Outcome,
    search_ok: bool,
) -> _Snapshot:
    repo = db_path.parents[2]
    if not db_path.is_file():
        return _empty_snapshot(fts_hits, search_ok, outcome)
    connection = sqlite3.connect(str(db_path))
    connection.row_factory = sqlite3.Row
    try:
        entity_rows = connection.execute(
            "SELECT node_key, id, full_id, path, identity_status, timestamp "
            "FROM entities WHERE COALESCE(path, '') <> '' ORDER BY node_key"
        ).fetchall()
        node_identity = {
            row["node_key"]: str(row["full_id"] or row["id"] or row["node_key"])
            for row in entity_rows
        }
        identities = frozenset(node_identity.values())
        relation_rows = connection.execute(
            "SELECT source_key, verb, target_key, target_id, status FROM relations"
        ).fetchall()
        relations = frozenset(
            (
                node_identity.get(row["source_key"], row["source_key"]),
                str(row["verb"]),
                node_identity.get(row["target_key"], str(row["target_id"] or row["target_key"])),
            )
            for row in relation_rows
        )
        relation_statuses: dict[str, list[str]] = defaultdict(list)
        for row in entity_rows:
            for relation in relation_rows:
                if relation["source_key"] == row["node_key"] or relation["target_key"] == row["node_key"]:
                    relation_statuses[row["node_key"]].append(_known_status(relation["status"]))
        sections = _section_fingerprints(repo)
        trust_inputs = {
            str(row["full_id"] or row["id"] or row["node_key"]): (
                _known_status(row["identity_status"]),
                aggregate_status(relation_statuses[row["node_key"]]),
                REFERENCE_STATUS,
                str(row["timestamp"]) if row["timestamp"] not in (None, "") else None,
            )
            for row in entity_rows
        }
        trust = {
            identity: _trust_result(inputs[0], inputs[1], inputs[3], now)
            for identity, inputs in trust_inputs.items()
        }
        coverage = _coverage_status(
            outcome,
            db_path,
            identities,
            relations,
            sections,
            fts_hits,
            search_ok,
        )
        return _Snapshot(
            identities,
            relations,
            sections,
            dict(fts_hits),
            trust,
            trust_inputs,
            coverage,
        )
    finally:
        connection.close()


def _new_snapshot(
    db_path: Path,
    fts_hits: Mapping[str, tuple[str, ...]],
    now: datetime,
    outcome: _Outcome,
    search_ok: bool,
) -> _Snapshot:
    if not db_path.is_file():
        return _empty_snapshot(fts_hits, search_ok, outcome)
    connection = sqlite3.connect(str(db_path))
    connection.row_factory = sqlite3.Row
    try:
        metadata_rows = connection.execute(
            """
            SELECT s.value AS subject, p.value AS predicate, o.value AS object
              FROM quads q
              JOIN graphs g ON g.id=q.graph_id
              JOIN terms s ON s.id=q.subject_id
              JOIN terms p ON p.id=q.predicate_id
              JOIN terms o ON o.id=q.object_id
             WHERE g.name='asserted'
             ORDER BY s.value, p.value, o.value
            """
        ).fetchall()
        node_full_id: dict[str, str] = {}
        node_id: dict[str, str] = {}
        node_timestamp: dict[str, str] = {}
        for row in metadata_rows:
            if row["predicate"] == AK_IRI + "fullId":
                node_full_id[row["subject"]] = str(row["object"])
            elif row["predicate"] == AK_IRI + "id":
                node_id[row["subject"]] = str(row["object"])
            elif row["predicate"] == AK_IRI + "timestamp":
                node_timestamp[row["subject"]] = str(row["object"])
        node_identity = {
            node: node_full_id.get(node) or node_id.get(node) or node
            for node in set(node_full_id) | set(node_id)
        }
        identities = frozenset(node_identity.values())
        relation_rows = []
        relation_statuses: dict[str, list[str]] = defaultdict(list)
        for row in metadata_rows:
            predicate = str(row["predicate"])
            if predicate in _METADATA_PREDICATES or not predicate.startswith(AK_IRI):
                continue
            source = str(row["subject"])
            target = str(row["object"])
            if source not in node_identity:
                continue
            status = "PASS" if target in node_identity else "UNVERIFIED"
            relation_rows.append((node_identity[source], predicate.rsplit("#", 1)[-1], node_identity.get(target, target)))
            relation_statuses[source].append(status)
        relations = frozenset(relation_rows)
        section_rows = connection.execute(
            "SELECT path, title_path, line_start, line_end, source_hash "
            "FROM document_sections ORDER BY path, line_start, line_end, source_hash"
        ).fetchall()
        sections = frozenset(
            (
                _normalize_path(row["path"]),
                str(row["title_path"]),
                int(row["line_start"]),
                int(row["line_end"]),
                str(row["source_hash"]),
            )
            for row in section_rows
        )
        trust_inputs = {
            node_identity[node]: (
                "PASS",
                aggregate_status(relation_statuses[node]),
                REFERENCE_STATUS,
                node_timestamp.get(node),
            )
            for node in node_identity
        }
        trust = {
            identity: _trust_result(inputs[0], inputs[1], inputs[3], now)
            for identity, inputs in trust_inputs.items()
        }
        coverage = _coverage_status(
            outcome,
            db_path,
            identities,
            relations,
            sections,
            fts_hits,
            search_ok,
        )
        return _Snapshot(
            identities,
            relations,
            sections,
            dict(fts_hits),
            trust,
            trust_inputs,
            coverage,
        )
    finally:
        connection.close()


def _empty_snapshot(
    fts_hits: Mapping[str, tuple[str, ...]],
    search_ok: bool,
    outcome: _Outcome,
) -> _Snapshot:
    coverage = _coverage_status(
        outcome,
        Path(),
        frozenset(),
        frozenset(),
        frozenset(),
        fts_hits,
        search_ok,
    )
    return _Snapshot(
        frozenset(),
        frozenset(),
        frozenset(),
        dict(fts_hits),
        {},
        {},
        coverage,
    )


def _section_fingerprints(repo: Path) -> frozenset[tuple[str, str, int, int, str]]:
    try:
        sections = scan_sections(
            {
                "repo_root": repo,
                "doc_root": repo / "docs",
                "knowledge_root": repo / "docs/knowledge",
            }
        )
    except (OSError, UnicodeError, ValueError):
        return frozenset()
    return frozenset(
        (
            _normalize_path(section.path),
            section.title_path,
            int(section.line_start),
            int(section.line_end),
            section.source_hash,
        )
        for section in sections
    )


def _coverage_status(
    outcome: _Outcome,
    db_path: Path,
    identities: Iterable[str],
    relations: Iterable[Any],
    sections: Iterable[Any],
    fts_hits: Mapping[str, tuple[str, ...]],
    search_ok: bool,
) -> Mapping[str, str]:
    return {
        "build": _outcome_status(outcome),
        "database": "PASS" if db_path.is_file() else "NOT_RUN",
        "entities": "PASS" if tuple(identities) else "NOT_RUN",
        "relations": "PASS" if tuple(relations) else "NOT_APPLICABLE",
        "sections": "PASS" if tuple(sections) else "NOT_RUN",
        "fts": "PASS" if search_ok and fts_hits else "NOT_APPLICABLE",
        "errors": "PASS" if not outcome.errors else "FAIL",
    }


def _outcome_status(outcome: _Outcome) -> str:
    status = str(outcome.payload.get("status") or "")
    if status:
        return status
    return "PASS" if outcome.ok else "FAIL"

def _known_status(value: Any) -> str:
    text = str(value or "")
    return text if text in _TRUST_STATUSES else "UNVERIFIED"


def _trust_result(identity: str, relations: str, timestamp: Any, now: datetime) -> str:
    value = score_entity(
        _known_status(identity),
        _known_status(relations),
        REFERENCE_STATUS,
        str(timestamp) if timestamp not in (None, "") else None,
        OFFICIAL_TIER,
        now=now,
    )
    return json.dumps(
        {
            "score": value.score,
            "label": value.label,
            "basis": value.basis,
            "formula": value.formula,
            "official_trust_tier": value.official_trust_tier,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def _normalize_path(value: Any) -> str:
    path = str(value or "").replace("\\", "/").lstrip("./")
    if path.startswith("docs/"):
        path = path[5:]
    return path


def _normalize_search_path(value: Any, kind: str) -> str:
    path = _normalize_path(value)
    if kind == "okf" and path not in {"DESIGN.md", "INDEX-GUIDE.md"} and not path.startswith("knowledge/"):
        return "knowledge/" + path
    return path


def _compare_snapshots(old: _Snapshot, new: _Snapshot) -> list[ShadowDifference]:
    differences: list[ShadowDifference] = []
    differences.extend(_set_difference("identity", old.identities, new.identities, "entity identities"))
    differences.extend(_set_difference("relations", old.relations, new.relations, "explicit relations"))
    differences.extend(
        _set_difference(
            "sections",
            old.sections,
            new.sections,
            "section fingerprint (path, title_path, line range, source_hash)",
        )
    )
    differences.extend(_map_difference("fts", old.fts_hits, new.fts_hits, "actual engine FTS path hits without whitelist projection"))
    differences.extend(_map_difference("coverage", old.coverage, new.coverage, "coverage status objects"))
    return differences


def _compare_trust(
    old: _Snapshot,
    new: _Snapshot,
    waivers: Sequence[ShadowWaiver],
) -> list[ShadowDifference]:
    identities = sorted(set(old.trust) | set(new.trust))
    waived_identities: list[str] = []
    unwaived_identities: list[str] = []
    waiver_names: list[str] = []
    for identity in identities:
        if old.trust.get(identity) == new.trust.get(identity):
            continue
        old_inputs = old.trust_inputs.get(identity)
        new_inputs = new.trust_inputs.get(identity)
        waiver = _matching_trust_waiver(old_inputs, new_inputs, waivers)
        if waiver is None:
            unwaived_identities.append(identity)
        else:
            waived_identities.append(identity)
            waiver_names.append(waiver.name)
    differences: list[ShadowDifference] = []
    if waived_identities:
        differences.append(
            ShadowDifference(
                "trust",
                tuple(_stable((identity, old.trust.get(identity))) for identity in waived_identities),
                tuple(_stable((identity, new.trust.get(identity))) for identity in waived_identities),
                "raw trust-v2 results; explicit frozen identity compatibility waiver",
                waived=True,
                waiver=",".join(sorted(set(waiver_names))),
            )
        )
    if unwaived_identities:
        differences.append(
            ShadowDifference(
                "trust",
                tuple(_stable((identity, old.trust.get(identity))) for identity in unwaived_identities),
                tuple(_stable((identity, new.trust.get(identity))) for identity in unwaived_identities),
                "unwaived raw trust-v2 results",
            )
        )
    return differences


def _matching_trust_waiver(
    old: Optional[tuple[str, str, str, Optional[str]]],
    new: Optional[tuple[str, str, str, Optional[str]]],
    waivers: Sequence[ShadowWaiver],
) -> Optional[ShadowWaiver]:
    if old is None or new is None:
        return None
    if old[1:] != new[1:]:
        return None
    for waiver in waivers:
        if waiver.category == "trust" and old[0] == waiver.old and new[0] == waiver.new:
            return waiver
    return None

def _set_difference(category: str, old: Iterable[Any], new: Iterable[Any], detail: str) -> list[ShadowDifference]:
    old_set = set(old)
    new_set = set(new)
    if old_set == new_set:
        return []
    missing = sorted(_stable(item) for item in old_set - new_set)
    extra = sorted(_stable(item) for item in new_set - old_set)
    return [ShadowDifference(category, tuple(missing), tuple(extra), detail)]


def _map_difference(category: str, old: Mapping[str, Any], new: Mapping[str, Any], detail: str) -> list[ShadowDifference]:
    if dict(old) == dict(new):
        return []
    return [
        ShadowDifference(
            category,
            tuple(_stable((key, old.get(key))) for key in sorted(old, key=str)),
            tuple(_stable((key, new.get(key))) for key in sorted(new, key=str)),
            detail,
        )
    ]


def _stable(value: Any) -> str:
    if isinstance(value, (tuple, list, dict)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return str(value)


def _navigation_signature(repo: Path) -> tuple[tuple[str, str], ...]:
    values = []
    for name in ("INDEX-GUIDE.md", "AGENTS.md"):
        path = repo / name
        values.append((name, _file_hash(path)))
    return tuple(values)


def _tree_signature(repo: Path) -> tuple[tuple[str, str], ...]:
    values = []
    for path in sorted(repo.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(repo).as_posix()
        if relative.startswith(".shadow-agent/"):
            continue
        values.append((relative, _file_hash(path)))
    return tuple(values)


def _file_hash(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return ""


__all__ = [
    "BLOCKING_CATEGORIES",
    "ShadowDifference",
    "ShadowFixture",
    "ShadowReport",
    "compare_engines",
]
