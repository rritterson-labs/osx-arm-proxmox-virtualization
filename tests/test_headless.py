import gzip
import json
from pathlib import Path
import struct
import tempfile
import time
import unittest
from unittest.mock import patch

from headless.kernel import image
from qualification import headless as h
from qualification.protocol import Fault

REV = "a" * 40
BOOT = "12345678-1234-1234-1234-123456789abc"
NONCE = "b" * 32


class Headless(unittest.TestCase):
    def test_efi_extent_and_signature(self):
        linux = bytes(56) + b"ARM\x64" + bytes(128)
        payload = gzip.compress(linux)
        header = struct.pack("<4s4sIIQ8s", b"MZ", b"zimg", 64, len(payload), len(linux), b"gzip")
        wrapped = header.ljust(64, b"\0") + payload
        self.assertEqual(image(linux), linux)
        self.assertEqual(image(wrapped), linux)
        for broken in (b"MZ", wrapped[:-1], b"not a kernel", wrapped.replace(b"gzip", b"fake")):
            with self.assertRaises(ValueError):
                image(broken)

    def test_ubuntu_unified_image(self):
        linux = bytes(56) + b"ARMd" + bytes(8)
        header = bytearray(128)
        header[:2] = b"MZ"
        struct.pack_into("<I", header, 60, 64)
        struct.pack_into("<4sHH", header, 64, b"PE\0\0", 0xaa64, 1)
        struct.pack_into("<8sIIII", header, 88, b".linux", len(linux), 0, len(linux), 128)
        self.assertEqual(image(bytes(header) + linux), linux)
        with self.assertRaises(ValueError):
            image(bytes(header) + linux[:-1])

    def test_payload_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(h, "MEDIA", root), patch.object(h, "LOCK", root/"manifest.json"):
                for name in h.FILES:
                    with (root/name).open("wb") as f:
                        f.truncate(32 << 20 if name.endswith(".raw") else 5)
                h.LOCK.write_text(json.dumps(h.manifest(REV, "123")))
                h.verify(REV, "123")
                with self.assertRaises(Fault):
                    h.verify(REV, "124")
                (root/"Image").write_bytes(b"other")
                with self.assertRaises(Fault):
                    h.verify(REV, "123")

    def test_reject_stale_boot_before_challenge(self):
        with patch.object(h, "event", side_effect=[["INIT"], ["ROOT"], ["READY", REV, BOOT]]):
            with self.assertRaisesRegex(Fault, "boot_id"):
                h.boot(None, REV, {BOOT}, "empty", {})

    def test_wrong_result_or_clock(self):
        now = int(time.time())
        good = ["DONE", NONCE, "empty", "78498", str(now)]
        h.check_result(good, NONCE, "empty", now)
        for pos, bad in enumerate(("MISSING", "stale", "copied", "0", str(now - 300))):
            wrong = good.copy()
            wrong[pos] = bad
            with self.assertRaises(Fault):
                h.check_result(wrong, NONCE, "empty", now)

    def test_launchd_replay_expiry_and_restart(self):
        from qualification.reporter import Pending
        p = Pending(NONCE, REV, BOOT)
        answer = p.expected
        p.accept(answer)
        with self.assertRaisesRegex(Fault, "expired"):
            p.accept(answer)
        q = Pending(NONCE, REV, BOOT)
        with self.assertRaisesRegex(Fault, "identity"):
            q.accept(answer)
        r = Pending(NONCE, REV, BOOT)
        r.deadline = 0
        with self.assertRaisesRegex(Fault, "expired"):
            r.accept(r.expected)

    def test_profiles(self):
        for mode, gic in (("restore", 3), ("pci", 2)):
            self.assertEqual(h.hardware(mode), dict(accelerator="tcg", cpu="cortex-a76",
                             gic=gic, virtualization=True, cpus=4, memory_mib=4096))
        self.assertFalse(h.hardware("kvm")["virtualization"])
        with self.assertRaises(Fault):
            h.hardware("other")
