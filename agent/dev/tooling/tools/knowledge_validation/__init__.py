"""Keep legacy imports on the same implementation as the public CLI."""
from pathlib import Path

tools = Path(__file__).resolve().parent.parent
root = tools.parents[2 if tools.parent.name == 'tooling' else 1]
package = root / 'modules/knowledge/instance/cli/scripts/knowledge_validation'
if not package.is_dir():
    raise ImportError(f'missing required export: {package}')
__path__ = [str(package), str(Path(__file__).parent)]
