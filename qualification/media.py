"""Synthetic input adapters and a bounded file-only GPT fixture writer."""
from dataclasses import asdict, dataclass
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile

from .protocol import require
from .run import BUILD, SPEC, digest

SECTOR = 512
SIZE = 48 * 1024**2
START = 69632 * SECTOR
PATTERN = 0x5AA55AA55AA55AA5
MARKER = PATTERN.to_bytes(8, "little") * 64


@dataclass(frozen=True)
class Target:
    output: str = "virtual-disk"
    architecture: str = "aarch64"
    boot: str = "efi"
    el: int = 1
    gic: int = 2
    timer_hz: int = 62500000
    transport: str = "virtio-blk-pci"
    firmware: str = "aavmf"
    machine: str = SPEC["machine"]


TARGET = Target()


def select(target):
    require(target.output in ("board-media", "virtual-disk", "firmware-payload"), "output")
    differences = [k for k, v in asdict(target).items()
                   if type(v) is not type(getattr(TARGET, k)) or v != getattr(TARGET, k)]
    require(not differences, "unsupported:" + ",".join(differences))
    return target


def malum_final(events, build, verified_hash):
    """Synthetic terminal event. A runtime hash alone never qualifies a disk."""
    expected = {"event": "final", "build": build, "artifact": "virtual-disk",
                "verification": "verified", "sha256": verified_hash}
    require(all(isinstance(v, str) and re.fullmatch(f"[a-f0-9]{{{n}}}", v) and int(v, 16)
                for v, n in ((build, 40), (verified_hash, 64))), "final_event")
    require(isinstance(events, list) and events and all(type(e) is dict for e in events)
            and events[-1] == expected and
            all(e.get("event") == "progress" for e in events[:-1]), "final_event")
    return {"assembly": "complete", "verification": "verified", "sha256": verified_hash}


def pectin_plan(extents):
    """Convert byte extents to an ordered plan, without accepting paths."""
    require(0 < len(extents) <= 16, "extent_count")
    end = 0
    for offset, payload in extents:
        require(type(offset) is int and type(payload) is bytes and payload and
                offset >= end and offset % SECTOR == len(payload) % SECTOR == 0 and
                offset + len(payload) <= SIZE, "extent")
        end = offset + len(payload)
    return tuple(extents)


def write_base(root, extents):
    plan = pectin_plan(extents)
    require(root.is_dir() and not root.is_symlink() and root.stat().st_uid == os.getuid()
            and root.stat().st_mode & 0o077 == 0, "scratch")
    path = root / "base.raw"
    expected = bytearray(SIZE)
    with path.open("xb") as disk:
        disk.truncate(SIZE)
        for offset, payload in plan:
            expected[offset:offset+len(payload)] = payload
            disk.seek(offset)
            disk.write(payload)
        disk.flush()
        os.fsync(disk.fileno())
        os.fchmod(disk.fileno(), 0o400)
    require(digest(path) == hashlib.sha256(expected).hexdigest(), "readback")
    return path


def prepare(root, target=TARGET):
    select(target)
    esp = (BUILD / "storage.img").read_bytes()
    require(len(esp) == 65536 * SECTOR, "esp_size")
    with tempfile.TemporaryDirectory(dir=root) as scratch:
        layout = Path(scratch) / "layout.raw"
        with layout.open("xb") as f:
            f.truncate(SIZE)
        subprocess.run(["sgdisk", "-o", "-n", "1:2048:67583", "-t", "1:ef00",
                        "-n", "2:69632:96255", "-t", "2:8300", layout], check=True, timeout=15)
        table = layout.read_bytes()
    path = write_base(root, [(0, table[:34*SECTOR]), (2048*SECTOR, esp),
                             (START, MARKER), (SIZE-33*SECTOR, table[-33*SECTOR:])])
    check = subprocess.check_output(["sgdisk", "-v", path], timeout=10)
    require(b"No problems found" in check, "gpt")
    sha = digest(path)
    revision = os.environ["GITHUB_SHA"]
    event = dict(event="final", build=revision, artifact=target.output,
                 verification="verified", sha256=sha)
    return path, dict(malum_final([event], revision, sha), target=asdict(target),
                      logical=path.stat().st_size, allocated=path.stat().st_blocks * SECTOR,
                      source=revision, esp=digest(BUILD / "storage.img"))
