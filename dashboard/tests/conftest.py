"""
Make the flat dashboard modules (import config, import loader, ...) importable in tests.

Other parts of the repo have flat modules with the same names, e.g. their own config.py.
Right before pytest imports a test file from this folder, the dashboard folder is put
first on the import path and any loaded module with a dashboard module's name that
comes from another folder is dropped. This works whatever order the folders run in.
"""

import sys
from pathlib import Path

DASHBOARD_DIR = Path(__file__).resolve().parents[1]


def pytest_pycollect_makemodule(module_path, parent):
    """Prefer the dashboard modules before a test file here is imported"""
    folder = str(DASHBOARD_DIR)
    if folder in sys.path:
        sys.path.remove(folder)
    sys.path.insert(0, folder)
    for module_file in DASHBOARD_DIR.glob("*.py"):
        loaded = sys.modules.get(module_file.stem)
        if loaded is None:
            continue
        loaded_file = getattr(loaded, "__file__", None)
        if loaded_file is None or Path(loaded_file).parent != DASHBOARD_DIR:
            del sys.modules[module_file.stem]
