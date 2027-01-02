"""Offline ARM Linux rehearsal. Only fixed guest media and serial messages."""
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time

from .protocol import Fault, require
from .run import Console, Monitor, child, command, digest

MEDIA = Path("candidate").resolve()
FILES = ("Image", "initrd.gz", "packages.sha256", "missing.raw", "fixed.raw")
LOCK = MEDIA / "manifest.json"
REPORT = Path("headless-report.json")


def manifest(revision, run):
    require(re.fullmatch("[a-f0-9]{40}", revision) and run.isdecimal(), "origin")
    files = {}
    for name in FILES:
        p = MEDIA / name
        require(p.is_file() and not p.is_symlink() and 0 < p.stat().st_size <= 128 << 20,
                "media")
        if name.endswith(".raw"):
            require(p.stat().st_size == 32 << 20, "root_size")
        files[name] = {"size": p.stat().st_size, "sha256": digest(p)}
    return dict(schema=1, revision=revision, run=run, files=files,
                machine="virt-9.2", network="none")


def verify(revision, run):
    expected = manifest(revision, run)
    require(not LOCK.is_symlink() and LOCK.stat().st_size < 4096 and
            json.loads(LOCK.read_text()) == expected, "manifest")
    return expected


def event(console, deadline):
    while True:
        line = console.line(deadline)
        require(line is not None, "early_exit")
        for marker, code in ((b"Failed to execute /init", "init_exec"), (b"Attempted to kill init", "init_exit"),
                             (b"Unable to mount root fs", "rootfs"), (b"No working init", "no_init"),
                             (b"Failed to spawn", "spawn"), (b"Initramfs unpacking failed", "initrd_unpack")):
            require(marker not in line, code)
        require(b"Kernel panic" not in line, "kernel_panic")
        if line.startswith(b"ARM4:"):
            require(len(line) < 200 and line.isascii(), "framing")
            return line[5:].decode().split()


def check_result(message, challenge, prior, now):
    require(len(message) == 5 and message[:3] == ["DONE", challenge, prior], "state")
    require(message[3] == "78498", "workload")
    require(message[4].isdecimal() and abs(int(message[4])-now) < 120, "rtc")


def boot(console, revision, seen, prior, evidence):
    deadline = time.monotonic() + 90
    for stage in ("INIT", "ROOT"):
        evidence["stage"] = stage
        require(event(console, deadline) == [stage], "startup")
    evidence["stage"] = "ready"
    ready = event(console, deadline)
    require(len(ready) == 3 and ready[:2] == ["READY", revision], "generation")
    identity = ready[2]
    require(re.fullmatch(r"[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}", identity)
            and identity not in seen, "boot_id")
    seen.add(identity)
    challenge = secrets.token_hex(16)
    evidence.update(stage="workload", boot_id=identity, challenge=challenge)
    console.proc.stdin.write((challenge+"\n").encode())
    console.proc.stdin.flush()
    result = event(console, deadline)
    if result == ["MISSING", challenge]:
        evidence["stage"] = "missing_workload"
        return None
    require(result != ["CLOCK_ERROR"], "hardware_clock")
    check_result(result, challenge, prior, int(time.time()))
    evidence.update(stage="passed", prior=prior, primes=78498, rtc=int(result[4]))
    return challenge


def hardware(mode):
    require(mode in ("tcg", "kvm", "restore", "pci"), "mode")
    large = mode in ("restore", "pci")
    return dict(accelerator="kvm" if mode == "kvm" else "tcg",
                cpu="host" if mode == "kvm" else "cortex-a76",
                virtualization=large, gic=3 if mode == "restore" else 2,
                cpus=4 if large else 2, memory_mib=4096 if large else 1024)


def trial(profile, mode, directory, revision, seen, report):
    start = time.monotonic()
    disk = directory / "system.raw"
    shutil.copyfile(MEDIA / (profile+".raw"), disk)
    hw = hardware(mode)
    accel = hw["accelerator"]
    args = command("ubuntu", 2 if hw["virtualization"] else 1, hw["gic"], hw["cpus"])
    args[args.index("-m")+1] = str(hw["memory_mib"])
    if accel == "kvm":
        args[args.index("-accel")+1] = "kvm"
        args[args.index("-cpu")+1] = "host"
    args += ["-kernel", str(MEDIA / "Image"), "-initrd", str(MEDIA / "initrd.gz"),
             "-append", "console=ttyAMA0 earlycon=pl011,0x9000000 quiet panic=0 rdinit=/init",
             "-drive", "file=system.raw,format=raw,if=none,id=root",
             "-device", "virtio-blk-pci,drive=root,disable-legacy=on",
             "-rtc", "base=utc", "-S", "-no-shutdown", "-monitor", "none",
             "-serial", "stdio", "-qmp", "unix:monitor,server=on,wait=off"]
    with child(args, directory) as proc, socket.socket(socket.AF_UNIX) as sock:
        qmp = Monitor(sock, directory/"monitor", proc, expect_kvm=accel == "kvm")
        require(len(qmp.command("query-cpus-fast")) == hw["cpus"], "cpu_count")
        console = Console(proc)
        qmp.command("cont")
        prior = "empty"
        for index in range(1 if profile == "missing" else 2):
            if index:
                qmp.expect("RESET", True)
            record = {}
            report["boots"].append(record)
            prior = boot(console, revision, seen, prior, record)
            require((prior is None) == (profile == "missing"), "unexpected_result")
        qmp.expect("SHUTDOWN", True)
        qmp.command("query-status")
        require(not qmp.events, "unexpected_event")
        qmp.command("quit")
        require(proc.wait(timeout=5) == 0, "exit")
        deadline = time.monotonic()+2
        while (line := console.line(deadline)) is not None:
            require(not line.startswith(b"ARM4:") and b"Kernel panic" not in line, "trailing")
    report["seconds"] = round(time.monotonic()-start, 3)


def main():
    mode, = sys.argv[1:]
    revision, run = os.environ["GITHUB_SHA"], os.environ["GITHUB_RUN_ID"]
    if mode == "build":
        with LOCK.open("x") as f:
            json.dump(manifest(revision, run), f, indent=2)
        return
    hw = hardware(mode)
    spec = verify(revision, run)
    result = dict(status="failed", profile=spec, hardware=hw, accelerator=hw["accelerator"], cases=[])
    seen = set()
    try:
        cases = ("fixed-a",) if hw["virtualization"] else ("missing", "fixed-a", "fixed-b")
        for name in cases:
            case = dict(name=name, boots=[])
            result["cases"].append(case)
            with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
                trial(name.split("-")[0], mode, Path(tmp), revision, seen, case)
            require(not Path(tmp).exists(), "cleanup")
            verify(revision, run)
        result["status"] = "passed"
    except Fault as exc:
        result["failure"] = str(exc)
        raise
    finally:
        print(json.dumps(result), flush=True)
        REPORT.write_text(json.dumps(result, indent=2)+"\n")


if __name__ == "__main__":
    main()
