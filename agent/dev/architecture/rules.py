"""仓内扩展共用标准规则的包与引用，禁止重新扫描。"""


def self_dependency(root, packages, refs):
    for package in packages:
        if package.kind == "module" and (
                package.name in package.dependencies or package.name in package.capability_dependencies):
            yield dict(rule="REPO-01", source=package.manifest, target=package.manifest)


REPOSITORY_RULES = (self_dependency,)
