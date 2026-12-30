from dataclasses import replace
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from qualification.media import (MARKER, PATTERN, SIZE, TARGET, malum_final,
                                 pectin_plan, select, write_base)
from qualification.protocol import Fault
from qualification.storage import check_state


class Contracts(unittest.TestCase):
    def test_profile(self):
        self.assertEqual(select(TARGET), TARGET)
        for kind in ("board-media", "firmware-payload", "unknown"):
            with self.subTest(kind=kind), self.assertRaisesRegex(Fault, "output"):
                select(replace(TARGET, output=kind))

    def test_all_mismatches_reported(self):
        with self.assertRaisesRegex(Fault, "architecture,boot,el,gic,timer_hz,transport,firmware,machine"):
            select(replace(TARGET, architecture="amd64", boot="direct", el=2, gic=3,
                           timer_hz=0, transport="nvme", firmware="none", machine="board"))

    def test_terminal_event(self):
        event = dict(event="final", artifact="virtual-disk", build="c"*40,
                     verification="verified", sha256="a"*64)
        self.assertEqual(malum_final([event], "c"*40, "a"*64)["verification"], "verified")
        for events in ([], [event, event], [event, {"event": "progress"}],
                       [dict(event, verification="skipped")], [dict(event, build="other")],
                       [dict(event, artifact="runtime")], [dict(event, sha256="b"*64)]):
            with self.subTest(events=events), self.assertRaisesRegex(Fault, "final_event"):
                malum_final(events, "c"*40, "a"*64)

    def test_bad_extents(self):
        for plan in ([], [(0, b"")], [(1, MARKER)], [(-512, MARKER)], [(SIZE, MARKER)],
                     [(0, b"x")], [(0, MARKER*2), (512, MARKER)], [(0, MARKER)]*17,
                     [(512, MARKER), (0, MARKER)], [(False, MARKER)]):
            with self.subTest(plan=len(plan)), self.assertRaisesRegex(Fault, "extent"):
                pectin_plan(plan)

    def test_fresh_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = write_base(root, [(SIZE-512, MARKER)])
            self.assertEqual(path.stat().st_size, SIZE)
            self.assertEqual(path.stat().st_mode & 0o777, 0o400)
            with self.assertRaises(FileExistsError):
                write_base(root, [(0, MARKER)])

    def test_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            other = root / "other"
            other.write_bytes(b"preserve")
            (root / "base.raw").symlink_to(other)
            with self.assertRaises(FileExistsError):
                write_base(root, [(0, MARKER)])
            self.assertEqual(other.read_bytes(), b"preserve")

    def test_shared_scratch(self):
        with tempfile.TemporaryDirectory() as d:
            os.chmod(d, 0o755)
            with self.assertRaisesRegex(Fault, "scratch"):
                write_base(Path(d), [(0, MARKER)])

    def test_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            def corrupt(stream):
                os.pwrite(stream, b"x", 1)
            with patch("qualification.media.os.fsync", side_effect=corrupt):
                with self.assertRaisesRegex(Fault, "readback"):
                    write_base(Path(d), [(0, MARKER)])

    def test_clone_state(self):
        for fresh in (True, False):
            values = dict(timer=TARGET.timer_hz, before=PATTERN if fresh else 42, prior=0 if fresh else 42,
                          disk=42, variable=42)
            check_state(values, 42, fresh)
            for key in values:
                with self.subTest(key=key, fresh=fresh), self.assertRaises(Fault):
                    check_state(dict(values, **{key: 44}), 42, fresh)

    def test_interrupted_writer(self):
        with tempfile.TemporaryDirectory() as d:
            with patch("qualification.media.os.fsync", side_effect=InterruptedError):
                with self.assertRaises(InterruptedError):
                    write_base(Path(d), [(0, MARKER)])
        self.assertFalse(Path(d).exists())

    def test_identity(self):
        for build, sha in (("", None), ("0"*40, "a"*64), ("b"*40, "0"*64)):
            with self.assertRaisesRegex(Fault, "final_event"):
                malum_final([{"event": "final", "artifact": "virtual-disk",
                              "build": build, "sha256": sha, "verification": "verified"}],
                            build, sha)

    def test_storage_topology(self):
        from qualification.protocol import observations
        for el, gic in ((2, 2), (1, 3)):
            with self.assertRaises(Fault):
                observations(dict(el=el, gic=gic), "storage", 1, 2, 1)

    def test_refuse_stale_reports(self):
        from qualification.storage import main
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            old = root / "storage.json"
            old.write_text("original")
            with patch("qualification.storage.OUTPUT", root), self.assertRaises(FileExistsError):
                main()
            self.assertEqual(old.read_text(), "original")
