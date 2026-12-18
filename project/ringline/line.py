"""
Gold ring production line - backend logic.

Product: 18k gold solitaire ring, packed in a ring box.
Four components, each made on its own lane:

    band  -> the ring itself (cast gold)
    head  -> four-prong setting soldered onto the band
    stone -> gemstone set into the head
    box   -> velvet ring box used at packaging

Flow:
    lane (make part) -> QC gate -> buffer (5 places)
    band + head + stone -> ASSEMBLY (solder head, set stone)
    -> INSPECTION (loupe + stone hold test) -> PACKAGING (ring + box)

Every rejected part or ring is logged with its ID, the station that
rejected it and the reason.
"""

from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field

# ---------------------------------------------------------------- #
# Configuration
# ---------------------------------------------------------------- #
CYCLE_TIME = 1.0        # s to make one part on a lane (max 1 part/s)
TRAVEL_TIME = 2.0       # s on the conveyor from lane to QC gate
MAX_ON_CONVEYOR = 3     # parts that fit on a lane conveyor
BUFFER_SIZE = 5         # places in each buffer
ASSEMBLY_TIME = 2.0     # s to solder head + set stone (bottleneck)
INSPECTION_TIME = 1.0   # s per ring
PACKAGING_TIME = 1.0    # s per ring
QC_DETECTION = 0.95     # QC gates catch 95 % of defective parts
STONE_HOLD_FAIL = 0.02  # chance a good ring fails the stone hold test
FURNACE_SETPOINT = 1080.0  # degC, gold casting temperature
FURNACE_MAX = 1150.0       # degC, above this the line faults

COMPONENTS = {
    "band":  {"label": "Band",  "prefix": "B", "defect_rate": 0.05,
              "defects": ["porosity in casting", "wrong ring size"]},
    "head":  {"label": "Head",  "prefix": "H", "defect_rate": 0.07,
              "defects": ["bent prong", "missing prong"]},
    "stone": {"label": "Stone", "prefix": "S", "defect_rate": 0.10,
              "defects": ["chipped stone", "wrong stone diameter"]},
    "box":   {"label": "Box",   "prefix": "X", "defect_rate": 0.04,
              "defects": ["damaged box", "wrong size label"]},
}
RING_PARTS = ("band", "head", "stone")

FAULTS = [
    "Furnace over-temperature",
    "Head lane jam",
    "Stone feeder empty",
    "Assembly robot emergency stop",
]


class State:
    IDLE = "IDLE"
    RUNNING = "RUNNING"
    STOPPED = "STOPPED"
    FAULT = "FAULT"
    COMPLETE = "COMPLETE"

    CODES = {"IDLE": 0, "RUNNING": 1, "STOPPED": 2, "FAULT": 3, "COMPLETE": 4}


# ---------------------------------------------------------------- #
# Data classes
# ---------------------------------------------------------------- #
@dataclass
class Part:
    id: str
    kind: str
    defect: str | None = None   # None = good part


@dataclass
class Ring:
    id: str
    parts: dict                 # kind -> Part
    timer: float = 0.0


@dataclass
class Reject:
    time: float
    item_id: str
    station: str
    reason: str


# ---------------------------------------------------------------- #
# Lane: makes one component and checks it at a QC gate
# ---------------------------------------------------------------- #
class Lane:
    def __init__(self, line: "ProductionLine", kind: str, defect_rate: float):
        self.line = line
        self.kind = kind
        self.label = COMPONENTS[kind]["label"]
        self.prefix = COMPONENTS[kind]["prefix"]
        self.defect_rate = defect_rate
        self.timer = 0.0
        self.conveyor: deque = deque()   # (arrival_time, Part)
        self.buffer: deque = deque()
        self.made = 0
        self.qc_rejected = 0
        self.blocked = False
        self.blocked_for = 0.0
        self.warned = False

    def make_part(self) -> Part:
        self.made += 1
        part = Part(f"{self.prefix}-{self.made:04d}", self.kind)
        if self.line.rng.random() < self.defect_rate:
            part.defect = self.line.rng.choice(COMPONENTS[self.kind]["defects"])
        return part

    def step(self, dt: float) -> None:
        now = self.line.time
        # make a new part when the cycle is done and the conveyor has room
        self.timer = min(self.timer + dt, CYCLE_TIME)
        if self.timer >= CYCLE_TIME and len(self.conveyor) < MAX_ON_CONVEYOR:
            self.timer = 0.0
            self.conveyor.append((now + TRAVEL_TIME, self.make_part()))

        # QC gate at the end of the conveyor
        self.blocked = False
        moved = False
        while self.conveyor and self.conveyor[0][0] <= now:
            part = self.conveyor[0][1]
            if part.defect and self.line.rng.random() < QC_DETECTION:
                self.conveyor.popleft()
                self.qc_rejected += 1
                self.line.reject(part.id, f"QC {self.label}", part.defect)
                moved = True
            elif len(self.buffer) < BUFFER_SIZE:
                self.conveyor.popleft()
                self.buffer.append(part)   # may carry a defect QC missed
                moved = True
            else:
                self.blocked = True
                break

        # warn only if nothing has moved through the gate for 6 s
        # (waiting a moment for the 2 s assembly is normal)
        self.blocked_for = 0.0 if (moved or not self.blocked) else self.blocked_for + dt
        if self.blocked_for >= 6 and not self.warned:
            starved = [l.label for l in self.line.lanes.values()
                       if l.kind in RING_PARTS and not l.buffer]
            why = f": assembly waiting for {', '.join(starved)}" if starved else ""
            self.line.log(f"{self.label} lane blocked, buffer full{why}", "warn")
            self.warned = True
        if not self.blocked:
            self.warned = False


