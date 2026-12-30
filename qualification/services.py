"""Check resident EL2 behavior on a synthetic, diskless QEMU virt board."""
import json
from pathlib import Path
import secrets
import socket
import subprocess
import tempfile
import time

from .protocol import require
from .run import BUILD, Console, Monitor, check_dtb, child, command, digest

STEPS = ((b"R", "entry_el2"), (b"L", "lower_el1"), (b"H", "hvc"),
         (b"S", "smc_forward"), (b"iu", "revidr"), (b"V", "wfi_virtual_irq_ack"),
         (b"C", "psci_secondary_el2"))


def exercise(work, gic, evidence):
    args = command("services", 2, gic, 2)
    check_dtb(args, work)
    args += ["-kernel", str(BUILD / "services.bin"), "-S", "-no-shutdown",
             "-monitor", "none", "-serial", "stdio", "-qmp", "unix:monitor,server=on,wait=off"]
    with child(args, work) as proc, socket.socket(socket.AF_UNIX) as sock:
        qmp = Monitor(sock, work / "monitor", proc)
        require(len(qmp.command("query-cpus-fast")) == 2, "topology")
        console = Console(proc)
        nonce = secrets.token_hex(4).encode()
        qmp.command("cont")
        end = time.monotonic() + 15
        for marker, name in STEPS:
            evidence["stage"] = name
            line = console.line(end)
            if name == "revidr":
                require(line in (b"I", b"U"), name)
                evidence[name] = "trapped" if line == b"I" else "untrapped"
            else:
                require(line == marker, name)
                evidence[name] = True
            if line == b"R":
                proc.stdin.write(nonce)
                proc.stdin.flush()
        evidence["stage"] = "shutdown"
        require(console.line(end) == nonce, "challenge")
        qmp.expect("SHUTDOWN", True)
        qmp.command("query-status")
        require(not qmp.events, "unexpected_event")
        qmp.command("quit")
        require(console.line(end) is None and proc.wait(timeout=5) == 0, "exit")
        evidence.update(stage="passed", challenge=nonce.decode())


def main():
    for gic in (2, 3):
        evidence = {"gic": gic, "fixture": digest(BUILD / "services.bin"),
                    "qemu": subprocess.check_output(["qemu-system-aarch64", "--version"],
                                                    text=True, timeout=5).splitlines()[0]}
        try:
            with tempfile.TemporaryDirectory() as temp:
                exercise(Path(temp), gic, evidence)
        finally:
            print(json.dumps(evidence), flush=True)


if __name__ == "__main__":
    main()
