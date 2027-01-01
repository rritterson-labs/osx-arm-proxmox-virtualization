"""Hosted storage test. Never accept external disk paths or launch arguments."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile

from .media import PATTERN, START, TARGET, prepare
from .protocol import Fault, require
from .run import BUILD, Console, Monitor, child, command, digest

OUTPUT = Path("storage-reports")


def clone(base, directory):
    directory.mkdir(mode=0o700)
    shutil.copyfile(BUILD / "vars.fd", directory / "vars.fd")
    subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-F", "raw",
                    "-b", base, directory / "clone.qcow2"], check=True, timeout=10)


def check_state(values, marker, fresh):
    require(values["timer"] == TARGET.timer_hz, "timer_frequency")
    require(values["before"] == (PATTERN if fresh else marker), "disk_before")
    require(values["prior"] == (0 if fresh else marker), "variable_before")
    require(values["disk"] == marker, "disk_after")
    require(values["variable"] == marker, "variable_after")


def topology(qmp):
    drives = [d for d in qmp.command("query-block") if d["device"] == "scratch"]
    require(len(drives) == 1 and not drives[0]["inserted"]["ro"], "missing_disk")
    devices = [d for bus in qmp.command("query-pci") for d in bus["devices"]
               if d["qdev_id"] == "fixture"]
    require(len(devices) == 1 and devices[0]["id"]["vendor"] == 0x1af4 and
            devices[0]["id"]["device"] in (0x1001, 0x1042), "wrong_bus")


def launch(directory, records, seen, marker=None, control=None):
    args = command("storage", TARGET.el, TARGET.gic, 1)
    args += ["-S", "-monitor", "none", "-serial", "stdio",
             "-qmp", "unix:monitor,server=on,wait=off",
             "-drive", f"if=pflash,format=raw,unit=0,readonly=on,file={BUILD}/code.fd",
             "-drive", "if=pflash,format=raw,unit=1,file=vars.fd"]
    if control != "missing_disk":
        bus = "virtio-blk-device" if control == "wrong_bus" else TARGET.transport
        args += ["-drive", "if=none,id=scratch,format=qcow2,file=clone.qcow2",
                 "-device", f"{bus},drive=scratch,id=fixture,bootindex=1"]
    with child(args, directory) as proc, socket.socket(socket.AF_UNIX) as sock:
        qmp = Monitor(sock, directory / "monitor", proc)
        topology(qmp)
        require(control not in ("missing_disk", "wrong_bus"), "control_accepted")
        qmp.command("cont")
        console = Console(proc)
        for index in ([1] if marker is not None else [0, 1]):
            if index == 1 and records:
                qmp.command("system_reset")
                qmp.expect("RESET", False)
            record = {"start": "supervisor_reset" if records else "cold"}
            records.append(record)
            parser = console.challenge("storage", TARGET.el, TARGET.gic, 1, index, record)
            nonce = int(record["challenge"], 16)
            require(nonce not in seen and nonce not in (0, PATTERN), "challenge")
            seen.add(nonce)
            if not index:
                marker = nonce
            check_state(record["observed"], marker, index == 0)
            if control == "interrupt":
                proc.kill()
                require(proc.wait(timeout=5) == -9, "interrupt")
                return None
        qmp.command("stop")
        require(not qmp.events, "unexpected_event")
        qmp.command("quit")
        console.drain(parser)
        require(proc.wait(timeout=5) == 0, "exit")
    return marker


def verify_overlay(directory, marker):
    path = directory / "clone.qcow2"
    subprocess.run(["qemu-img", "check", "-q", "-f", "qcow2", path], check=True, timeout=15)
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        raw = Path(temp) / "merged.raw"
        subprocess.run(["qemu-img", "convert", "-f", "qcow2", "-O", "raw", path, raw],
                       check=True, timeout=30)
        with raw.open("rb") as stream:
            stream.seek(START)
            require(stream.read(512) == marker.to_bytes(8, "little") +
                    PATTERN.to_bytes(8, "little") * 63, "overlay_readback")


def qualify(root, result):
    base, image = prepare(root)
    result["image"] = image
    result["stage"] = "controls"
    seed = digest(BUILD / "vars.fd")
    result["seed"] = seed
    result["firmware"] = digest(BUILD / "code.fd")
    result["qemu"] = subprocess.check_output(["qemu-system-aarch64", "--version"],
                                             text=True, timeout=5).splitlines()[0]
    seen = set()
    for control in ("missing_disk", "wrong_bus", "interrupt"):
        with tempfile.TemporaryDirectory(dir=root) as temp:
            work = Path(temp) / "vm"
            clone(base, work)
            try:
                launch(work, [], seen, control=control)
            except Fault as exc:
                require(str(exc) == control and control != "interrupt", "unexpected_control")
            else:
                require(control == "interrupt", "control_passed")
        require(not work.exists(), "control_cleanup")
        result["controls"].append(control)
    markers = {}
    result["host_readback"] = {}
    for name in ("a", "b", "reopen-a"):
        result["stage"] = name
        directory = root / name[-1]
        if name != "reopen-a":
            clone(base, directory)
        records = result["boots"][name] = []
        marker = launch(directory, records, seen, markers.get(name[-1]))
        markers[name[-1]] = marker
        verify_overlay(directory, marker)
        result["host_readback"][name] = f"{marker:016x}"
        require(digest(base) == image["sha256"] and digest(BUILD / "vars.fd") == seed,
                "base_changed")
    require(markers["a"] != markers["b"], "duplicate_marker")
    for filename in ("vars.fd", "clone.qcow2"):
        a, b = (root / n / filename for n in "ab")
        require(not a.samefile(b) and digest(a) != digest(b), "shared_state")
    result["stage"] = "mixed_state"
    # Deliberately pair a copy of A's disk with B's variables. Neither original
    # is exposed to this control, and only the specific mismatch can pass.
    with tempfile.TemporaryDirectory(dir=root) as temp:
        mixed = Path(temp)
        shutil.copyfile(root / "a/clone.qcow2", mixed / "clone.qcow2")
        shutil.copyfile(root / "b/vars.fd", mixed / "vars.fd")
        evidence = []
        try:
            launch(mixed, evidence, seen, markers["a"])
        except Fault as exc:
            require(str(exc) == "variable_before" and
                    evidence[0]["observed"]["prior"] == markers["b"], "wrong_mismatch")
        else:
            raise Fault("mixed_state_accepted")
    result["controls"].append("mixed_state")
    result["base_unchanged"] = digest(base) == image["sha256"]
    result["seed_unchanged"] = digest(BUILD / "vars.fd") == seed
    require(result["base_unchanged"] and result["seed_unchanged"], "base_changed")
    # Preserve only the tested, immutable synthetic base. Never stage VM state.
    with base.open("rb") as source, (BUILD / "storage.raw").open("xb") as output:
        shutil.copyfileobj(source, output)


def main():
    OUTPUT.mkdir(mode=0o700)
    result = dict(schema=1, status="failed", stage="prepare", image=None, controls=[], boots={},
                  run=os.getenv("GITHUB_RUN_ID"))
    try:
        with tempfile.TemporaryDirectory() as temp:
            qualify(Path(temp), result)
        require(not Path(temp).exists(), "cleanup")
        result.update(stage="complete", status="passed", cleanup=True)
    except Fault as exc:
        result["failure"] = str(exc)
        raise
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as exc:
        result["failure"] = type(exc).__name__
        raise
    finally:
        print(json.dumps(result), flush=True)
        path = OUTPUT / "storage.json"
        path.write_text(json.dumps(result, indent=2) + "\n")
        (OUTPUT / "storage.sha256").write_text(f"{digest(path)}  storage.json\n")


if __name__ == "__main__":
    main()
