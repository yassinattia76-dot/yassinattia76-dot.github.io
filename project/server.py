"""
Gold ring production line - backend server.

Runs the Python simulation in a background thread, serves the HMI web page
and a small JSON API, and sends data to InfluxDB once per second.

    python server.py                 # open http://127.0.0.1:8000
    python server.py --no-influx     # run without a database
    python server.py --speed 4       # simulate 4x faster than real time

API
    GET  /api/state                  full line state (JSON)
    POST /api/start | /api/stop | /api/fault | /api/clear
    POST /api/reset   {"target": 30, "defect_rates": {"stone": 0.1}, "fault_rate": 0.0}
    POST /api/speed   {"speed": 2}
"""

from __future__ import annotations

import argparse
import json
import os
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from ringline.influx import InfluxWriter, reject_point, status_point
from ringline.line import ProductionLine

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "static")

line = ProductionLine()
lock = threading.Lock()
speed = {"value": 1.0}
influx_enabled = {"value": True}


def console(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def simulation_loop() -> None:
    """Advance the line every 100 ms of real time."""
    last = time.time()
    while True:
        time.sleep(0.1)
        now = time.time()
        dt = min(now - last, 0.5) * speed["value"]
        last = now
        with lock:
            # small sub-steps keep the simulation accurate at high speed
            n = max(1, int(dt / 0.1 + 0.5))
            for _ in range(n):
                line.step(dt / n)


def database_loop(writer: InfluxWriter) -> None:
    """Send the line status (and any new rejects) to InfluxDB every second."""
    while True:
        time.sleep(1.0)
        with lock:
            snap = line.snapshot()
            rejects, line.new_rejects = line.new_rejects, []
        if not influx_enabled["value"]:
            continue
        ts = time.time_ns()
        points = [status_point(snap, ts)]
        points += [reject_point(r, ts + i + 1) for i, r in enumerate(rejects)]
        writer.write(points)
        snap_db = "connected" if writer.ok else "offline"
        with lock:
            line.db_status = snap_db


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=STATIC, **kwargs)

    def log_message(self, fmt, *args):   # keep the console readable
        pass

    def _json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api/state"):
            with lock:
                snap = line.snapshot()
                snap["speed"] = speed["value"]
                snap["database"] = getattr(line, "db_status", "offline") if influx_enabled["value"] else "disabled"
            return self._json(snap)
        if self.path == "/":
            self.path = "/hmi.html"
        return super().do_GET()

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self._json({"ok": False, "message": "Invalid JSON"}, 400)

        cmd = self.path.rstrip("/").split("/")[-1]
        with lock:
            if cmd == "start":
                ok, msg = line.start()
            elif cmd == "stop":
                ok, msg = line.stop()
            elif cmd == "fault":
                ok, msg = line.trigger_fault(body.get("name"))
            elif cmd == "clear":
                ok, msg = line.clear_fault()
            elif cmd == "reset":
                try:
                    rates = {k: float(v) for k, v in (body.get("defect_rates") or {}).items()}
                    line.reset(target=body.get("target"), defect_rates=rates,
                               fault_rate=body.get("fault_rate"))
                    ok, msg = True, "Reset"
                except (TypeError, ValueError):
                    ok, msg = False, "Invalid reset settings"
            elif cmd == "speed":
                try:
                    speed["value"] = min(10.0, max(0.5, float(body.get("speed", 1))))
                    ok, msg = True, f"Speed {speed['value']}x"
                except (TypeError, ValueError):
                    ok, msg = False, "Invalid speed"
            else:
                return self._json({"ok": False, "message": f"Unknown command '{cmd}'"}, 404)
        console(f"{cmd.upper():6} -> {msg}")
        return self._json({"ok": ok, "message": msg}, 200 if ok else 409)


def main():
    parser = argparse.ArgumentParser(description="Gold ring production line backend")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--speed", type=float, default=1.0, help="simulation speed (0.5-10)")
    parser.add_argument("--no-influx", action="store_true", help="do not send data to InfluxDB")
    args = parser.parse_args()

    speed["value"] = min(10.0, max(0.5, args.speed))
    influx_enabled["value"] = not args.no_influx

    threading.Thread(target=simulation_loop, daemon=True).start()
    threading.Thread(target=database_loop, args=(InfluxWriter(console),), daemon=True).start()

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    console(f"Gold ring line HMI: http://127.0.0.1:{args.port}  (Ctrl+C to quit)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        console("Shutting down")


if __name__ == "__main__":
    main()
