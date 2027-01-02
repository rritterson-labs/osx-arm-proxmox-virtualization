"""Standalone Pectin arithmetic and memory tests under Cortex-A76 TCG."""
import json
import socket
import tempfile
import time
from pathlib import Path

from .power import finish
from .protocol import require
from .run import Console, Monitor, child, command, digest

CASES = {
    "diagnostic": (1, 10, b"PASS panic log and watchdog marker"),
    "fast": (1, 30, b"PASS fast path for undefined instructions"),
    "arithmetic": (4, 120, b"PASS unaligned atomics and runs of complex instructions"),
    "device": (1, 10, b"PASS emulated access to device memory"),
}


def trial(name):
    cores, timeout, expected = CASES[name]
    image = Path("build", name+".elf").resolve()
    checksum = digest(image)
    args = command("instructions", 1, 2, cores)
    args[args.index("-m")+1] = "1024" if name == "diagnostic" else "128"
    args += ["-kernel", str(image), "-S", "-no-reboot", "-monitor", "none",
             "-serial", "stdio", "-qmp", "unix:qmp,server=on,wait=off"]
    with tempfile.TemporaryDirectory() as path, child(args, path) as proc, \
            socket.socket(socket.AF_UNIX) as sock:
        qmp = Monitor(sock, Path(path)/"qmp", proc)
        require(len(qmp.command("query-cpus-fast")) == cores, "cores")
        console = Console(proc)
        start = time.monotonic()
        qmp.command("cont")
        require(console.line(start+timeout) == expected, name)
        seconds = round(time.monotonic()-start, 4)
        finish(qmp)
        require(proc.wait(timeout=5) == 0 and console.line(time.monotonic()+2) is None, "exit")
    require(digest(image) == checksum and not Path(path).exists(), "cleanup")
    return dict(case=name, cores=cores, sha256=checksum, seconds=seconds, result=expected.decode())


if __name__ == "__main__":
    for i in range(3):
        for case in CASES:
            print(json.dumps(dict(trial(case), trial=i+1)), flush=True)
