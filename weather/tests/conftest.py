"""
Make the flat weather modules (import config, import rules, ...) importable in tests.

Other parts of the repo have flat modules with the same names, e.g. their own config.py.
When pytest runs the whole repo, one of those may already be imported under that name,
so any already-imported module with a weather module's name is dropped first. The
weather tests then import the weather versions.
"""

import sys
from pathlib import Path

WEATHER_DIR = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(WEATHER_DIR))
for module_file in WEATHER_DIR.glob("*.py"):
    sys.modules.pop(module_file.stem, None)
