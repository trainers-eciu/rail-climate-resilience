"""
Make the flat tree_risk modules (import config, import zones, ...) importable in tests.

Other parts of the repo have flat modules with the same names, e.g. their own config.py.
Right before pytest imports a test file from this folder, the tree_risk folder is put
first on the import path and any loaded module with a tree_risk module's name that
comes from another folder is dropped. This works whatever order the folders run in.
"""

import sys
from pathlib import Path

TREE_RISK_DIR = Path(__file__).resolve().parents[1]


def pytest_pycollect_makemodule(module_path, parent):
    """Prefer the tree_risk modules before a test file here is imported"""
    folder = str(TREE_RISK_DIR)
    if folder in sys.path:
        sys.path.remove(folder)
    sys.path.insert(0, folder)
    for module_file in TREE_RISK_DIR.glob("*.py"):
        loaded = sys.modules.get(module_file.stem)
        if loaded is None:
            continue
        loaded_file = getattr(loaded, "__file__", None)
        if loaded_file is None or Path(loaded_file).parent != TREE_RISK_DIR:
            del sys.modules[module_file.stem]
