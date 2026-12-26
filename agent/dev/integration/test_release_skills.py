"""Include skill-owned release combinations in the repository release suite."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


def load_tests(loader, tests, pattern):
    skills = Path(__file__).resolve().parents[2] / "skills"
    for path in sorted(skills.glob("*/tests/release_cases.py")):
        spec = spec_from_file_location(path.parents[1].name + "_release", path)
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        tests.addTests(loader.loadTestsFromModule(module))
    return tests
