"""Make the flat weather modules (import config, import rules, ...) importable in tests"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
