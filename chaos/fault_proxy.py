"""A small proxy that sits between the bank and its AI model, and misbehaves on request.

    python chaos/fault_proxy.py --port 9000 --upstream http://127.0.0.1:9100

Modes, set with POST /chaos and read with GET /chaos:

    {"mode": "healthy"}                 pass everything through
    {"mode": "slow", "delay": 3}        wait before every reply
    {"mode": "down"}                    refuse everything
    {"mode": "die-after", "replies": 1} let some replies through, then go down
"""

from __future__ import annotations

import argparse
import json
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODES = ("healthy", "slow", "down", "die-after")
# Never send local traffic through a corporate proxy.
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class Faults:
    """The current fault. Shared by all requests, so it needs a lock."""

    def __init__(self):
        self._lock = threading.Lock()
        self.set("healthy")

    def set(self, mode: str, delay: float = 3.0, replies: int = 1) -> dict:
        if mode not in MODES:
            raise ValueError(f"unknown mode {mode!r}, use one of: {', '.join(MODES)}")
        with self._lock:
            self.mode, self.delay, self.replies = mode, float(delay), int(replies)
            self.passed = self.refused = 0
        return self.status()

    def status(self) -> dict:
        with self._lock:
            state = {"mode": self.mode, "passed": self.passed, "refused": self.refused}
            if self.mode == "slow":
                state["delay"] = self.delay
            if self.mode == "die-after":
                state["replies"] = self.replies
            return state

    def admit(self) -> tuple[bool, float]:
        """Decide the fate of one request: (let it through?, seconds to wait first)."""
        with self._lock:
            dead = self.mode == "down" or (self.mode == "die-after" and self.passed >= self.replies)
            if dead:
                self.refused += 1
                return False, 0.0
            self.passed += 1
            return True, self.delay if self.mode == "slow" else 0.0


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path == "/chaos":
            self._json(200, self.server.faults.status())
        else:
            self._json(404, {"error": {"message": "not found"}})

    def do_POST(self):  # noqa: N802
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.path == "/chaos":
            try:
                self._json(200, self.server.faults.set(**json.loads(body)))
            except (TypeError, ValueError) as exc:
                self._json(400, {"error": {"message": str(exc)}})
            return
        allowed, delay = self.server.faults.admit()
        if not allowed:
            self._json(503, {"error": {"message": "The model has left the building"}})
            return
        time.sleep(delay)
        request = urllib.request.Request(
            self.server.upstream + self.path, data=body, headers={"Content-Type": "application/json"}
        )
        try:
            with _opener.open(request, timeout=60) as response:
                self._send(response.status, response.headers.get("Content-Type", ""), response.read())
        except (urllib.error.URLError, OSError) as exc:
            self._json(502, {"error": {"message": f"upstream model unreachable: {exc}"}})

    def _json(self, status: int, data: dict) -> None:
        self._send(status, "application/json", json.dumps(data).encode())

    def _send(self, status: int, content_type: str, payload: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *_args):
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 256

    def __init__(self, port: int, upstream: str):
        super().__init__(("127.0.0.1", port), _Handler)
        self.upstream = upstream.rstrip("/")
        self.faults = Faults()


def serve(upstream: str, port: int = 0) -> Server:
    """Start the proxy in the background. Port 0 picks a free one."""
    server = Server(port, upstream)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fault proxy for the AI model")
    parser.add_argument("--port", type=int, default=9000)
    parser.add_argument("--upstream", default="http://127.0.0.1:9100")
    args = parser.parse_args()
    print(f"Fault proxy on http://127.0.0.1:{args.port}, upstream {args.upstream}", flush=True)
    Server(args.port, args.upstream).serve_forever()
