from dataclasses import asdict
import socket
from qualification.media import SIZE, TARGET, PATTERN
from pathlib import Path
import unittest
from unittest.mock import patch

from qualification.handoff import inputs
from qualification.observe import observe, serial_path
from qualification.protocol import Fault


def frame(key, number):
    return f"@{key}={number:016x}\n".encode()


class ExternalSerial(unittest.TestCase):
    def test_path(self):
        self.assertEqual(serial_path("123"), Path("/var/run/qemu-server/123.serial0"))
        for value in ("99", "0123", "1000000000", "100/..", "1a1", "100\n"):
            with self.subTest(value=value), self.assertRaisesRegex(Fault, "vmid"):
                serial_path(value)

    def test_decline_arbitrary_console(self):
        guest, host = socket.socketpair()
        with guest, host:
            guest.sendall(b"login: \n" + frame("ready", 0x102))
            with self.assertRaisesRegex(Fault, "schema"):
                observe(host, "efi", None)
            guest.setblocking(False)
            with self.assertRaises(BlockingIOError):
                guest.recv(1)

    def test_missing_socket_progress(self):
        guest, host = socket.socketpair()
        with guest, host, self.assertRaisesRegex(Fault, "timeout"):
            observe(host, "storage", None, timeout=0.02)

    def test_early_exit(self):
        guest, host = socket.socketpair()
        with guest, host:
            guest.shutdown(socket.SHUT_WR)
            with self.assertRaisesRegex(Fault, "early_exit"):
                observe(host, "storage", None)

    @patch("qualification.run.secrets.randbits", return_value=21)
    def test_duplicate_or_panic_after_done(self, _):
        for suffix, reason in ((frame("done", 42), "event_order"), (b"panic\n", "guest_failure")):
            guest, host = socket.socketpair()
            with guest, host:
                guest.sendall(frame("ready", 0x103) + frame("nonce", 42) + frame("el", 2) +
                              frame("roundtrip", 81) + frame("done", 42) + suffix)
                with self.assertRaisesRegex(Fault, reason):
                    observe(host, "el2", None)
                self.assertEqual(guest.recv(16), b"000000000000002a")


class Export(unittest.TestCase):
    def setUp(self):
        self.a = dict(status="passed", revision="rev", run_id="123", images={
            "esp.img": "esp", "el2.bin": "el2", "probe.bin": "smp",
            "code.fd": "code", "vars.fd": "vars"})
        self.b = dict(status="passed", run="123", image={"source": "rev", "sha256": "raw"},
                      base_unchanged=True, seed_unchanged=True, cleanup=True,
                      firmware="code", seed="vars")

        self.b.update(schema=1, stage="complete", controls=["missing_disk", "wrong_bus",
                      "interrupt", "mixed_state"], boots={}, host_readback={})
        self.b["image"].update(target=asdict(TARGET), logical=SIZE, verification="verified",
                               assembly="complete")
        for name, marker, challenges in (("a", 42, [42, 43]), ("b", 44, [44, 45]),
                                         ("reopen-a", 42, [47])):
            self.b["host_readback"][name] = f"{marker:016x}"
            self.b["boots"][name] = [
                dict(start="cold" if not i else "supervisor_reset", entry_el=1, last="done",
                     challenge=f"{n:016x}", observed=dict(el=1, timer=62500000, gic=2,
                         before=marker if n % 2 else PATTERN, prior=marker if n % 2 else 0,
                         disk=marker, variable=marker))
                for i, n in enumerate(challenges)]

    def test_contaminated(self):
        self.b["boots"]["reopen-a"][0]["observed"]["prior"] = 44
        with self.assertRaisesRegex(Fault, "variable_before"):
            inputs(self.a, self.b, "rev", "123")

    def test_allowlist(self):
        self.assertEqual(inputs(self.a, self.b, "rev", "123"),
                         {"storage.raw": "raw", "esp.img": "esp",
                          "el2.bin": "el2", "probe.bin": "smp"})

    def test_rejected_evidence(self):
        for changes, reason in ((dict(run="321"), "different_build"),
                                (dict(status="failed"), "failed_suite"),
                                (dict(seed="changed"), "firmware_changed"),
                                (dict(boots={}), "storage_count"),
                                (dict(host_readback={}), "readback"),
                                (dict(failure="timeout"), "failed_suite"),
                                (dict(controls=[]), "storage_incomplete"),
                                (dict(image=dict(self.b["image"], verification="skipped")),
                                 "storage_image"),
                                (dict(cleanup=False), "storage_incomplete")):
            with self.subTest(changes=changes), self.assertRaisesRegex(Fault, reason):
                inputs(self.a, dict(self.b, **changes), "rev", "123")
