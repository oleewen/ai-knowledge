"""Raw improvement storage. Epoch seconds, no report reads or aggregation.

Join spans and span_context on all five keys, then improvement_runs by unique run.
The first observed endpoint (COALESCE(start, finish)) dates each raw event.
A parent has NULL parent_run. Legacy standalone CLI children have no spec
and must not be attributed to any named spec. Only parents carry summaries.
"""
import hashlib
import json
import math
import os
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import NamedTuple


class Scope(NamedTuple):
    project: str
    parent: str
    run: str
    spec: str | None

    def requirement(self):
        return Scope(self.project, self.parent, self.parent, None)


def project_key(project):
    return hashlib.sha256(os.fsencode(Path(project).resolve())).hexdigest()


def scope(project, alias, spec=None):
    """Stable project and requirement keys, independent of the archive directory."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,47}", alias):
        raise ValueError("invalid requirement")
    if spec is not None and (not spec.startswith("spec-") or len(spec) <= 5
                             or Path(spec).name != spec):
        raise ValueError("invalid spec")
    key = project_key(project)
    parent = "req-" + hashlib.sha256(f"{key}:{alias}".encode()).hexdigest()[:40]
    run = child_run(parent, spec) if spec else parent
    return Scope(key, parent, run, spec)


def resolve_scope(db, project, alias, spec=None, *, standalone=False):
    """Accept a previously issued physical run or the coordinator's public alias."""
    owner = scope(project, alias, spec)
    if re.fullmatch(r"(?:sub|req)-[a-f0-9]{40}", alias):
        with closing(sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro",
                                     uri=True, timeout=0.2)) as conn:
            row = conn.execute("SELECT parent_run,spec FROM improvement_runs WHERE project=? AND run=?",
                               (owner.project, alias)).fetchone()
        if not row or (row[0] and spec and spec != row[1]):
            raise ValueError("unknown or conflicting run")
        if row[0]:
            return Scope(owner.project, row[0], alias, row[1])
        if standalone:
            raise ValueError("ticket needs spec")
        return Scope(owner.project, alias, child_run(alias, spec) if spec else alias, spec)
    if standalone:
        return owner._replace(run=alias)
    return owner


def child_run(parent, spec):
    return "sub-" + hashlib.sha256(f"{parent}:{spec}".encode()).hexdigest()[:40]


