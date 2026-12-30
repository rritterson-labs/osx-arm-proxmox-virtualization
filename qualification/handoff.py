"""Rehearse serial observation against the exact disposable files for export."""
import json
import os
from pathlib import Path
import shutil
import socket
import tempfile

from .media import SIZE
from .observe import CASES, connect, observe
from .protocol import require
from .run import BUILD, OUTPUT, Monitor, check_dtb, child, command, digest, validate
from .storage import OUTPUT as STORAGE, clone, verify_overlay

DEST = Path("handoff")
FILES = {"storage": "storage.raw", "efi": "esp.img", "el2": "el2.bin", "smp": "probe.bin"}


def inputs(arm1, arm2, revision, run):
    require(arm1["status"] == arm2["status"] == "passed", "failed_suite")
    require(arm1["revision"] == arm2["image"]["source"] == revision and
            arm1["run_id"] == arm2["run"] == run, "different_build")
    require(arm2["base_unchanged"] and arm2["seed_unchanged"] and arm2["cleanup"],
            "storage_incomplete")
    require(arm2["firmware"] == arm1["images"]["code.fd"] and
            arm2["seed"] == arm1["images"]["vars.fd"], "firmware_changed")
    return {name: arm2["image"]["sha256"] if kind == "storage" else arm1["images"][name]
            for kind, name in FILES.items()}


def rehearse(kind, scratch):
    el, gic, cpus, _ = CASES[kind]
    args = command(kind, el, gic, cpus)
    payload = (DEST / FILES[kind]).resolve()
    work = scratch / "vm"
    if kind in ("storage", "efi"):
        clone(payload, work)
        args += ["-drive", f"if=pflash,unit=0,readonly=on,format=raw,file={BUILD}/code.fd",
                 "-drive", "if=pflash,unit=1,format=raw,file=vars.fd",
                 "-drive", "if=none,id=drive-virtio0,format=qcow2,file=clone.qcow2",
                 "-device", "virtio-blk-pci,id=virtio0,drive=drive-virtio0,bootindex=1"]
    else:
        work.mkdir()
        check_dtb(args, work)
        args += ["-kernel", str(payload)]
    args += ["-S", "-no-shutdown", "-monitor", "none",
             "-chardev", "socket,id=serial0,path=100.serial0,server=on,wait=off",
             "-serial", "chardev:serial0", "-qmp", "unix:monitor,server=on,wait=off"]
    with child(args, work) as proc, socket.socket(socket.AF_UNIX) as monitor, \
            socket.socket(socket.AF_UNIX) as serial:
        qmp = Monitor(monitor, work / "monitor", proc)
        connect(serial, work / "100.serial0")
        require(len(qmp.command("query-cpus-fast")) == cpus, "cpu_count")

        def reset(event, record):
            if event == "reset_required":
                qmp.command("system_reset")
            qmp.expect("RESET", kind == "smp")

        qmp.command("cont")
        records = observe(serial, kind, reset)
        if kind == "smp":
            qmp.expect("SHUTDOWN", True)
        else:
            qmp.command("stop")
        qmp.command("query-status")
        require(not qmp.events, "unexpected_event")
        qmp.command("quit")
        require(proc.wait(timeout=5) == 0, "exit")
    if kind == "storage":
        verify_overlay(work, int(records[0]["challenge"], 16))
    return records


def main():
    arm1 = json.loads((OUTPUT / "results.json").read_text())
    arm2 = json.loads((STORAGE / "storage.json").read_text())
    validate(arm1)
    revision, run = os.environ["GITHUB_SHA"], os.environ["GITHUB_RUN_ID"]
    hashes = inputs(arm1, arm2, revision, run)
    DEST.mkdir(mode=0o700)
    for name, expected in hashes.items():
        source = BUILD / name
        require(source.is_file() and not source.is_symlink() and
                0 < source.stat().st_size <= SIZE and digest(source) == expected, "changed_input")
        shutil.copyfile(source, DEST / name)
        (DEST / name).chmod(0o400)
    observations = {}
    for kind in FILES:
        print(f"Exercising {kind} on serial0", flush=True)
        with tempfile.TemporaryDirectory() as temp:
            observations[kind] = rehearse(kind, Path(temp))
        require(not Path(temp).exists(), "scratch_cleanup")
    require(all(digest(DEST / name) == value for name, value in hashes.items()), "modified")
    manifest = dict(schema=1, revision=revision, run=run, files=FILES, sha256=hashes,
                    acceleration="tcg", machine=arm1["platform"]["machine"],
                    qemu=arm1["qemu"], hosted_serial=observations)
    path = DEST / "manifest.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n")
    (DEST / "SHA256SUMS").write_text("".join(
        f"{digest(DEST / name)}  {name}\n" for name in [*hashes, path.name]))
    print("All hosted serial cases passed")


if __name__ == "__main__":
    main()
