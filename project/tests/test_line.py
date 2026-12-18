"""Unit tests for the gold ring production line.  Run: python -m unittest discover -s tests"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ringline.line import ProductionLine, State  # noqa: E402

ZERO = {"band": 0, "head": 0, "stone": 0, "box": 0}


def run(line, seconds, dt=0.1):
    for _ in range(int(seconds / dt)):
        line.step(dt)


class TestStateMachine(unittest.TestCase):
    def test_starts_idle_and_runs(self):
        line = ProductionLine(seed=1)
        self.assertEqual(line.state, State.IDLE)
        ok, _ = line.start()
        self.assertTrue(ok)
        self.assertEqual(line.state, State.RUNNING)

    def test_stop(self):
        line = ProductionLine(seed=1)
        line.start()
        line.stop()
        self.assertEqual(line.state, State.STOPPED)
        made = line.snapshot()["counters"]["parts_made"]
        run(line, 10)
        self.assertEqual(line.snapshot()["counters"]["parts_made"], made, "no production while stopped")

    def test_fault_blocks_start_until_cleared(self):
        line = ProductionLine(seed=1)
        line.start()
        line.trigger_fault("Head lane jam")
        self.assertEqual(line.state, State.FAULT)
        self.assertEqual(line.fault, "Head lane jam")
        ok, msg = line.start()
        self.assertFalse(ok)
        self.assertIn("clear the fault", msg)
        line.clear_fault()
        self.assertEqual(line.state, State.STOPPED)
        self.assertTrue(line.start()[0])

    def test_reset_clears_counters(self):
        line = ProductionLine(seed=1)
        line.start()
        run(line, 20)
        line.reset(target=5)
        snap = line.snapshot()
        self.assertEqual(snap["state"], State.IDLE)
        self.assertEqual(snap["counters"]["packed"], 0)
        self.assertEqual(snap["target"], 5)


class TestProduction(unittest.TestCase):
    def test_perfect_parts_all_rings_pass(self):
        line = ProductionLine(target=10, defect_rates=ZERO, seed=2)
        line.rng.random = lambda: 0.5   # no random stone-hold failures
        line.start()
        run(line, 60)
        c = line.snapshot()["counters"]
        self.assertEqual(line.state, State.COMPLETE)
        self.assertEqual(c["packed"], 10)
        self.assertEqual(c["rings_rejected"], 0)

    def test_batch_completes_at_target(self):
        line = ProductionLine(target=15, seed=3)
        line.start()
        run(line, 200)
        self.assertEqual(line.state, State.COMPLETE)
        self.assertEqual(line.packed, 15)

    def test_assembly_is_the_bottleneck(self):
        line = ProductionLine(target=1000, defect_rates=ZERO, seed=4)
        line.start()
        run(line, 100)
        # about one ring every 2 s after the first parts arrive
        self.assertGreaterEqual(line.rings_built, 45)
        self.assertLessEqual(line.rings_built, 50)


class TestDefects(unittest.TestCase):
    def test_every_reject_has_id_station_and_reason(self):
        line = ProductionLine(target=40, seed=5)
        line.start()
        run(line, 150)
        self.assertTrue(line.rejects, "expected some rejects with default defect rates")
        for r in line.rejects:
            self.assertTrue(r.item_id)
            self.assertTrue(r.station)
            self.assertTrue(r.reason)

    def test_all_stones_bad_blocks_other_lanes(self):
        line = ProductionLine(defect_rates={**ZERO, "stone": 1.0}, seed=6)
        line.start()
        run(line, 60)
        snap = line.snapshot()
        self.assertEqual(snap["lanes"]["band"]["buffer"], 5)
        self.assertEqual(snap["lanes"]["head"]["buffer"], 5)
        self.assertTrue(snap["lanes"]["band"]["blocked"])
        stone_rejects = [r for r in line.rejects if r.station == "QC Stone"]
        self.assertTrue(stone_rejects)
        self.assertIn(stone_rejects[0].reason, ["chipped stone", "wrong stone diameter"])

    def test_no_blocked_warning_in_normal_running(self):
        line = ProductionLine(target=500, seed=11)
        line.start()
        run(line, 300)
        self.assertFalse([e for e in line.events if "blocked" in e["message"]])

    def test_missed_defect_is_caught_at_inspection(self):
        line = ProductionLine(defect_rates={**ZERO, "head": 1.0}, seed=7)
        import ringline.line as L
        old = L.QC_DETECTION
        L.QC_DETECTION = 0.0             # QC misses everything
        try:
            line.start()
            run(line, 30)
        finally:
            L.QC_DETECTION = old
        insp = [r for r in line.rejects if r.station == "Inspection"]
        self.assertTrue(insp)
        self.assertIn("missed by QC", insp[0].reason)
        self.assertEqual(line.packed, 0)

    def test_furnace_overtemperature_faults(self):
        line = ProductionLine(seed=8)
        line.start()
        run(line, 5)
        line.temperature = 1200
        line.step(0.1)
        self.assertEqual(line.state, State.FAULT)
        self.assertEqual(line.fault, "Furnace over-temperature")


class TestKpis(unittest.TestCase):
    def test_kpis_between_0_and_1(self):
        line = ProductionLine(seed=9)
        line.start()
        run(line, 40)
        line.trigger_fault()
        run(line, 10)
        k = line.kpis()
        for name, v in k.items():
            self.assertGreaterEqual(v, 0, name)
            self.assertLessEqual(v, 1, name)
        self.assertLess(k["availability"], 1.0, "fault time lowers availability")


if __name__ == "__main__":
    unittest.main()
