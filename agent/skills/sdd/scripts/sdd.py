"""Public SDD command entry point."""
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.lib.cli import main

    sys.exit(main())
