"""Test bootstrap: make the studio/ package tree importable by top-level name.

MEGUMI Studio modules (schemas, server, desktop, api) live under studio/ after
the repository layout cleanup. The test suite and scripts/ keep their stable
``from schemas ...`` / ``from server ...`` imports, so we expose studio/ on
sys.path once here. The frozen scientific layer (core/, solvers/, scenarios/,
experiments/, scripts/) stays at the repository root and is already importable.
"""
import sys
from pathlib import Path

STUDIO = Path(__file__).resolve().parents[1] / "studio"
if str(STUDIO) not in sys.path:
    sys.path.insert(0, str(STUDIO))
