"""Source-only regression adapter. Never distributed with the installer."""
from dev.testing.regression import Gate


def bind_and_apply(request, plan, args, repo):
    gate = Gate(repo)
    original = plan["approval"]
    request.check_target(args.activate_home, writing=args.action == "apply")
    bound = ["activate-home", original] if args.activate_home else original
    plan.update(gate.bind(bound))
    if args.activate_home:
        plan["activation"] = "真实主目录，事务备份，失败回滚，成功后清除备份"
    if args.action == "apply":
        if args.approve != plan["approval"]:
            raise ValueError("计划或回归输入已变化，须重新预览")
        if plan["downgrades"] and not args.allow_downgrade:
            raise ValueError("须明确确认降级")
        evidence = gate.ensure(plan["regression"]["baseline"])

        def verify(repo):
            if repo.resolve() != gate.repo:
                raise ValueError("源码位置已变化")
            gate.recheck(evidence)
            return evidence

        request.apply(original, gate=verify, downgrade=args.allow_downgrade,
                      activate_home=args.activate_home)
        plan["regression"] = evidence
