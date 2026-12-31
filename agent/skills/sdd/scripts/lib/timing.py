"""Optional local handoff log. All report durations are seconds.

From the skill root, use a private local database on one host and boot:
  python -B scripts/sdd.py timing start run.db run-1 02 implement 1 "$SHA"
  python -B scripts/sdd.py timing ok run.db run-1 02 implement 1 "$SHA" --evidence logs/test.log
  python -B scripts/sdd.py timing report run.db run-1

Use the same full commit and identity at both ends. Repeat delivery is
idempotent. Increment attempt for each new interval, including after interrupted
or failed. Use only public aliases for run, --resource and relative --evidence.
Use ticket - for run milestones (to-spec, acceptance, cleanup). Record the
first numbered event at ticket launch. Record waits only for confirmed causes.
Stage unions overlap. Work excludes waits. Unknown covers uncovered time
between observed boundaries. Missing endpoints count as incomplete and missing
windows are null. Test attempts above 1 denote reruns. Report critical-path
segments as critical; annotations never add work. Counters are null if absent.

Mutating commands use $XDG_CACHE_HOME/sdd/timing.db (default ~/.cache/sdd)
and a hash of the task directory. Query with:
  python -B scripts/sdd.py timing summary /absolute/path/to/spec-demo [--full]
Override with SDD_TIMING_DB and SDD_TIMING_RUN for isolated runs. Set
SDD_TIMING_EVENT per logical invocation to deduplicate retries. Never reuse
that ID for a new attempt. A zero candidate means no full revision was supplied.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
from contextlib import closing
from pathlib import Path

WAIT = ("approval", "dependency", "resource")


MARKERS = ("agent-create", "agent-reuse", "reopen", "evidence-reuse")
ANNOTATIONS = MARKERS + ("critical",)
STAGES = WAIT + ANNOTATIONS + ("to-spec", "to-tickets", "implement", "test", "review", "rework",
                 "acceptance", "merge", "cleanup", "dispatch", "validation", "delivery")


def record(db, action, run, ticket, stage, attempt, candidate, *, wall=None, monotonic=None,
           resource=None, evidence=None):
    import sqlite3
    if not (action in ("start", "ok", "failed", "interrupted") and stage in STAGES
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,47}", run)
            and re.fullmatch(r"-|[0-9]{1,12}", ticket)
            and 0 < attempt < 2**63
            and re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", candidate)
            and (resource is None or re.fullmatch(r"[a-z0-9-]{1,32}", resource))
            and (evidence is None or re.fullmatch(
                r"(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+[.](?:log|json|md|txt)", evidence))):
        raise ValueError("invalid event metadata")
    wall = time.time() if wall is None else wall
    monotonic = time.monotonic() if monotonic is None else monotonic
    with closing(sqlite3.connect(db, timeout=0.2)) as conn, conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS spans (
            run TEXT, ticket TEXT, stage TEXT, attempt INTEGER, candidate TEXT,
            start REAL, clock REAL, finish REAL, result TEXT, resource TEXT, evidence TEXT,
            PRIMARY KEY(run,ticket,stage,attempt,candidate))""")
        key = run, ticket, stage, attempt, candidate
        if action == "start":
            conn.execute("INSERT OR IGNORE INTO spans VALUES (?,?,?,?,?,?,?,NULL,NULL,?,?)",
                         (*key, wall, monotonic, resource, evidence))
        else:
            conn.execute("""INSERT INTO spans VALUES (?,?,?,?,?,NULL,NULL,?,?,?,?)
                ON CONFLICT DO UPDATE SET finish=start+(?-clock), result=excluded.result,
                resource=coalesce(excluded.resource,resource),
                evidence=coalesce(excluded.evidence,evidence)
                WHERE finish IS NULL AND ?>=clock""", (*key, wall, action, resource, evidence, monotonic, monotonic))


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
    counts = dict.fromkeys(MARKERS + ("test", "rework"), None)
    for row in rows:
        stage = row["stage"]
        if row["start"] is None:
            continue
        if stage in counts:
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
    counts["rerun"] = sum(row["stage"] == "test" and row["attempt"] > 1
                          and row["start"] is not None for row in rows) if counts["test"] else None
    return {"stages": {name: union(pairs) for name, pairs in stages.items()},
            "counts": counts,
            "peak_parallelism": peak or None}