# ---------------------------------------------------------------- #
# Production line
# ---------------------------------------------------------------- #
class ProductionLine:
    def __init__(self, target: int = 30, defect_rates: dict | None = None,
                 fault_rate: float = 0.0, seed: int | None = None):
        self.rng = random.Random(seed)
        self.settings = {"target": target, "fault_rate": fault_rate,
                         "defect_rates": {k: c["defect_rate"] for k, c in COMPONENTS.items()}}
        if defect_rates:
            self.settings["defect_rates"].update(defect_rates)
        self.reset()

    # ---------- setup ----------
    def reset(self, target: int | None = None, defect_rates: dict | None = None,
              fault_rate: float | None = None) -> None:
        if target is not None:
            self.settings["target"] = max(1, int(target))
        if defect_rates:
            for k, v in defect_rates.items():
                if k in COMPONENTS:
                    self.settings["defect_rates"][k] = min(1.0, max(0.0, float(v)))
        if fault_rate is not None:
            self.settings["fault_rate"] = min(1.0, max(0.0, float(fault_rate)))

        self.state = State.IDLE
        self.fault: str | None = None
        self.time = 0.0
        self.seconds = {s: 0.0 for s in State.CODES}
        self.temperature = 22.0
        self.lanes = {k: Lane(self, k, self.settings["defect_rates"][k]) for k in COMPONENTS}
        self.assembly: Ring | None = None
        self.inspection: deque = deque()
        self.packaging: deque = deque()
        self.rings_built = 0
        self.rings_inspected = 0
        self.rings_rejected = 0
        self.packed = 0
        self.rejects: deque = deque(maxlen=100)
        self.events: deque = deque(maxlen=200)
        self.new_rejects: list = []        # picked up by the database writer
        rates = ", ".join(f"{c['label']} {self.settings['defect_rates'][k]:.0%}"
                          for k, c in COMPONENTS.items())
        self.log(f"Line reset. Target {self.settings['target']} rings. Defect rates: {rates}")

    # ---------- logging ----------
    def log(self, message: str, level: str = "info") -> None:
        self.events.append({"time": round(self.time, 1), "level": level, "message": message})

    def reject(self, item_id: str, station: str, reason: str) -> None:
        r = Reject(round(self.time, 1), item_id, station, reason)
        self.rejects.append(r)
        self.new_rejects.append(r)
        self.log(f"DEFECT {item_id} rejected at {station}: {reason}", "bad")

    # ---------- operator commands ----------
    def start(self) -> tuple[bool, str]:
        if self.state == State.FAULT:
            return False, f"Cannot start: clear the fault first ({self.fault})"
        if self.state == State.COMPLETE:
            return False, "Batch complete. Reset to start a new batch."
        if self.state == State.RUNNING:
            return False, "Line is already running"
        self.state = State.RUNNING
        self.log("Line started")
        return True, "Started"

    def stop(self) -> tuple[bool, str]:
        if self.state != State.RUNNING:
            return False, "Line is not running"
        self.state = State.STOPPED
        self.log("Line stopped by operator", "warn")
        return True, "Stopped"

    def trigger_fault(self, name: str | None = None) -> tuple[bool, str]:
        if self.state in (State.FAULT, State.COMPLETE):
            return False, f"Cannot add a fault in state {self.state}"
        self.fault = name or self.rng.choice(FAULTS)
        self.state = State.FAULT
        self.log(f"FAULT: {self.fault}. Line halted.", "bad")
        return True, self.fault

    def clear_fault(self) -> tuple[bool, str]:
        if self.state != State.FAULT:
            return False, "No active fault"
        self.log(f"Fault cleared: {self.fault}. Press Start to resume.")
        self.fault = None
        self.state = State.STOPPED
        return True, "Fault cleared"

    # ---------- simulation ----------
    def step(self, dt: float) -> None:
        """Advance the line by dt seconds."""
        self.time += dt
        self.seconds[self.state] += dt
        running = self.state == State.RUNNING

        # furnace heats while running, cools otherwise
        goal = FURNACE_SETPOINT if running else 22.0
        rate = 0.35 if running else 0.05
        self.temperature += (goal - self.temperature) * min(1.0, rate * dt)
        if running:
            self.temperature += self.rng.uniform(-1.5, 1.5) * dt

        if not running:
            return

        # random machine faults (fault_rate = chance per second)
        if self.rng.random() < self.settings["fault_rate"] * dt:
            if self.rng.random() < 0.3:
                self.temperature = FURNACE_MAX + self.rng.uniform(5, 20)
                self.trigger_fault("Furnace over-temperature")
            else:
                self.trigger_fault()
            return
        if self.temperature > FURNACE_MAX:
            self.trigger_fault("Furnace over-temperature")
            return

        for lane in self.lanes.values():
            lane.step(dt)
        self._assembly(dt)
        self._inspection(dt)
        self._packaging(dt)

    def _assembly(self, dt: float) -> None:
        if self.assembly is None:
            if all(self.lanes[k].buffer for k in RING_PARTS):
                parts = {k: self.lanes[k].buffer.popleft() for k in RING_PARTS}
                self.rings_built += 1
                self.assembly = Ring(f"R-{self.rings_built:04d}", parts)
            return
        self.assembly.timer += dt
        if self.assembly.timer >= ASSEMBLY_TIME:
            self.assembly.timer = 0.0
            self.inspection.append(self.assembly)
            self.assembly = None

    def _inspection(self, dt: float) -> None:
        if not self.inspection:
            return
        ring = self.inspection[0]
        ring.timer += dt
        if ring.timer < INSPECTION_TIME:
            return
        self.inspection.popleft()
        ring.timer = 0.0
        self.rings_inspected += 1
        missed = [p for p in ring.parts.values() if p.defect]
        if missed:
            p = missed[0]
            reason = f"{p.defect} on {COMPONENTS[p.kind]['label'].lower()} {p.id} (missed by QC)"
        elif self.rng.random() < STONE_HOLD_FAIL:
            reason = "stone hold test failed (loose stone)"
        else:
            reason = None
        if reason:
            self.rings_rejected += 1
            self.reject(ring.id, "Inspection", reason)
        else:
            self.packaging.append(ring)

    def _packaging(self, dt: float) -> None:
        if not self.packaging:
            return
        box_lane = self.lanes["box"]
        ring = self.packaging[0]
        if "box" not in ring.parts:
            if not box_lane.buffer:
                return                      # waiting for a box
            box = box_lane.buffer.popleft()
            if box.defect:                  # QC missed it, the packer sees it
                self.reject(box.id, "Packaging", f"{box.defect} (box replaced)")
                return
            ring.parts["box"] = box
        ring.timer += dt
        if ring.timer < PACKAGING_TIME:
            return
        self.packaging.popleft()
        self.packed += 1
        if self.packed % 10 == 0 and self.packed < self.settings["target"]:
            self.log(f"{self.packed} rings packed", "ok")
        if self.packed >= self.settings["target"]:
            self.state = State.COMPLETE
            self.log(f"Batch complete: {self.packed} good rings packed", "ok")

    # ---------- KPIs ----------
    def kpis(self) -> dict:
        run, fault = self.seconds[State.RUNNING], self.seconds[State.FAULT]
        planned = run + fault
        availability = run / planned if planned else 0.0
        ideal = run / ASSEMBLY_TIME
        performance = min(1.0, self.rings_built / ideal) if ideal >= 1 else 0.0
        good = self.rings_inspected - self.rings_rejected
        quality = good / self.rings_inspected if self.rings_inspected else 0.0
        return {"availability": availability, "performance": performance,
                "quality": quality, "oee": availability * performance * quality}

    def snapshot(self) -> dict:
        """Everything the HMI and the database need, as plain data."""
        lanes = {}
        for k, l in self.lanes.items():
            lanes[k] = {"label": l.label, "made": l.made, "qc_rejected": l.qc_rejected,
                        "buffer": len(l.buffer), "on_conveyor": len(l.conveyor),
                        # short waits for the 2 s assembly are normal; only report real blockages
                        "blocked": l.blocked_for >= 6, "defect_rate": l.defect_rate}
        parts_made = sum(l.made for l in self.lanes.values())
        parts_rejected = sum(l.qc_rejected for l in self.lanes.values())
        box_rejects = sum(1 for r in self.rejects if r.station == "Packaging")
        return {
            "state": self.state,
            "state_code": State.CODES[self.state],
            "fault": self.fault,
            "time": round(self.time, 1),
            "temperature": round(self.temperature, 1),
            "target": self.settings["target"],
            "settings": self.settings,
            "lanes": lanes,
            "assembly": {"busy": self.assembly is not None,
                         "ring": self.assembly.id if self.assembly else None,
                         "progress": (self.assembly.timer / ASSEMBLY_TIME) if self.assembly else 0},
            "inspection_queue": len(self.inspection),
            "packaging_queue": len(self.packaging),
            "counters": {"parts_made": parts_made, "parts_rejected": parts_rejected + box_rejects,
                         "rings_built": self.rings_built, "rings_inspected": self.rings_inspected,
                         "rings_rejected": self.rings_rejected, "packed": self.packed},
            "kpis": {k: round(v, 4) for k, v in self.kpis().items()},
            "seconds": {k: round(v, 1) for k, v in self.seconds.items()},
            "rejects": [r.__dict__ for r in list(self.rejects)[-15:]][::-1],
            "events": list(self.events)[-40:][::-1],
        }
