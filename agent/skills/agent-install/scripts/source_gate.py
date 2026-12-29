"""Source-only regression adapter. Never distributed with the installer."""
from pathlib import Path

from dev.testing.regression import Gate


def bind_and_apply(request, plan, args, repo):
    gate = Gate(repo)
    original = plan["approval"]
    plan.update(gate.bind(original))
    if args.action == "apply":
        if args.approve != plan["approval"]:
            raise ValueError("计划或回归输入已变化，须重新预览")
        if plan["downgrades"] and not args.allow_downgrade:
            raise ValueError("须明确确认降级")
        if args.home.samefile(Path.home()):
            raise ValueError("仅限隔离目标")
        evidence = gate.ensure(plan["regression"]["baseline"])

        def verify(repo):
            if repo.resolve() != gate.repo:
                raise ValueError("源码位置已变化")
            gate.recheck(evidence)
            return evidence

        request.apply(original, gate=verify, downgrade=args.allow_downgrade)
        plan["regression"] = evidence
