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
    if not identity or not original:
        session_state = "unknown"
    elif identity == original:
        session_state = "same"
    else:
        session_state = "different"
    token = os.environ.get("SDD_TOKEN", "")
    valid = bool(token and token.isascii() and
                 secrets.compare_digest(owner["proof"], digest(token.encode())))
    credential = "valid" if valid else ("missing" if not token else "invalid")
    if valid:
        return dict(ok=True, action="continue", identity=session_state,
                    credential=credential, options=[],
                    guidance="有效凭据通过现场核验后沿用原权")
    if credential == "missing" and session_state != "same":
        return dict(ok=True, action="manual", identity=session_state,
                    credential=credential,
                    options=["provide_token", "force_transfer"],
                    guidance="缺少 SDD_TOKEN，并提供凭据或强制换权两个选项")
    if credential == "missing":
        return dict(ok=True, action="manual", identity=session_state,
                    credential=credential, options=["force_transfer"],
                    guidance="原会话缺少 SDD_TOKEN，引导强制换权；预检须独立授权")
    return dict(ok=True, action="manual", identity=session_state,
                credential=credential, options=["force_transfer"],
                guidance="SDD_TOKEN 无效，引导强制换权；预检须独立授权")
