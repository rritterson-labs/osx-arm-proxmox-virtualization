"""Time a clean zlib compile, upstream example test, and verified round trip."""
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time

from .protocol import require
from .run import Console, Monitor, child, command, digest

ROOT = Path.cwd()
FILES = ("candidate/Image", "candidate/initrd.gz", "bench.raw")


def observe(console, start):
    times = {}
    prev = start
    for stage, label in zip(("boot", "build", "test", "round_trip"), ("BUILD", "TEST", "PACK", "PASS")):
        while True:
            line = console.line(start+300)
            require(line is not None, "early_exit")
            if line.startswith(b"BENCH:"):
                require(line == b"BENCH:"+label.encode(), stage)
                break
        now = time.monotonic()
        times[stage] = round(now-prev, 4)
        prev = now
    times["work"] = round(now-start-times["boot"], 4)
    return times


def guest(mode):
    require(mode in ("kvm", "tcg", "tcg-el1"), "mode")
    args = command("benchmark", 2 if mode == "tcg" else 1, 2, 4)
    args[args.index("-m")+1] = "4096"
    if mode == "kvm":
        args[args.index("-accel")+1] = "kvm"
        args[args.index("-cpu")+1] = "host"
    args += ["-kernel", str(ROOT/FILES[0]), "-initrd", str(ROOT/FILES[1]),
             "-append", "console=ttyAMA0 quiet panic=0 rdinit=/init",
             "-drive", "file=system.raw,format=raw,if=none,id=root",
             "-device", "virtio-blk-pci,drive=root,disable-legacy=on",
             "-S", "-no-shutdown", "-monitor", "none", "-serial", "stdio",
             "-qmp", "unix:monitor,server=on,wait=off"]
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        shutil.copyfile("bench.raw", Path(tmp)/"system.raw")
        with child(args, tmp) as proc, socket.socket(socket.AF_UNIX) as sock:
            qmp = Monitor(sock, Path(tmp)/"monitor", proc, expect_kvm=mode=="kvm")
            require(len(qmp.command("query-cpus-fast")) == 4, "cores")
            start = time.monotonic()
            qmp.command("cont")
            times = observe(Console(proc), start)
            qmp.expect("SHUTDOWN", True)
            require(qmp.command("query-status")["status"]=="shutdown" and not qmp.events, "shutdown")
            qmp.command("quit")
            require(proc.wait(timeout=5)==0, "exit")
    return times


def native():
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["bash", "bench/source.sh", tmp], check=True, timeout=15)
        require(digest(Path(tmp)/"input") ==
                "9473bcb46555318ddeea6cf9abc3ee4ec1e5cf503f7589b94765d9f24c64c8f9", "input")
        with child(["/bin/sh", "run.sh"], tmp) as proc:
            times = observe(Console(proc), time.monotonic())
            require(proc.wait(timeout=5)==0, "native")
            del times["boot"]
            return times


if __name__ == "__main__":
    modes = sys.argv[1:]
    require(bool(modes), "modes")
    files = () if modes == ["native"] else FILES
    hashes = {name: digest(Path(name)) for name in files}
    for i in range(3):
        for mode in modes[i % len(modes):]+modes[:i % len(modes)]:
            result = native() if mode == "native" else guest(mode)
            require(all(digest(Path(k)) == v for k, v in hashes.items()), "changed")
            print(json.dumps(dict(trial=i+1, mode=mode, seconds=result, hashes=hashes)), flush=True)