def begin_write(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS spans (
            run TEXT, ticket TEXT, stage TEXT, attempt INTEGER, candidate TEXT,
            start REAL, clock REAL, finish REAL, result TEXT, resource TEXT, evidence TEXT,
            PRIMARY KEY(run,ticket,stage,attempt,candidate))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS span_context (
            run TEXT, ticket TEXT, stage TEXT, attempt INTEGER, candidate TEXT,
            phase TEXT, clock_id TEXT, automatic INTEGER,
            PRIMARY KEY(run,ticket,stage,attempt,candidate))""")
    conn.execute("BEGIN IMMEDIATE")


def bind(conn, owner, collected_at):
    """Call under BEGIN IMMEDIATE after creating the two event tables."""
    conn.execute("""CREATE TABLE IF NOT EXISTS improvement_runs (
        project TEXT NOT NULL, run TEXT NOT NULL UNIQUE, parent_run TEXT, spec TEXT,
        version INTEGER NOT NULL, collected_at REAL NOT NULL, summary TEXT,
        outcome TEXT, outcome_at REAL, outcome_clock TEXT, outcome_collected_at REAL,
        outcome_version TEXT, outcome_task TEXT, outcome_sequence INTEGER,
        PRIMARY KEY(project,run), UNIQUE(project,parent_run,spec))""")
    prepare_retention(conn)
    project, parent, run, spec = owner
    if run != parent and spec is None and conn.execute(
            "SELECT 1 FROM improvement_runs WHERE project=? AND run=?",
            (project, parent)).fetchone() and not conn.execute(
            "SELECT 1 FROM improvement_runs WHERE project=? AND parent_run=? AND run=?",
            (project, parent, run)).fetchone():
        raise ValueError("named requirement needs an explicit spec")
    identities = [(project, parent, None, None)]
    if run != parent:
        identities.append((project, run, parent, spec))
    for identity in identities:
        existing = conn.execute("SELECT project,run,parent_run,spec FROM improvement_runs WHERE run=?",
                                (identity[1],)).fetchone()
        if existing is not None:
            if tuple(existing) != identity:
                raise ValueError("ambiguous owner")
            continue
        if conn.execute("""SELECT 1 FROM spans WHERE run=? UNION ALL
                           SELECT 1 FROM span_context WHERE run=? LIMIT 1""", (identity[1],)*2).fetchone():
            raise ValueError("unowned historical events")
        conn.execute("""INSERT INTO improvement_runs(project,run,parent_run,spec,version,collected_at)
                        VALUES (?,?,?,?,4,?)""", (*identity, collected_at))

    expire(conn, project, collected_at)


def verified_result(db, owner, record, *, confirmed_at, clock_id=None):
    """Consume a freshly verified delivery receipt. None means no reliable endpoint.

    Only the coordinator supplies whole-task receipts. Never call on a later read.
    """
    if record["stage"] != "delivery":
        return
    status = record["result"]
    if status not in ("pending", "progress", "failed", "interrupted", "declined",
                      "completed", "terminated"):
        return
    if owner.run != owner.parent or (confirmed_at is not None and not math.isfinite(confirmed_at)):
        raise ValueError("invalid delivery scope or time")
    if clock_id is not None and not re.fullmatch(r"[a-z0-9-]{1,32}", clock_id):
        raise ValueError("invalid clock")
    endpoint = confirmed_at if status in ("completed", "terminated") else None
    version = record["version"]
    if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", version):
        version = None
    task = hashlib.sha256(record["task"].encode()).hexdigest()
    now = time.time()
    with closing(sqlite3.connect(db, timeout=0.2)) as conn, conn:
        begin_write(conn)
        bind(conn, owner, now)
        # BEGIN IMMEDIATE serializes the first binding. Cleanup retains outcome_task.
        if conn.execute("""SELECT 1 FROM improvement_runs
                WHERE project=? AND outcome_task=? AND run<>? LIMIT 1""",
                (owner.project, task, owner.run)).fetchone():
            raise ValueError("delivery task belongs to another run")
        conn.execute("""UPDATE improvement_runs SET outcome=?,outcome_at=?,outcome_clock=?,
            outcome_collected_at=?,outcome_version=?,outcome_task=?,outcome_sequence=?
            WHERE project=? AND run=? AND (outcome_task IS NULL OR
                (outcome_task=? AND outcome_sequence<? AND coalesce(terminal,0)=0
                 AND coalesce(outcome,'') NOT IN ('completed','terminated')))""",
            (status, endpoint, clock_id, now, version, task, record["sequence"],
             owner.project, owner.run, task, record["sequence"]))


LIFETIME = 30 * 86400
KEY = "run,ticket,stage,attempt,candidate"
MATCH = "run=? AND ticket=? AND stage=? AND attempt=? AND candidate=?"


def prepare_retention(conn):
    columns = {r[1] for r in conn.execute("PRAGMA table_info(improvement_runs)")}
    for name in ("retired", "pending_cleanup", "expired", "terminal"):
        if name not in columns:
            kind = "INTEGER" if name in ("expired", "terminal") else "TEXT"
            conn.execute(f"ALTER TABLE improvement_runs ADD COLUMN {name} {kind}")


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def retired(conn, run):
    row = conn.execute("SELECT retired FROM improvement_runs WHERE run=?", (run,)).fetchone()
    return json.loads(row[0] or "[]")


def remove_events(conn, keys):
    # Keep only opaque replay identities, including the one-shot milestones.
    removed = {}
    for key in keys:
        for table in ("span_context", "spans"):
            if conn.execute(f"DELETE FROM {table} WHERE {MATCH}", key).rowcount != 1:
                raise ValueError("event pair changed")
        removed.setdefault(key[0], []).append(fingerprint(key))
    for run, tokens in removed.items():
        conn.execute("UPDATE improvement_runs SET retired=? WHERE run=?",
                     (json.dumps(retired(conn, run) + tokens), run))


def valid_binding(project, run, parent, spec):
    if parent is None:
        return spec is None and bool(re.fullmatch(r"req-[0-9a-f]{40}", run))
    if spec is not None:
        return run == child_run(parent, spec)
    return parent == "req-" + hashlib.sha256(f"{project}:{run}".encode()).hexdigest()[:40]


def raw_snapshot(conn, owner):
    rows = conn.execute("""SELECT * FROM improvement_runs WHERE project=?
        AND (run=? OR parent_run=?) ORDER BY parent_run,run""",
        (owner.project, owner.parent, owner.parent))
    names = [col[0] for col in rows.description]
    runs = [dict(zip(names, row)) for row in rows]
    if (not runs or runs[0]["run"] != owner.parent or runs[0]["parent_run"] is not None
            or runs[0]["spec"] is not None or any(r["version"] != 4 for r in runs)
            or not any((r["run"], r["spec"]) == (owner.run, owner.spec) for r in runs)):
        raise ValueError("invalid requirement binding")
    expired = False
    events = []
    for run in runs:
        if not valid_binding(owner.project, run["run"], run["parent_run"], run["spec"]):
            raise ValueError("inconsistent run identity")
        expired |= bool(run.pop("expired"))
        run.pop("terminal")
        run.pop("retired")
        run.pop("pending_cleanup")
        observed = run["outcome_collected_at"]
        if run["outcome"] and (not isinstance(observed, (float, int)) or observed < 0):
            raise ValueError("unknown outcome collection time")
        rows = conn.execute(f"""SELECT * FROM spans JOIN span_context USING({KEY})
            WHERE run=? ORDER BY start,spans.rowid""", (run["run"],))
        fields = [col[0] for col in rows.description]
        group = [dict(zip(fields, row)) for row in rows]
        for table in ("spans", "span_context"):
            count, = conn.execute(f"SELECT count(*) FROM {table} WHERE run=?", (run["run"],)).fetchone()
            if count != len(group):
                raise ValueError("unpaired event")
        for event in group:
            collected = event["start"] if event["start"] is not None else event["finish"]
            if not isinstance(collected, (float, int)) or collected < 0:
                raise ValueError("unknown collection time")
        events.extend(group)
    saved = runs[0].pop("summary")
    return runs, events, expired, saved


def snapshot_digest(runs, events, expired):
    return fingerprint((runs, events, expired))


def event_key(event):
    return tuple(event[k] for k in KEY.split(","))


def _advance_pending(conn, project, parents, keys, cutoff):
    """Project only the scheduled expiry from an exact, locked pre-delete image."""
    for parent in parents:
        row = conn.execute("""SELECT pending_cleanup FROM improvement_runs
            WHERE project=? AND run=? AND parent_run IS NULL AND pending_cleanup IS NOT NULL""",
            (project, parent)).fetchone()
        if not row:
            continue
        owner = Scope(project, parent, parent, None)
        runs, events, expired, saved = raw_snapshot(conn, owner)
        before = snapshot_digest(runs, events, expired)
        # Never rebase on a changed row, even if it too is about to expire.
        pending = "drift"
        if row[0] == fingerprint((before, saved)):
            remaining = [e for e in events if event_key(e) not in keys]
            observed = runs[0]["outcome_collected_at"]
            if observed is not None and 0 <= observed <= cutoff:
                runs[0].update(outcome=None, outcome_at=None, outcome_clock=None,
                               outcome_version=None, outcome_collected_at=None)
            pending = fingerprint((snapshot_digest(runs, remaining, True), saved))
        conn.execute("UPDATE improvement_runs SET pending_cleanup=? WHERE project=? AND run=?",
                     (pending, project, parent))


def expire(conn, project, now):
    """Maintenance only, inside the writer lock. Never aggregate during collection."""
    rows = conn.execute(f"""SELECT {KEY},r.parent_run,r.spec FROM spans JOIN span_context USING({KEY})
        JOIN improvement_runs r USING(run)
        WHERE r.project=? AND r.version=4 AND coalesce(start,finish) BETWEEN 0 AND ?
        AND EXISTS (SELECT 1 FROM improvement_runs p WHERE p.project=r.project
          AND p.run=coalesce(r.parent_run,r.run) AND p.parent_run IS NULL AND p.spec IS NULL AND p.version=4)""",
        (project, now - LIFETIME)).fetchall()
    keys = set()
    parents = {row[0] for row in conn.execute("""SELECT run FROM improvement_runs
        WHERE project=? AND parent_run IS NULL AND spec IS NULL AND version=4
        AND pending_cleanup IS NOT NULL AND outcome_collected_at BETWEEN 0 AND ?""",
        (project, now - LIFETIME))}
    for row in rows:
        if valid_binding(project, row[0], row[5], row[6]):
            keys.add(row[:5])
            parents.add(row[5] or row[0])
    _advance_pending(conn, project, parents, keys, now - LIFETIME)
    remove_events(conn, keys)
    conn.executemany("UPDATE improvement_runs SET expired=1 WHERE run=?",
                     {(key[0],) for key in keys})
    conn.execute("""UPDATE improvement_runs SET expired=1,terminal=outcome IN ('completed','terminated'),
        outcome=NULL,outcome_at=NULL,
        outcome_clock=NULL,outcome_version=NULL,outcome_collected_at=NULL
        WHERE project=? AND parent_run IS NULL AND spec IS NULL AND version=4
        AND outcome_collected_at BETWEEN 0 AND ?""", (project, now - LIFETIME))
