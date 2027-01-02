"""Measure a specific privilege boundary. Silence and unrelated faults fail."""
import json
from pathlib import Path
import socket
import sys
import tempfile
import time

from .protocol import require
from .run import Console, Monitor, child, command, digest

IMAGE = Path("build/entry.bin").resolve()
EXPECTED = {
    "tcg-el2": (b"EL2", b"PASS CPU entry and frame"),
    "tcg-el1": (b"EL1", b"UNDEFINED VBAR_EL2"),
    "kvm": (b"EL1", b"UNDEFINED VBAR_EL2"),
}


def trial(mode):
    require(mode in EXPECTED, "mode")
    args = command("entry", 2 if mode == "tcg-el2" else 1, 2, 1)
    if mode == "kvm":
        args[args.index("-accel")+1] = "kvm"
        args[args.index("-cpu")+1] = "host"
    args += ["-kernel", str(IMAGE), "-S", "-no-reboot", "-monitor", "none",
             "-serial", "stdio", "-qmp", "unix:qmp,server=on,wait=off"]
    with tempfile.TemporaryDirectory() as path, child(args, path) as proc, \
            socket.socket(socket.AF_UNIX) as sock:
        monitor = Monitor(sock, Path(path)/"qmp", proc, expect_kvm=mode == "kvm")
        console = Console(proc)
        monitor.command("cont")
        end = time.monotonic()+10
        observed = (console.line(end), console.line(end))
        monitor.command("quit")
        require(proc.wait(timeout=5) == 0 and console.line(end) is None, "exit")
        require(observed == EXPECTED[mode], "unexpected_result")
    return dict(mode=mode, privilege=observed[0].decode(), result=observed[1].decode())


if __name__ == "__main__":
    modes = sys.argv[1:]
    require(bool(modes), "no_trials")
    checksum = digest(IMAGE)
    for mode in modes:
        for index in range(3):
            row = trial(mode)
            require(digest(IMAGE) == checksum, "changed")
            print(json.dumps(dict(row, sha256=checksum, trial=index+1)), flush=True)