def report(db, run):
    import sqlite3
    with closing(sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True, timeout=0.2)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM spans WHERE run=? ORDER BY start", (run,)).fetchall()
    if not rows:
        raise ValueError("unknown run")
    stages = {}
    points, tickets, specs, accepted, cleaned = [], [], [], [], []
    incomplete = 0
    for row in rows:
        stage, start, finish = row["stage"], row["start"], row["finish"]
        points.extend(t for t in (start, finish) if t is not None)
        if start is not None:
            if row["ticket"] != "-":
                tickets.append(start)
            if stage == "to-spec":
                specs.append(start)
        if start is None or finish is None:
            incomplete += 1
            continue
        stages.setdefault(stage, []).append((start, finish))
        if row["result"] == "ok" and row["ticket"] == "-":
            if stage == "acceptance":
                accepted.append(finish)
            if stage == "cleanup":
                cleaned.append(finish)

    def duration(starts, ends):
        if starts and ends and max(ends) >= min(starts):
            return max(ends) - min(starts)
        return None

    work = union(pair for stage in stages if stage not in WAIT + ANNOTATIONS for pair in stages[stage])
    known = union(pair for name, spans in stages.items() if name not in ANNOTATIONS for pair in spans)
    grouped = {}
    for row in rows:
        if row["ticket"] != "-":
            grouped.setdefault(row["ticket"], []).append(row)
    return {**breakdown(rows), "elapsed": max(points) - min(points),
            "approval": union(stages.get("approval", [])),
            "critical_path": union(stages["critical"]) if "critical" in stages else None,
            "tickets": {key: breakdown(group) for key, group in grouped.items()},
            "work": work, "unknown": max(points) - min(points) - known,
            "incomplete": incomplete, "spec_to_acceptance": duration(specs, accepted),
            "ticket_to_acceptance": duration(tickets, accepted),
            "post_acceptance": duration(sorted(accepted)[-1:], cleaned),
            "events": [dict(row) for row in rows]}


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
        data = report(db, run)
        return {key: data[key] for key in ("elapsed", "work", "approval", "unknown", "incomplete")}
    except Exception:
        unavailable()
        return None


COMMANDS = {
    **dict.fromkeys(("acquire", "release", "claim", "update", "single-claim",
                     "single-update", "recover", "abandon", "session-recover"), "dispatch"),
    "baseline": "validation", "evidence-append": "validation",
    "archive": "delivery", "evidence-cleanup": "cleanup",
}


def default_db():
    cache = Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache")
    return cache / "sdd" / "timing.db"


def begin_command(name, args):
    """Observe mutations only. SDD_TIMING_EVENT is a logical invocation ID across retries."""
    if (name not in COMMANDS or getattr(args, "dry_run", False)
            or name == "archive" and not args.apply
            or name == "session-recover" and not (args.approve or args.auto)):
        return None
    try:
        db = os.getenv("SDD_TIMING_DB")
        run = os.getenv("SDD_TIMING_RUN")
        if not run:
            if getattr(args, "feature", None):
                from .workspace import resolve_feature
                run = task_run(resolve_feature(Path.cwd(), explicit=args.feature, root=args.root))
            elif getattr(args, "task", None):
                run = task_run(Path(args.workspace) / ".sdd" / "evidence" / args.task)
            else:
                return None
        if not db:
            db = default_db()
            db.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        identity = os.getenv("SDD_TIMING_EVENT") or os.urandom(16).hex()
        digest = hashlib.sha256(f"{name}:{identity}".encode()).digest()
        attempt = int.from_bytes(digest[:7], "big") + 1
        issue = getattr(args, "issue", None) or "-"
        ticket = Path(issue).stem.split("-", 1)[0] if issue.endswith(".md") else issue.rpartition("#")[2]
        candidate = getattr(args, "base", None) or ""
        if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", candidate):
            candidate = "0"*40  # No verified full revision available.
        key = (run, ticket, COMMANDS[name], attempt, candidate)
        if collect(db, "start", *key):
            return db, key
    except Exception:
        unavailable()
    return None


def finish_command(event, result):
    if event:
        db, key = event
        collect(db, result, *key)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid timing arguments. See --help.\n")


def main(argv=None):
    import sqlite3
    parser = Parser(description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="action", required=True)
    query = commands.add_parser("summary", allow_abbrev=False)
    query.add_argument("feature")
    query.add_argument("--full", action="store_true")
    for action in ("start", "ok", "failed", "interrupted", "report"):
        cmd = commands.add_parser(action, allow_abbrev=False)
        cmd.add_argument("db")
        cmd.add_argument("run")
        if action != "report":
            cmd.add_argument("ticket")
            cmd.add_argument("stage", choices=STAGES)
            cmd.add_argument("attempt", type=int)
            cmd.add_argument("candidate")
            cmd.add_argument("--resource")
            cmd.add_argument("--evidence")
    args = parser.parse_args(argv)
    try:
        if args.action == "summary":
            db = os.getenv("SDD_TIMING_DB") or default_db()
            run = os.getenv("SDD_TIMING_RUN") or task_run(args.feature)
            data = report(db, run) if args.full else summary(db, run)
            if data is None:
                return 1
            print(json.dumps(data, sort_keys=True))
        elif args.action == "report":
            print(json.dumps(report(args.db, args.run), sort_keys=True))
        else:
            record(**vars(args))
    except (sqlite3.Error, OSError, ValueError):
        parser.exit(1, "Timing unavailable or invalid metadata. Preserve the log and disable timing.\n")


if __name__ == "__main__":
    main()
