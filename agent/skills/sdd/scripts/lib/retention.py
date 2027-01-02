"""Internal explicit-retro storage. One snapshot per requirement, times in seconds."""
import json
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path
from typing import NamedTuple

from . import improvement as store
from .cli import improvement_enabled


class Snapshot(NamedTuple):
    owner: store.Scope
    parent: dict
    children: list
    events: list
    expired: bool
    summary: dict | None
    digest: str


@contextmanager
def _transaction(db, project, owner, retro):
    if (retro is not True or not improvement_enabled(Path(project))
            or store.project_key(project) != owner.project):
        raise ValueError("unauthorized retrospective")
    uri = Path(db).resolve().as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True, timeout=0.2)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        store.prepare_retention(conn)
        yield conn


def _read(conn, owner):
    rows = conn.execute("""SELECT * FROM improvement_runs WHERE project=?
        AND (run=? OR parent_run=?) ORDER BY parent_run,run""",
        (owner.project, owner.parent, owner.parent))
    names = [col[0] for col in rows.description]
    runs = [dict(zip(names, row)) for row in rows]
    if (not runs or runs[0]["run"] != owner.parent or runs[0]["parent_run"] is not None
            or runs[0]["spec"] is not None or any(r["version"] != 4 for r in runs)
            or not any((r["run"], r["spec"]) == (owner.run, owner.spec) for r in runs)):
        raise ValueError("invalid requirement binding")
    parent, *children = runs
    expired = False
    events = []
    for run in runs:
        if not store.valid_binding(owner.project, run["run"], run["parent_run"], run["spec"]):
            raise ValueError("inconsistent run identity")
        expired |= bool(run.pop("expired"))
        run.pop("terminal")
        run.pop("retired")
        run.pop("pending_cleanup")
        observed = run["outcome_collected_at"]
        if run["outcome"] and (not isinstance(observed, (float, int)) or observed < 0):
            raise ValueError("unknown outcome collection time")
        rows = conn.execute(f"""SELECT * FROM spans JOIN span_context USING({store.KEY})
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
    saved = parent.pop("summary")
    digest = store.fingerprint((runs, events, expired))
    return Snapshot(owner, parent, children, events, expired, json.loads(saved) if saved else None, digest)


def snapshot(db, project, owner, *, retro=False):
    """M03/M04/M06: scope from resolve_scope, parent and children plus joined raw events."""
    with _transaction(db, project, owner, retro) as conn:
        store.expire(conn, owner.project, time.time())
        return _read(conn, owner)


def _encode(data):
    import re
    required = {"version", "size", "risk", "dependencies", "resources",
                "main_seconds", "full_seconds", "status", "gaps"}
    optional = {"coverage", "environment", "sample", "scope", "main_net_seconds",
                "full_net_seconds", "retries", "recoveries", "complete"}
    if not required <= data.keys() <= required | optional:
        raise ValueError("invalid summary fields")
    for name, value in data.items():
        if name == "gaps":
            if not isinstance(value, list) or len(value) > 64:
                raise ValueError("invalid gaps")
            values = value
        elif name == "complete":
            if type(value) is not bool:
                raise ValueError("invalid completeness")
            continue
        elif name.endswith("_seconds") or name in ("retries", "recoveries"):
            if value is not None and (type(value) not in (int, float) or value < 0):
                raise ValueError("invalid measure")
            continue
        elif name not in ("version", "status") and (value is None or type(value) in (int, float)):
            continue
        else:
            values = [value]
        for token in values:
            if not isinstance(token, str) or not re.fullmatch(r"[\w.-]{1,64}", token):
                raise ValueError("expected short category")
    return json.dumps(dict(data, generated_at=time.time()), sort_keys=True, allow_nan=False)


def save_summary(db, project, view, data, *, retro=False, output_success=False):
    """Call only after successful output. Retry with the same or a fresh snapshot.

    Pass the unmodified Snapshot and a flat dict of v4 feature labels, seconds
    (None for unknown), status and short gap codes. See _encode for allowed keys.
    Existing summary wins. A pending digest binds cleanup to both committed
    content and its exact input, even across process restarts.
    """
    if output_success is not True:
        return None
    owner = view.owner
    key = owner.project, owner.parent
    with _transaction(db, project, owner, retro) as conn:
        store.expire(conn, owner.project, time.time())
        current = _read(conn, owner)
        if current.summary is None:
            if view != current:
                raise ValueError("stale snapshot")
            encoded = _encode(data)
            pending = store.fingerprint((current.digest, encoded))
            changed = conn.execute("""UPDATE improvement_runs SET summary=?,pending_cleanup=?
                WHERE project=? AND run=? AND parent_run IS NULL AND summary IS NULL""",
                (encoded, pending, *key))
            if changed.rowcount != 1:
                raise ValueError("summary not saved")
        else:
            encoded = json.dumps(current.summary, sort_keys=True, allow_nan=False)

    # Reopen after commit. Hold the writer lock from readback through both deletes.
    with _transaction(db, project, owner, retro) as conn:
        row = conn.execute("""SELECT summary,pending_cleanup FROM improvement_runs
            WHERE project=? AND run=? AND parent_run IS NULL""", key).fetchone()
        if not row or row[0] != encoded:
            raise ValueError("summary readback failed")
        if row[1] is None:
            return json.loads(encoded)
        current = _read(conn, owner)
        if row[1] != store.fingerprint((current.digest, encoded)):
            raise ValueError("cleanup snapshot changed")
        store.remove_events(conn, [tuple(e[k] for k in store.KEY.split(",")) for e in current.events])
        conn.execute("""UPDATE improvement_runs SET pending_cleanup=NULL,terminal=1,outcome=NULL,
            outcome_at=NULL,outcome_clock=NULL,outcome_collected_at=NULL,outcome_version=NULL
            WHERE project=? AND run=?""", key)
        return current.summary
