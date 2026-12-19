"""``python -m studio``: start the Studio on 127.0.0.1 (default port 8100)."""
from __future__ import annotations

import logging
import os

# One BLAS thread: the Studio's arrays are small, and the laptop may be busy with other work.
for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_name, "1")

import uvicorn  # noqa: E402

from .app import create_app  # noqa: E402
from .config import BIND_HOST, Settings  # noqa: E402


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)       # no request lines for calls to the provider
    settings = Settings.load()
    uvicorn.run(create_app(settings), host=BIND_HOST, port=settings.port, log_level="info")


if __name__ == "__main__":
    main()
