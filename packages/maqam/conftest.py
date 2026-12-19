"""Lets the tests run from a checkout without installing anything: this package and the shared
contracts next to it (packages/contracts) are put on the import path."""
import pathlib
import sys

_here = pathlib.Path(__file__).resolve().parent
for _path in (_here, _here.parent / "contracts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))
