"""A tiny fake CloudDesk API for trying the agent without the real backend.

Run it:   python mock_server.py            (listens on http://127.0.0.1:8765)
Then:     CLOUDDESK_API_URL=http://127.0.0.1:8765 CLOUDDESK_AGENT_KEY=cd_agent_test \
          python -m clouddesk_agent

It checks the Bearer key, validates the payload shape, ignores repeated batch_ids
(like the real API will), and can simulate outages with --fail-first N.
Uses only the Python standard library.
"""

from __future__ import annotations

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

METRIC_FIELDS = {"recorded_at", "cpu_percent", "memory_percent", "disk_percent", "load_1m",
                 "net_in_bytes_per_sec", "net_out_bytes_per_sec"}


class MockState:
    def __init__(self, valid_key: str = "cd_agent_test", fail_first: int = 0):
        self.valid_key = valid_key
        self.fail_first = fail_first  # answer this many requests with 503 first
        self.requests = 0
        self.batches: dict[str, list[dict]] = {}  # batch_id -> points (dedup by id)
        self.heartbeats: list[dict] = []
        self.lock = threading.Lock()


def make_handler(state: MockState):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep test output quiet
            pass

        def _reply(self, status: int, body: dict, headers: dict | None = None):
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def _error(self, status: int, code: str, message: str):
            self._reply(status, {"error": {"code": code, "message": message}})

        def do_POST(self):
            with state.lock:
                state.requests += 1
                if state.requests <= state.fail_first:
                    return self._error(503, "unavailable", "simulated outage")
            if self.headers.get("Authorization") != f"Bearer {state.valid_key}":
                return self._error(401, "unauthorized", "invalid agent key")
            length = int(self.headers.get("Content-Length", 0))
            if length > 64 * 1024:
                return self._error(413, "too_large", "body over 64 KB")
            try:
                body = json.loads(self.rfile.read(length))
            except ValueError:
                return self._error(400, "bad_json", "body is not JSON")

            if self.path == "/api/v1/ingest/metrics":
                points = body.get("points")
                if not isinstance(points, list) or not 1 <= len(points) <= 100 \
                        or not body.get("batch_id") \
                        or any(set(p) != METRIC_FIELDS for p in points):
                    return self._error(422, "validation_error", "bad metrics payload")
                with state.lock:
                    state.batches.setdefault(body["batch_id"], points)
                return self._reply(202, {"accepted": len(points)})
            if self.path == "/api/v1/ingest/heartbeat":
                if not {"hostname", "os", "agent_version"} <= set(body):
                    return self._error(422, "validation_error", "bad heartbeat payload")
                with state.lock:
                    state.heartbeats.append(body)
                return self._reply(202, {"accepted": 1})
            return self._error(404, "not_found", "no such endpoint")

    return Handler


def start_mock_server(state: MockState, port: int = 0) -> ThreadingHTTPServer:
    """Start in a background thread; port 0 picks a free port (see server.server_port)."""
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(state))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--key", default="cd_agent_test")
    parser.add_argument("--fail-first", type=int, default=0)
    args = parser.parse_args()
    st = MockState(args.key, args.fail_first)
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(st))
    print(f"mock CloudDesk API on http://127.0.0.1:{args.port} (key {args.key})")

    original = srv.finish_request
    def finish_and_report(request, addr):
        original(request, addr)
        with st.lock:
            print(f"requests={st.requests} batches={len(st.batches)} "
                  f"points={sum(map(len, st.batches.values()))} heartbeats={len(st.heartbeats)}",
                  flush=True)
    srv.finish_request = finish_and_report
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
