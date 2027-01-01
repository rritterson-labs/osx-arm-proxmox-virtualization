import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from qualification.protocol import Boot, Fault
from qualification.run import Console, child, validate, validate_run


def line(key, value):
    return f"@{key}={value:016x}".encode()


class Contract(unittest.TestCase):
    def setUp(self):
        self.boot = Boot("el2", 42)
        self.events = [("ready", 0x103), ("nonce", 42), ("el", 2), ("roundtrip", 81), ("done", 42)]

    def feed(self, events):
        for key, value in events:
            self.boot.line(line(key, value))

    def test_success(self):
        self.feed(self.events)
        self.assertEqual(self.boot.result("el2", 2, 3, 1)["roundtrip"], 81)

    def test_schema(self):
        with self.assertRaisesRegex(Fault, "schema"):
            self.feed([("ready", 2)])

    def test_stale(self):
        with self.assertRaisesRegex(Fault, "stale_boot"):
            self.feed([("ready", 0x103), ("nonce", 41)])

    def test_missing(self):
        self.feed(self.events[:-1])
        with self.assertRaisesRegex(Fault, "incomplete"):
            self.boot.result("el2", 2, 3, 1)

    def test_conflict(self):
        self.feed(self.events)
        with self.assertRaisesRegex(Fault, "incompatible_exception_level"):
            self.boot.result("el2", 1, 3, 1)

    def test_bad_return(self):
        self.events[3] = ("roundtrip", 0)
        self.feed(self.events)
        with self.assertRaisesRegex(Fault, "transition"):
            self.boot.result("el2", 2, 3, 1)

    def test_duplicate(self):
        self.feed(self.events)
        with self.assertRaisesRegex(Fault, "event_order"):
            self.feed(self.events[-1:])

    def test_panic_after_done(self):
        self.feed(self.events)
        with self.assertRaisesRegex(Fault, "guest_failure"):
            self.boot.line(b"kernel panic")

    def test_truncation(self):
        with self.assertRaisesRegex(Fault, "invalid_record"):
            self.boot.line(b"@ready=01")

    def test_empty(self):
        with self.assertRaisesRegex(Fault, "empty_or_unknown"):
            validate(dict(schema=1, runs=[]))

    @patch("qualification.run.fingerprints", return_value={"probe.bin": "other"})
    def test_image_mismatch(self, _):
        with self.assertRaisesRegex(Fault, "image_changed"):
            validate(dict(schema=1, runs=[{}], images={"probe.bin": "old"}))

    def test_hung_child(self):
        with tempfile.TemporaryDirectory() as work:
            with self.assertRaisesRegex(Fault, "timeout"):
                with child([sys.executable, "-c",
                            "import time,signal;signal.signal(signal.SIGTERM,signal.SIG_IGN);"
                            "print('waiting',flush=True);time.sleep(60)"], Path(work)) as proc:
                    stream = Console(proc)
                    self.assertEqual(stream.line(time.monotonic()+5), b"waiting")
                    stream.line(time.monotonic()+0.1)
            self.assertIsNotNone(proc.returncode)
            with self.assertRaises(ChildProcessError):
                os.waitpid(proc.pid, os.WNOHANG)

    def test_early_exit(self):
        with child([sys.executable, "-c", "pass"], Path.cwd()) as proc:
            with self.assertRaisesRegex(Fault, "early_exit"):
                Console(proc).challenge("el2", 2, 3, 1, 0, {})


class Evidence(unittest.TestCase):
    def setUp(self):
        self.case = ("smp", 1, 2, 4, 1)
        self.run_data = dict(fixture="smp", el=1, gic=2, cpus=4, cold=1,
                             status="passed", acceleration="tcg", network="none",
                             block="none", reset="guest", shutdown="guest", boots=[
                                 dict(last="done", entry_el=1, challenge=f"{n:016x}",
                                      observed=dict(el=1, secondaries=14, ticks=10000, irq=27))
                                 for n in (42, 43)])

    def test_complete(self):
        validate_run(self.run_data, self.case, set())

    def test_every_secondary_required_on_both_boots(self):
        for index in (0, 1):
            values = self.run_data["boots"][index]["observed"]
            for mask in (0, 6, 10, 12, 15):
                with self.subTest(index=index, mask=mask):
                    values["secondaries"] = mask
                    with self.assertRaisesRegex(Fault, "secondary_start"):
                        validate_run(self.run_data, self.case, set())
            values["secondaries"] = 14

    def test_status_alone(self):
        del self.run_data["boots"][0]["observed"]
        with self.assertRaisesRegex(Fault, "missing_observation"):
            validate_run(self.run_data, self.case, set())

    def test_reset_origin(self):
        self.run_data["reset"] = "supervisor"
        with self.assertRaisesRegex(Fault, "lifecycle"):
            validate_run(self.run_data, self.case, set())

    def test_wrong_el(self):
        self.run_data["boots"][1]["observed"]["el"] = 2
        with self.assertRaisesRegex(Fault, "incompatible_exception_level"):
            validate_run(self.run_data, self.case, set())

    def test_replay(self):
        with self.assertRaisesRegex(Fault, "duplicate_challenge"):
            validate_run(self.run_data, self.case, {"000000000000002a"})
