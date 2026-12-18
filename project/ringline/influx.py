"""
InfluxDB 2.x writer (standard library only).

Sends one 'ring_line' point per second with temperature, machine state,
counters and OEE, plus one 'ring_reject' point for every rejected item
(station + reason), so Grafana can show why products were rejected.
"""

from __future__ import annotations

import os
import time
import urllib.error
import urllib.request

INFLUX_URL = os.environ.get("INFLUX_URL", "http://localhost:8086")
INFLUX_ORG = os.environ.get("INFLUX_ORG", "srh")
INFLUX_BUCKET = os.environ.get("INFLUX_BUCKET", "ringline")
# Token for the local Docker demo in docker-compose.yml. Override with INFLUX_TOKEN.
INFLUX_TOKEN = os.environ.get("INFLUX_TOKEN", "ringline-local-dev-token")


def _tag(value: str) -> str:
    return str(value).replace("\\", "\\\\").replace(" ", "\\ ").replace(",", "\\,").replace("=", "\\=")


def _str(value: str) -> str:
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def status_point(snap: dict, ts_ns: int) -> str:
    c, k = snap["counters"], snap["kpis"]
    fields = [
        f"temperature={snap['temperature']}",
        f"state_code={snap['state_code']}i",
        f"state={_str(snap['state'])}",
        f"fault={_str(snap['fault'] or '')}",
        f"parts_made={c['parts_made']}i",
        f"parts_rejected={c['parts_rejected']}i",
        f"rings_built={c['rings_built']}i",
        f"rings_rejected={c['rings_rejected']}i",
        f"packed={c['packed']}i",
        f"availability={k['availability']}",
        f"performance={k['performance']}",
        f"quality={k['quality']}",
        f"oee={k['oee']}",
    ]
    for name, lane in snap["lanes"].items():
        fields.append(f"buffer_{name}={lane['buffer']}i")
    return f"ring_line,line=L01 {','.join(fields)} {ts_ns}"


def reject_point(r, ts_ns: int) -> str:
    return (f"ring_reject,line=L01,station={_tag(r.station)} "
            f"item_id={_str(r.item_id)},reason={_str(r.reason)},count=1i {ts_ns}")


class InfluxWriter:
    """Writes points; if InfluxDB is not reachable it warns once and keeps retrying."""

    def __init__(self, log=print):
        self.log = log
        self.ok = None          # None = not tried yet
        self.next_try = 0.0
        self.sent = 0

    def write(self, lines: list[str]) -> bool:
        if not lines or time.time() < self.next_try:
            return False
        url = f"{INFLUX_URL}/api/v2/write?org={INFLUX_ORG}&bucket={INFLUX_BUCKET}&precision=ns"
        req = urllib.request.Request(url, data="\n".join(lines).encode(), method="POST", headers={
            "Authorization": f"Token {INFLUX_TOKEN}",
            "Content-Type": "text/plain; charset=utf-8",
        })
        try:
            with urllib.request.urlopen(req, timeout=3):
                pass
            if self.ok is not True:
                self.log(f"InfluxDB connected at {INFLUX_URL} (bucket '{INFLUX_BUCKET}')")
            self.ok = True
            self.sent += len(lines)
            return True
        except (urllib.error.URLError, OSError) as e:
            if self.ok is not False:
                self.log(f"InfluxDB not reachable at {INFLUX_URL} ({e}). "
                         "The line keeps running; retrying every 10 s.")
            self.ok = False
            self.next_try = time.time() + 10
            return False
