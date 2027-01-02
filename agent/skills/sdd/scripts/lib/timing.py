"""Optional local handoff log. All report durations are seconds.

From an opted-in project root, use a private local database on one host and boot:
  python -B scripts/sdd.py timing start run.db run-1 02 implementation 1 "$SHA"
  python -B scripts/sdd.py timing ok run.db run-1 02 implementation 1 "$SHA" --evidence logs/test.log

Use the same full commit and identity at both ends. Repeat delivery is
idempotent. Increment attempt for each new interval, including after interrupted
or failed. Use only public aliases for run, --resource and relative --evidence.
Use ticket - for run milestones (specification, acceptance, cleanup). Record the
first numbered event at ticket launch. Record waits only for confirmed causes.
For confirmed user-only blocking time, record approval with --resource
user-exclusive and --evidence pointing to the confirmation, then close with ok.
Stage unions overlap. Work excludes waits. Unknown covers uncovered time
between observed boundaries. Missing endpoints count as incomplete and missing
windows are null. Test attempts above 1 denote reruns. Report critical-path
segments as critical; annotations never add work. Counters are null if absent.

Mutating commands use $XDG_CACHE_HOME/sdd/timing.db (default ~/.cache/sdd)
and a hash of the task directory. Queries require explicit SDD retrospective context.
Override with SDD_TIMING_DB and SDD_TIMING_RUN for isolated runs. Set
SDD_TIMING_EVENT per logical invocation to deduplicate retries. Never reuse
that ID for a new attempt. A zero candidate means no full revision was supplied.
"""
import argparse
import hashlib
import json
import math
import os
import re
import sys
import time
from contextlib import closing
from pathlib import Path

PHASES = ("initial", "recheck", "release")
WAIT = ("approval", "dependency", "resource")


MARKERS = ("agent-create", "agent-reuse", "reopen", "evidence-reuse")
MILESTONES = ("run-start", "consensus-confirmed")
ANNOTATIONS = MARKERS + ("critical",) + MILESTONES
LEGACY = {"to-spec": "specification", "to-tickets": "planning",
          "implement": "implementation", "test": "verification"}
STAGES = WAIT + ANNOTATIONS + (
    "clarification", "specification", "design", "planning", "implementation",
    "review", "verification", "rework", "acceptance", "merge", "cleanup", "dispatch", "delivery")


