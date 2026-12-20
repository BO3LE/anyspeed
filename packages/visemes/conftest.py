"""Lets the tests run from a checkout: this package and the shared contracts, neither installed."""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
for path in (HERE, HERE.parent / "contracts"):
    sys.path.insert(0, str(path))
