"""Run an ASGI app on a real socket on 127.0.0.1, in a thread, for the length of a test."""
from __future__ import annotations

import threading
import time

import uvicorn


class Served:
    def __init__(self, app, *, host: str = "127.0.0.1"):
        self._server = uvicorn.Server(uvicorn.Config(app, host=host, port=0, log_level="error", lifespan="on"))
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self.url = ""
        self.port = 0

    def start(self) -> "Served":
        self._thread.start()
        deadline = time.time() + 20
        while not self._server.started:
            if time.time() > deadline or not self._thread.is_alive():
                raise RuntimeError("the test server did not start")
            time.sleep(0.01)
        self.port = self._server.servers[0].sockets[0].getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}"
        return self

    def stop(self) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=10)

    def __enter__(self) -> "Served":
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()
