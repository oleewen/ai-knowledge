"""Build a reproducible, non-runtime archive from the audited legacy revision."""
import hashlib
import io
import json
import os
import posixpath
import re
import subprocess
import tarfile
import zipfile

from migration_cutover_journal import guard
from migration_plan_history import PRESERVED

REV = "58567f8b3658f5ebf24a77e8d2b8f612b6aa2c90"
TREES = ("agent/layouts/", "agent/protocols/", "agent/rules/", "agent/scripts/",
         "agent/semantics/", "agent/skills/sdx-design/references/")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build(root):
    paths = TREES
    result = subprocess.run(["git", "--no-replace-objects", "-C", str(root.parent),
                             "archive", "--format=tar", REV, "--", *paths],
                            stdout=subprocess.PIPE)
    if result.returncode:
        raise RuntimeError(f"legacy archive requires local Git revision {REV}")
    files = {}
    pending = ["agent/" + old for old in PRESERVED]
    with tarfile.open(fileobj=io.BytesIO(result.stdout)) as tree:
        while pending:
            key = pending.pop()
            if key in files:
                continue
            if key not in tree.getnames() or not tree.getmember(key).isfile():
                raise RuntimeError(f"missing legacy dependency: {key}")
            data = files[key] = tree.extractfile(key).read()
            if key.endswith(".md"):
                for link in re.findall(r"\]\(([^)#\s]+)", data.decode()):
                    target = posixpath.normpath(posixpath.join(posixpath.dirname(key), link))
                    if target.startswith(paths) and ":" not in target and target.endswith(
                            (".md", ".json", ".sh", ".py", ".ttl", ".yaml")):
                        pending.append(target)
    hashes = {key: sha(data) for key, data in files.items()}
    for old, digest in PRESERVED.items():
        if hashes["agent/" + old] != digest:
            raise RuntimeError(f"legacy archive mismatch: {old}")
    manifest = dict(revision=REV, originals=sorted(PRESERVED), sha256=hashes)
    files["manifest.json"] = json.dumps(manifest, sort_keys=True, indent=2).encode()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for name in sorted(files):
            archive.writestr(zipfile.ZipInfo(name), files[name])
    return buf.getvalue(), len(hashes)


def verify(store, info, data=None):
    path = store / info["path"]
    guard(path, store)
    if data is not None and not os.path.lexists(path):
        path.parent.mkdir(parents=True, exist_ok=True)
        guard(path, store)
        with path.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    if path.is_symlink() or not path.is_file() or sha(path.read_bytes()) != info["sha256"]:
        raise RuntimeError(f"legacy archive conflict: {path}")


def preview(args, plan):
    data, count = build(args.agent_root)
    digest = sha(data)
    if digest != "997c7ced1abf664b237ce38988a770eb70ffdc25777179f7824028209734f14b":
        raise RuntimeError("unexpected legacy archive contents")
    info = dict(path=f".agent-install/archives/{digest}.zip", revision=REV,
                originals=sorted(PRESERVED), members=count, sha256=digest)
    if os.path.lexists(args.store / info["path"]):
        verify(args.store, info)
    plan["archive"] = info
    for old in info["originals"]:
        del plan["keep"][old]
        plan["delete"].append(old)
        plan["backup"].append(old)
