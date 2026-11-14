"""Pytest configuration for InfraMesh tests.

Adds the src/ directory to sys.path so that the inframesh package
can be imported from tests.
"""

import sys
from pathlib import Path

# Add src/ to sys.path so that inframesh package is importable
src_path = Path(__file__).parent.parent / "src"
if str(src_path) not in sys.path:
    sys.path.insert(0, str(src_path))
