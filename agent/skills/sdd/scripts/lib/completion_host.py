"""Read an independently published, deployment-owned completion grant."""
import json
import os
import re
import stat
import sys
from pathlib import Path

import yaml

from .acceptance import current_context
from .dispatch import unique_fields
from .evidence_core.requirements import evidence_record
from .integration import latest_landing
from .tickets import Snapshot, parse_markdown, yaml_blocks
from .verify import names
from .workspace import digest, snapshot, verify


def grant_path(feature, root):
    import pwd

    uid = os.getuid()
    home = Path(pwd.getpwuid(uid).pw_dir)
    folder = home / ".sdd-host" / digest(os.fsencode(root))
    path = folder / "completion.json"
    try:
        resolved = path.resolve()
    except RuntimeError as exc:
        raise ValueError("宿主授权路径无效") from exc
    if (not home.is_absolute() or home == home.parent or uid != os.geteuid()
            or resolved != path or path.is_relative_to(root)
            or path.is_relative_to(feature) or any((p / ".git").exists() for p in path.parents)):
        raise ValueError("宿主授权必须位于项目外的账户目录")
    for directory in (home, folder.parent, folder):
        info = directory.lstat()
        forbidden = 0o022 if directory == home else 0o077
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != uid or info.st_mode & forbidden:
            raise ValueError("宿主目录须由当前用户独占")
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != uid or info.st_mode & 0o077
            or info.st_nlink != 1):
        raise ValueError("宿主授权文件须由当前用户独占")
    return path


def live_regression(root, proof):
    """Use the deployment's R03 reader, never the candidate's Gate or runner."""
    host = Path(__file__).resolve().parents[4]
    reader = host / "dev/testing/regression.py"
    if not reader.is_file():
        raise ValueError("宿主缺少 R03 输入核验入口")
    sys.path.insert(0, str(host))
    try:
        from dev.testing import regression
    finally:
        sys.path.pop(0)
    if Path(regression.__file__).resolve() != reader.resolve():
        raise ValueError("宿主 R03 输入核验入口不符")

    class Replay(regression.Gate):
        def plan(self, name):
            # preview normally invokes run.sh. Only replay plans from verified E10.
            return [tuple(row) for row in proof["suite_plans"][name]]

    state = Replay(root).preview()
    if proof["targets"] != ["development"] and not state["ready"]:
        raise ValueError("回归现场或回执已失效")
    return state


def receipts(root, proof):
    """Recheck persisted R02/R03 reports without executing candidate code."""
    state = live_regression(root, proof)
    baseline, inputs = state["baseline"], state["inputs"]
    if (baseline != proof["baseline"]
            or {k: v for k, v in inputs.items() if k != "repository"} != proof["environment"]):
        raise ValueError("验证现场输入已变化")
    stamps = {}
    full = proof["targets"] != ["development"]
    suites = set()
    receipt = None
    for row in proof["checks"]:
        if not names([row["identity"]]) or row["status"] != "passed":
            raise ValueError("检查未通过")
        if not row["digest"]:
            if (row["source"] != "execute" or row["command"] not in proof["executed"]
                    or row["evidence"] or full and row["suite"] in ("full", "integration")):
                raise ValueError("缺实测依据")
            continue
        round_id = proof["round_id"]
        if not re.fullmatch("[0-9a-f]{32}", round_id):
            raise ValueError("无有效回归轮次")
        folder = root / ".agent-regression" / round_id
        if receipt is None:
            index = folder.parent / "current.json"
            if index.resolve() != index or not index.is_file():
                raise ValueError("缺当前回归回执")
            stamps[str(index)] = snapshot(index)
            receipt = json.loads(index.read_bytes(), object_pairs_hook=unique_fields)
            verify(index, stamps[str(index)])
            if (state["round_id"] != round_id or receipt["round_id"] != round_id
                    or receipt["baseline"] != baseline
                    or receipt["inputs"] != inputs):
                raise ValueError("回归轮次或工程输入已变化")
        path = root / row["evidence"]
        if (path.resolve() != path or not path.is_relative_to(folder) or path.name != "report.json"
                or not path.is_file()):
            raise ValueError("回归报告路径无效")
        if row["suite"] in ("full", "integration"):
            if (path.parent != folder / row["suite"] or receipt[row["suite"]] != row["digest"]
                    or state.get(row["suite"]) != row["digest"]):
                raise ValueError("回归套件不符")
            suites.add(row["suite"])
        if str(path) not in stamps:
            stamps[str(path)] = snapshot(path)
        if stamps[str(path)][2] != row["digest"]:
            raise ValueError("回归报告变化")
    if full and suites != {"full", "integration"}:
        raise ValueError("缺同轮完整回归报告")
    return stamps


