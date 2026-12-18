"""
Gold ring production line monitor.

Simulates the line once per second and writes one measurement per sample
to InfluxDB 2.x. Grafana reads the data with Flux (see ring-line-dashboard.json).

Usage:
    python ring_line_monitor.py --dry-run          # print samples, no database
    python ring_line_monitor.py                    # write to InfluxDB (docker compose up first)

Only the Python standard library is used.
"""

import argparse
import os
import random
import time
import urllib.request

INFLUX_URL = os.environ.get("INFLUX_URL", "http://localhost:8086")
INFLUX_ORG = os.environ.get("INFLUX_ORG", "srh")
INFLUX_BUCKET = os.environ.get("INFLUX_BUCKET", "ringline")
INFLUX_TOKEN = os.environ.get("INFLUX_TOKEN", "ringline-local-dev-token")  # local Docker demo only

STATES = {"running": 1, "stopped": 2, "fault": 3}


class Lane:
    """One part lane (band, head or stone) with a QC gate and a 5-place buffer."""

    def __init__(self, name, defect_rate):
        self.name = name
        self.defect_rate = defect_rate
        self.buffer = []
        self.made = 0
        self.rejected = 0

    def tick(self):
        if len(self.buffer) >= 5:
            return  # blocked: buffer full
        self.made += 1
        defect = random.random() < self.defect_rate
        if defect and random.random() < 0.95:
            self.rejected += 1          # caught at the QC gate
        else:
            self.buffer.append(defect)  # a missed defect travels on


class RingLine:
    """Three lanes feed assembly (2 s per ring), inspection and packing."""

    def __init__(self):
        self.lanes = [Lane("band", 0.05), Lane("head", 0.07), Lane("stone", 0.10)]
        self.state = "running"
        self.temp = 22.0
        self.asm_timer = 0
        self.built = self.packed = self.ring_rejects = 0
        self.seconds = {s: 0 for s in STATES}
        self.fault_left = 0

    def step(self):
        # random faults and short operator stops make the dashboard interesting
        if self.state == "running" and random.random() < 0.01:
            self.state, self.fault_left = "fault", random.randint(5, 15)
        elif self.state == "running" and random.random() < 0.005:
            self.state, self.fault_left = "stopped", random.randint(3, 8)
        elif self.state != "running":
            self.fault_left -= 1
            if self.fault_left <= 0:
                self.state = "running"
        self.seconds[self.state] += 1

        goal = 1080 if self.state == "running" else 300 if self.state == "fault" else 900
        self.temp += (goal - self.temp) * 0.15 + random.uniform(-2, 2)

        if self.state != "running":
            return
        for lane in self.lanes:
            lane.tick()
        self.asm_timer += 1
        if self.asm_timer >= 2 and all(l.buffer for l in self.lanes):
            self.asm_timer = 0
            parts = [l.buffer.pop(0) for l in self.lanes]
            self.built += 1
            if any(parts) or random.random() < 0.02:
                self.ring_rejects += 1
            else:
                self.packed += 1

    def kpis(self):
        planned = self.seconds["running"] + self.seconds["fault"]
        availability = self.seconds["running"] / planned if planned else 0
        ideal = self.seconds["running"] / 2
        performance = min(1, self.built / ideal) if ideal >= 1 else 0
        quality = self.packed / self.built if self.built else 0
        return availability, performance, quality, availability * performance * quality

    def line_protocol(self):
        a, p, q, oee = self.kpis()
        made = sum(l.made for l in self.lanes)
        rejected = sum(l.rejected for l in self.lanes) + self.ring_rejects
        fields = (
            f'furnace_temp={self.temp:.1f},state_code={STATES[self.state]}i,state="{self.state}",'
            f"parts_made={made}i,rejected={rejected}i,built={self.built}i,packed={self.packed}i,"
            f"availability={a:.4f},performance={p:.4f},quality={q:.4f},oee={oee:.4f}"
        )
        return f"ring_line,line=L01 {fields} {time.time_ns()}"


def write(line):
    url = f"{INFLUX_URL}/api/v2/write?org={INFLUX_ORG}&bucket={INFLUX_BUCKET}&precision=ns"
    req = urllib.request.Request(url, data=line.encode(), method="POST", headers={
        "Authorization": f"Token {INFLUX_TOKEN}",
        "Content-Type": "text/plain; charset=utf-8",
    })
    with urllib.request.urlopen(req, timeout=5) as resp:
        return resp.status


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="print samples instead of writing them")
    parser.add_argument("--samples", type=int, default=0, help="stop after N samples (0 = run forever)")
    parser.add_argument("--fast", action="store_true", help="do not wait 1 s between samples")
    args = parser.parse_args()

    line = RingLine()
    n = 0
    while True:
        line.step()
        sample = line.line_protocol()
        if args.dry_run:
            print(sample)
        else:
            write(sample)
        n += 1
        if args.samples and n >= args.samples:
            break
        if not args.fast:
            time.sleep(1)


if __name__ == "__main__":
    main()
