import unittest
from unittest.mock import Mock, patch

from qualification.benchmark import guest, observe
from qualification.protocol import Fault


class Benchmark(unittest.TestCase):
    def test_separate_phases(self):
        console = Mock()
        console.line.side_effect = [b"init", b"BENCH:BUILD", b"BENCH:TEST", b"BENCH:PACK", b"BENCH:PASS"]
        with patch("qualification.benchmark.time.monotonic", side_effect=[5, 25, 26, 30]):
            self.assertEqual(observe(console, 0), dict(boot=5, build=20, test=1, round_trip=4, work=25))

    def test_no_partial_timings(self):
        for marker in [None, b"BENCH:FAIL", b"BENCH:PASS", b"BENCH:PACK", b"BENCH:BUILD"]:
            console = Mock()
            console.line.side_effect = [b"BENCH:BUILD", marker]
            with self.assertRaises(Fault):
                observe(console, 0)
        with self.assertRaises(Fault):
            guest("custom")
