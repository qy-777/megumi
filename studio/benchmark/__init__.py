"""Headless SDK. The desktop application's packages also live under studio/."""
import sys
from pathlib import Path

_root = str(Path(__file__).resolve().parents[1])
if _root not in sys.path:
    sys.path.insert(0, _root)

from .environment import make

__all__ = ["make"]
