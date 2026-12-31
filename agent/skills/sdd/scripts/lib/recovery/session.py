"""Read-only ownership guidance. No verified host adapter is available yet."""
import os
import secrets
from pathlib import Path

from ..workspace import digest, read_record, resolve_feature, snapshot, verify


def verified_identity():
    # Environment hints cannot attest the caller.
    return None


def session_command(args):
    feature = resolve_feature(Path.cwd(), explicit=args.feature, root=args.root)
    lease = feature / ".sdd-owner"
    old = snapshot(lease)
    owner = read_record(lease, old)
    if not owner:
        return dict(ok=True, action="unoccupied")
    writer = Path(owner["workspace"]) / ".sdd-writer"
    current = snapshot(writer)
    if owner["feature"] != str(feature) or read_record(writer, current) != owner:
        raise ValueError("两份占用不一致，停止并人工核查")
    verify(lease, old)
    verify(writer, current)
    return guidance(owner, args)


def guidance(owner, args):
    identity = verified_identity()
    original = owner.get("session")
    if (original and identity and original["machine"] == identity["machine"]
            and original != identity and not args.cannot_return):
        return dict(ok=True, action="return", session=original,
                    guidance="请返回原宿主和线程，确认无法返回后再人工预检")
    token = os.environ.get("SDD_TOKEN", "")
    if identity and original == identity and token and secrets.compare_digest(
            owner["proof"], digest(token.encode())):
        return dict(ok=True, action="continue", guidance="沿用原凭据按原契约继续")
    return dict(ok=True, action="manual", guidance="人工预检，换权须独立授权")
