"""Runs every scenario in tests/features. Step definitions live in tests/bdd/steps_*.py. Human-only."""

from pathlib import Path

from pytest_bdd import scenarios

HERE = Path(__file__).parent
FEATURES = HERE.parent / "features"
pytest_plugins = [f"tests.bdd.{path.stem}" for path in sorted(HERE.glob("steps_*.py"))]

if any(FEATURES.rglob("*.feature")):
    scenarios(str(FEATURES))