def record(db, action, run, ticket, stage, attempt, candidate, *, wall=None, monotonic=None,
           resource=None, evidence=None, phase=None, clock_id=None, automatic=False, owner=None):
    import sqlite3
    if not (action in ("start", "ok", "failed", "interrupted") and stage in STAGES
            and phase in (*PHASES, None)
            and (clock_id is None or re.fullmatch(r"[a-z0-9-]{1,32}", clock_id))
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,47}", run)
            and re.fullmatch(r"-|[0-9]{1,12}", ticket)
            and 0 < attempt < 2**63
            and re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", candidate)
            and (resource is None or re.fullmatch(r"[a-z0-9-]{1,32}", resource))
            and (evidence is None or re.fullmatch(
                r"(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+[.](?:log|json|md|txt)", evidence))):
        raise ValueError("invalid event metadata")
    if owner and (owner.run != run or (owner.parent == run and ticket != "-")):
        raise ValueError("invalid run binding")
    if stage in MILESTONES:
        if action != "start" or ticket != "-" or not owner or owner.run != owner.parent:
            raise ValueError("requirement milestone only")
        attempt, candidate = 1, "0"*40
    wall = time.time() if wall is None else wall
    monotonic = time.monotonic() if monotonic is None else monotonic
    with closing(sqlite3.connect(db, timeout=0.2)) as conn, conn:
        from .improvement import begin_write, bind
        begin_write(conn)
        if owner:
            bind(conn, owner, wall)
        elif conn.execute("SELECT 1 FROM sqlite_master WHERE name='improvement_runs'").fetchone():
            if conn.execute("SELECT 1 FROM improvement_runs WHERE run=?", (run,)).fetchone():
                raise ValueError("owned run requires scope")
        key = run, ticket, stage, attempt, candidate
        if owner:
            from .improvement import fingerprint, retired
            if fingerprint(key) in retired(conn, run):
                return
        for old, current in LEGACY.items():
            if stage == current and conn.execute(
                    "SELECT 1 FROM spans WHERE run=? AND ticket=? AND stage=? AND attempt=? AND candidate=?",
                    (run, ticket, old, attempt, candidate)).fetchone():
                return  # Never rewrite or duplicate a historical interval.
        starting = action == "start"
        endpoints = (wall, monotonic, None, None) if starting else (None, None, wall, action)
        if stage in MILESTONES:
            endpoints = wall, monotonic, wall, "ok"
        inserted = conn.execute("INSERT OR IGNORE INTO spans VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                                (*key, *endpoints, resource, evidence))
        if inserted.rowcount:
            conn.execute("INSERT INTO span_context VALUES (?,?,?,?,?,?,?,?)",
                         (*key, phase, clock_id, automatic))
            return
        context = conn.execute("""SELECT phase, clock_id FROM span_context
            WHERE run=? AND ticket=? AND stage=? AND attempt=? AND candidate=?""", key).fetchone()
        if context and context != (phase, clock_id):
            raise ValueError("inconsistent event context")
        if not starting:
            conn.execute("""UPDATE spans SET finish=start+(?-clock), result=?,
                resource=coalesce(?,resource), evidence=coalesce(?,evidence)
                WHERE run=? AND ticket=? AND stage=? AND attempt=? AND candidate=?
                AND finish IS NULL AND ?>=clock""",
                         (monotonic, action, resource, evidence, *key, monotonic))


def union(intervals):
    total = 0
    right = float("-inf")
    for start, end in sorted(intervals):
        total += max(0, end - max(start, right))
        right = max(right, end)
    return total


def breakdown(rows):
    stages = {}
    edges = []
    retries = None
    counts = dict.fromkeys(MARKERS + ("test", "rework"), None)
    for row in rows:
        stage = row["stage"]
        if row["start"] is None:
            continue
        # Legacy commands shared these stages with manual spans. Without a
        # context row, a hashed invocation ID cannot be distinguished from a round.
        ambiguous = row.get("automatic") is None and stage in (
            "dispatch", "validation", "delivery", "cleanup")
        if stage not in WAIT + ANNOTATIONS and not ambiguous and not row.get("automatic"):
            retries = (retries or 0) + int(row["attempt"] > 1)
        if stage == "verification" and not row.get("automatic"):
            counts["test"] = (counts["test"] or 0) + 1
        elif stage in counts:
            counts[stage] = (counts[stage] or 0) + 1
        if row["finish"] is None:
            continue
        start, end = row["start"], row["finish"]
        stages.setdefault(stage, []).append((start, end))
        if stage not in WAIT + ANNOTATIONS and end > start:
            edges.extend(((start, 1), (end, -1)))
    peak = active = 0
    for _, delta in sorted(edges):
        active += delta
        peak = max(peak, active)
    counts["rerun"] = sum(row["stage"] == "verification" and not row.get("automatic")
                          and row["attempt"] > 1
                          and row["start"] is not None for row in rows) if counts["test"] else None
    return {"stages": {name: union(pairs) for name, pairs in stages.items()},
            "counts": counts, "retries": retries,
            "peak_parallelism": peak or None}


def normalize(rows):
    seen = set()
    for raw in rows:
        row = dict(raw)
        for field in ("start", "finish"):
            value = row[field]
            if not isinstance(value, (float, int)) or not math.isfinite(value):
                row[field] = None
        if row["start"] is not None and row["finish"] is not None and row["finish"] < row["start"]:
            row["finish"] = None
        stage = row["stage"]
        if stage in LEGACY:
            row["original_stage"] = stage
            row["stage"] = LEGACY[stage]
        key = tuple(row[k] for k in ("run", "ticket", "stage", "attempt", "candidate"))
        if key not in seen:
            seen.add(key)
            yield row


def report(db, run, *, full=True):
    import sqlite3
    with closing(sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True, timeout=0.2)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN")
        source = "spans"
        from .improvement import LIFETIME
        # Even a legacy log has a first endpoint. Filtering it requires no ownership.
        filters = """run=? AND typeof(coalesce(start,finish)) IN ('real','integer')
                     AND coalesce(start,finish)>? AND coalesce(start,finish)<?"""
        params = (run, time.time() - LIFETIME, math.inf)
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='span_context'").fetchone():
            source += " LEFT JOIN span_context USING(run,ticket,stage,attempt,candidate)"
        rows = list(normalize(conn.execute(
            f"SELECT * FROM {source} WHERE {filters} ORDER BY start, spans.rowid", params)))
    return _report(rows, full, legacy=True)


def _report(rows, full, *, legacy=False):
    if not rows:
        raise ValueError("unknown run")
    data = metrics(rows, full, legacy=legacy)
    data["costs"] = {}
    for phase in PHASES:
        group = [row for row in rows if row.get("phase") == phase]
        data["costs"][phase] = metrics(group, full, legacy=legacy) if group else None
    if full:
        data["events"] = rows
    return data


def metrics(rows, full, *, per_ticket=False, legacy=False):
    comparable = len({row.get("clock_id") for row in rows}) == 1
    stages = {}
    critical = []
    points, tickets, specs, accepted, cleaned = [], [], [], [], []
    incomplete = 0
    for row in rows:
        stage, start, finish = row["stage"], row["start"], row["finish"]
        points.extend(t for t in (start, finish) if t is not None)
        if start is not None:
            if row["ticket"] != "-":
                tickets.append(start)
            if stage == "specification":
                specs.append(start)
        if start is None or finish is None:
            incomplete += 1
            continue
        stages.setdefault(stage, []).append((start, finish))
        # Legacy report() counts all annotations. Retrospectives require a basis.
        if stage == "critical" and (legacy or (row.get("evidence") and row["result"] == "ok")):
            critical.append((start, finish))
        if row["result"] == "ok" and row["ticket"] == "-":
            if stage == "acceptance":
                accepted.append(finish)
            if stage == "cleanup":
                cleaned.append(finish)

    def duration(starts, ends):
        if starts and ends and max(ends) >= min(starts):
            return max(ends) - min(starts)
        return None

    work = [pair for name in stages if name not in WAIT + ANNOTATIONS for pair in stages[name]]
    waits = [pair for name in WAIT for pair in stages.get(name, [])]
    elapsed = max(points) - min(points) if comparable and len(points) >= 2 else None
    data = {
        "elapsed": elapsed,
        "work": union(work) if comparable and work else None,
        "workload": sum(end - start for start, end in work) if work else None,
        "wait": union(waits) if comparable and waits else None,
        "approval": union(stages["approval"]) if comparable and "approval" in stages else None,
        "unknown": elapsed - union(work + waits) if elapsed is not None else None,
        "incomplete": incomplete,
    }
    if not full:
        return data
    data.update(breakdown(rows))
    if not comparable:
        data.update(stages=dict.fromkeys(stages), peak_parallelism=None)
    data.update(
        critical_path=union(critical) if comparable and critical else None,
        spec_to_acceptance=duration(specs, accepted) if comparable else None,
        ticket_to_acceptance=duration(tickets, accepted) if comparable else None,
        post_acceptance=duration(sorted(accepted)[-1:], cleaned) if comparable else None,
    )
    if not per_ticket:
        grouped = {}
        for row in rows:
            if row["ticket"] != "-":
                grouped.setdefault(row["ticket"], []).append(row)
        data["tickets"] = {key: metrics(group, True, per_ticket=True, legacy=legacy)
                           for key, group in grouped.items()}
    return data


def task_run(feature):
    """Stable local alias. Use SDD_TIMING_RUN to separate runs or share across hosts."""
    return "task-" + hashlib.sha256(os.fsencode(Path(feature).resolve())).hexdigest()[:32]


def unavailable():
    try:
        if sys.stderr is not None:
            print("Timing unavailable. Continue without timing.", file=sys.stderr)
    except (OSError, ValueError):
        pass  # A closed diagnostic stream must not change the command result.


def collect(db, action, run, ticket, stage, attempt, candidate, **metadata):
    """Best-effort adapter for producers. Replay with the same identity and attempt."""
    try:
        record(db, action, run, ticket, stage, attempt, candidate, **metadata)
        return True
    except Exception:
        unavailable()
        return False


def summary(db, run):
    """Delivery diagnostics only. Never use these fields as acceptance evidence."""
    try:
        return report(db, run, full=False)
    except Exception:
        unavailable()
        return None


def default_db():
    cache = Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache")
    return cache / "sdd" / "timing.db"


def collection_db():
    db = os.getenv("SDD_TIMING_DB")
    if db:
        return db
    db = default_db()
    db.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    return db


def begin_command(name, args, stage, project):
    """Observe mutations only. SDD_TIMING_EVENT is a logical invocation ID across retries."""
    if (getattr(args, "dry_run", False)
            or name == "archive" and not args.apply
            or name == "session-recover" and not (args.approve or args.auto)):
        return None
    try:
        run = os.getenv("SDD_TIMING_RUN")
        from .improvement import resolve_scope
        spec = None
        if getattr(args, "feature", None):
            feature = Path(args.feature)
            spec = feature.parent.parent.name if feature.parent.name == "issues" else feature.name
            run = run or task_run(project / ".sdd" / spec)
        elif not run and getattr(args, "task", None):
            run = task_run(project / ".sdd" / "evidence" / args.task)
        elif not run:
            return None
        db = collection_db()
        owner = resolve_scope(db, project, run, spec)
        if name in ("evidence-append", "evidence-cleanup"):
            owner = owner.requirement()
        run = owner.run
        identity = os.getenv("SDD_TIMING_EVENT") or os.urandom(16).hex()
        digest = hashlib.sha256(f"{name}:{identity}".encode()).digest()
        attempt = int.from_bytes(digest[:7], "big") + 1
        issue = getattr(args, "issue", None) or "-"
        ticket = Path(issue).stem.split("-", 1)[0] if issue.endswith(".md") else issue.rpartition("#")[2]
        candidate = getattr(args, "base", None) or ""
        if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", candidate):
            candidate = "0"*40  # No verified full revision available.
        key = (run, ticket, stage, attempt, candidate)
        context = dict(phase=os.getenv("SDD_TIMING_PHASE"), clock_id=os.getenv("SDD_TIMING_CLOCK"),
                       automatic=True, owner=owner)
        if collect(db, "start", *key, **context):
            return db, key, context
    except Exception:
        unavailable()
    return None


def capture_delivery(project, result):
    """Verify an append or its idempotent receipt, never a dry run or later query."""
    try:
        from .evidence_core.stage import read_records
        from .improvement import resolve_scope, verified_result
        folder = project / ".sdd" / "evidence" / result["task"]
        records, gap = read_records(folder)
        if gap or len(records) != result["sequence"]:
            raise ValueError("unverified receipt")
        # A repeated receipt cannot establish the time of a missed first confirmation.
        prior_terminal = any(row["stage"] == "delivery" and row["result"] in ("completed", "terminated")
                             for row in records[:-1])
        confirmed = time.time() if result["written"] is True and not prior_terminal else None
        alias = os.getenv("SDD_TIMING_RUN") or task_run(folder)
        db = collection_db()
        owner = resolve_scope(db, project, alias).requirement()
        verified_result(db, owner, records[-1], confirmed_at=confirmed,
                        clock_id=os.getenv("SDD_TIMING_CLOCK"))
    except Exception:
        unavailable()


def finish_command(event, result):
    if event:
        db, key, context = event
        collect(db, result, *key, **context)


def diagnostics(path):
    """Read only the selected engineering report, never follow logged evidence paths."""
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
        errors = document.get("verification", {}).get("errors")
        slow = [{"id": item["id"], "duration_ms": item["duration_ms"]}
                for row in document.get("results", [])
                for item in row.get("details", {}).get("slowest", [])
                if isinstance(item.get("id"), str) and isinstance(item.get("duration_ms"), int)]
        slow.sort(key=lambda item: -item["duration_ms"])
        return {"slowest": slow[:10] or None,
                "invalidation": errors if isinstance(errors, list) and all(
                    isinstance(error, str) for error in errors) else None}
    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
        return {"slowest": None, "invalidation": None}


def write_command(argv, parser_type):
    parser = parser_type(description=__doc__, allow_abbrev=False,
                         formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("start", "ok", "failed", "interrupted"):
        cmd = commands.add_parser(action, allow_abbrev=False)
        cmd.add_argument("db")
        cmd.add_argument("run")
        cmd.add_argument("ticket")
        cmd.add_argument("stage", choices=STAGES)
        cmd.add_argument("attempt", type=int)
        cmd.add_argument("candidate")
        cmd.add_argument("--phase", choices=PHASES, default=os.getenv("SDD_TIMING_PHASE"))
        cmd.add_argument("--clock-id", default=os.getenv("SDD_TIMING_CLOCK"))
        cmd.add_argument("--resource")
        cmd.add_argument("--spec")
        cmd.add_argument("--evidence")
    args = parser.parse_args(argv)
    import sqlite3
    try:
        spec = vars(args).pop("spec")
        from .improvement import resolve_scope
        args.owner = resolve_scope(args.db, Path.cwd(), args.run, spec,
                                   standalone=spec is None and args.ticket != "-")
        args.run = args.owner.run
        record(**vars(args))
    except (sqlite3.Error, OSError, ValueError, OverflowError):
        parser.exit(1, "Timing unavailable or invalid metadata. Preserve the log and disable timing.\n")


def _retro_report(db, project, run, full, owner=None):
    import sqlite3
    from .improvement import Scope, project_key
    from .retention import snapshot
    summary_request = owner is not None
    uri = Path(db).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=0.2)) as conn:
        if not conn.execute("""SELECT 1 FROM sqlite_master
                WHERE type='table' AND name='improvement_runs'""").fetchone():
            raise ValueError("missing project binding")
        key = project_key(project)
        physical = owner.run if owner is not None else run
        row = conn.execute("SELECT parent_run,spec FROM improvement_runs WHERE project=? AND run=?",
                           (key, physical)).fetchone()
        if not row:
            raise ValueError("missing project binding")
        bound = Scope(key, row[0] or physical, physical, row[1])
        if owner is not None and owner != bound:
            raise ValueError("conflicting project binding")
        owner = bound
    view = snapshot(db, project, owner, retro=True)
    rows = list(normalize(e for e in view.events if e["run"] == owner.run))
    if not summary_request:
        return _report(rows, full)
    from .delivery_metrics import calculate
    data = _report(rows, full) if rows else {}
    data["delivery"] = calculate(view, full=full)
    return data


def query(args, parser, project):
    import sqlite3
    try:
        if args.action == "summary":
            db = os.getenv("SDD_TIMING_DB") or default_db()
            from .improvement import resolve_scope
            spec = Path(args.feature).name
            run = os.getenv("SDD_TIMING_RUN") or task_run(project / ".sdd" / spec)
            owner = resolve_scope(db, project, run, spec)
            data = _retro_report(db, project, run, args.full, owner)
            if args.project_report:
                if not args.full:
                    parser.error("--project-report requires --full")
                data["diagnostics"] = diagnostics(args.project_report)
            print(json.dumps(data, sort_keys=True))
        elif args.action == "report":
            print(json.dumps(_retro_report(args.db, project, args.run, True), sort_keys=True))
    except (sqlite3.Error, OSError, ValueError, OverflowError):
        parser.exit(1, "Timing unavailable or invalid metadata. Preserve the log and disable timing.\n")