def bind(feature, head):
    try:
        view = Snapshot(feature)
        first = next((feature / "issues").glob("*.md"))
        root = Path(view.get(first).header["claim"]["workspace"])
        if not root.is_absolute() or root.resolve() != root:
            raise ValueError("集成工作区不明确")
        path = grant_path(feature, root)
        stamp = snapshot(path)
        grant = json.loads(path.read_bytes(), object_pairs_hook=unique_fields)
        facts = materialize(feature, head, grant, root, view)
        verify(grant_path(feature, root), stamp)
        return dict(facts, approval=stamp)
    except (KeyError, IndexError, TypeError, AttributeError, StopIteration, ImportError, yaml.YAMLError) as exc:
        raise ValueError(f"宿主结案授权不完整 {exc}") from exc


def materialize(feature, head, grant, root, view):
    allowed = {"feature", "candidate", "evidence", "context", "published_issues", "verification",
               "tickets", "overall", "compatibility", "consumers", "sealed_tickets"}
    if (grant.keys() - allowed or not isinstance(grant["context"], dict)
            or not names([grant["evidence"]]) or not names(grant["published_issues"])):
        raise ValueError("宿主结案授权字段不符")
    context = current_context(feature, grant["context"])
    context.setdefault("workspace", str(root))
    plan = context["review_plan"]
    proof = grant["verification"]
    keys = grant["published_issues"]
    reviews = proof["reviews"]
    if (grant["feature"] != str(feature) or grant["candidate"] != head
            or context["workspace"] != str(root) or context["version"] != head
            or proof["tree"] != str(root) or proof["base"] != plan["base"]
            or not names([proof["baseline"], proof["inputs"]]) or proof["pending"] != []
            or set(plan["tickets"]) != set(keys) or grant["tickets"].keys() - set(keys)
            or reviews["candidate"] != head or reviews["gaps"] != []
            or reviews["regular"] != "passed"
            or reviews["high"] != ("passed" if plan["high_risk"] else "not_applicable")):
        raise ValueError("宿主授权与验证范围不符")
    stamps = receipts(root, proof)
    tickets = {}
    for key in keys:
        parsed = view.get(view.resolve(key))
        landing = latest_landing(parsed)
        review = landing["review"]
        writers = json.loads(review["handback"])
        if (not re.fullmatch("[0-9a-f]{64}", review["authority"]) or not names(writers)
                or parsed.header["claim"]["worker"] not in writers
                or not set(writers).issubset(context["implementers"])):
            raise ValueError("落地授权缺失或实施者清单遗漏交回人员")
        source = plan["tickets"][key]
        if (source["base"] != landing["base"] or source["candidate"] != landing["head"]
                or source["before"] != landing.get("expected", landing["base"])):
            raise ValueError("审查范围与签名落地不符")
        if key not in grant["tickets"]:
            continue
        row = grant["tickets"][key]
        if row.keys() != {"authority", "review", "checks", "results"}:
            raise ValueError("票级授权字段不符")
        if row["authority"] != review["authority"]:
            raise ValueError("E05 落地授权摘要不符")
        rows = row["review"]
        if not rows or evidence_record(parsed.blocks).get("review") != rows:
            continue
        axes = {r["axis"]: r["reviewer"] for r in rows}
        tickets[key] = dict(candidate=head, checks=row["checks"], results=row["results"],
                            review="pass", high_risk=source.get("high_risk", plan["high_risk"]),
                            standards_by=axes.get("standards"), behavior_by=axes.get("behavior"))
    facts = dict(grant, tickets=tickets, trusted_context=context, receipts=stamps)
    overall = facts.pop("overall", None)
    path = feature / "evidence/acceptance.md"
    report = snapshot(path)
    if not overall or overall.keys() != {"report", "review", "verifier", "verdict"}:
        return facts
    if len(keys) == 1:
        ticket = view.get(view.resolve(keys[0]))
        expected = digest(ticket.evidence.encode())
        actual = evidence_record(ticket.blocks)
    elif report:
        expected = report[2]
        content = path.read_bytes().replace(b"\r\n", b"\n")
        verify(path, report)
        actual = evidence_record(yaml_blocks(content, parse_markdown(content)))
    else:
        return facts
    if overall["report"] == expected and overall["review"] and actual.get("review") == overall["review"]:
        facts["overall"] = dict(candidate=head, coverage=keys, review="pass", gaps=[],
                                reviewer=overall["review"][0]["reviewer"],
                                verifier=overall["verifier"], verdict=overall["verdict"])
    return facts
