"""Resolution, candidate inventory and exact-lock boundaries."""
from hashlib import sha256
import json

import pytest

from modules.platform.distribution import resolution as api

SOURCE = dict(source="local", snapshot="abc", platform="linux")
ROOTS = {("module", "a"): None}
SPAN = "[1.0.0, 2.0.0)"


def package(name, *deps, serial=1, **changes):
    data = dict(schema=2, kind="module", name=name, version=f"2026.1219.{serial}",
                contract="1.0.0", dependencies=dict.fromkeys(deps, SPAN),
                exports={"api": "run"}, distribution={"include": ["run"]})
    return api.Candidate(**SOURCE, manifest=json.dumps(data | changes).encode(), artifact=name.encode())


def test_shared_dependency_first_and_exact_snapshot():
    pool = [package("a", "b", "c"), package("b", "d"), package("c", "d"), package("d")]
    lock = api.solve(ROOTS, pool, **SOURCE).lock
    assert [r["name"] for r in lock["packages"]] == ["d", "b", "c", "a"]
    root = lock["packages"][-1]
    assert root["manifest_sha256"] == sha256(pool[0].manifest).hexdigest()
    assert root["dependencies"] == {"b": SPAN, "c": SPAN}
    raw = api.dump_lock(lock)
    assert raw == api.dump_lock(api.solve(ROOTS, reversed(pool), **SOURCE).lock)
    assert api.replay(raw, pool, **SOURCE) == lock
    with pytest.raises(ValueError):
        api.replay(raw, pool, lock_sha256="0" * 64, **SOURCE)
    with pytest.raises(ValueError):
        api.replay(raw, pool[:-1], **SOURCE)


def test_numeric_version_order():
    lock = api.solve(ROOTS, [package("a", "b"), package("b", serial=2),
                             package("b", serial=10)], **SOURCE).lock
    assert lock["packages"][0]["version"] == "2026.1219.10"


@pytest.mark.parametrize("pool", [[package("a"), package("a")], [package("a", kind="bundle")],
                                  [package("a", schema=1)], [package("a", schema_version=1)]])
def test_reject_invalid_catalog(pool):
    with pytest.raises(ValueError):
        api.solve(ROOTS, pool, **SOURCE)


def test_cycle_and_conflicting_dependency_chain():
    with pytest.raises(api.PackageResolveError, match="a -> b -> a"):
        api.solve(ROOTS, [package("a", "b"), package("b", "a")], **SOURCE)
    with pytest.raises(api.PackageResolveError, match="module:a -> module:b -> module:d"):
        api.solve(ROOTS, [package("a", "b"), package("b", "d"),
                          package("d", contract="2.0.0")], **SOURCE)


@pytest.mark.parametrize("legacy", [{"packages": []}, {"format": 1}, {"schema": 1}])
def test_no_legacy_lock_read_or_write(legacy):
    with pytest.raises(ValueError):
        api.dump_lock(legacy)
    with pytest.raises(ValueError):
        api.replay(json.dumps(legacy), [package("a")], **SOURCE)
