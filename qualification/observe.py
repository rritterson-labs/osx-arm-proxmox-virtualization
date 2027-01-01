"""Exchange fixture challenges over serial0. Never issue VM management commands."""
import argparse
import json
from pathlib import Path
import re
import select
import socket
import time
from types import SimpleNamespace

from .media import PATTERN
from .protocol import Fault, require
from .run import Console, remaining
from .storage import check_state

# EL, GIC, CPUs, number of challenges. Serial evidence alone cannot prove reset
# origin, acceleration or even the identity of a VM.
CASES = {"efi": (1, 2, 1, 1), "storage": (1, 2, 1, 2),
         "el2": (2, 3, 1, 1), "smp": (1, 2, 4, 2)}


def serial_path(vmid):
    require(re.fullmatch(r"[1-9][0-9]{2,8}", vmid), "vmid")
    return Path("/var/run/qemu-server") / f"{vmid}.serial0"


def connect(sock, path, timeout=30):
    end = time.monotonic() + timeout
    while True:
        sock.settimeout(remaining(end))
        try:
            sock.connect(str(path))
            return
        except (FileNotFoundError, ConnectionRefusedError):
            time.sleep(min(0.05, remaining(end)))


def observe(sock, kind, notify, timeout=90):
    el, gic, cpus, count = CASES[kind]
    records = []
    with sock.makefile("rwb", buffering=0) as stream:
        console = Console(SimpleNamespace(stdout=stream, stdin=stream))
        for index in range(count):
            record = {}
            parser = console.challenge(kind, el, gic, cpus, index, record, timeout)
            if kind == "storage":
                if index == 0:
                    marker = int(record["challenge"], 16)
                    require(marker not in (0, PATTERN), "marker")
                check_state(record["observed"], marker, index == 0)
            records.append(record)
            if index + 1 < count:
                notify("reset_required" if kind == "storage" else "awaiting_guest_reboot", record)
        # Reject delayed conflicting evidence in a short, bounded tail window.
        end = time.monotonic() + 0.5
        while console.pending or select.select([sock], [], [], remaining(end))[0]:
            line = console.line(end)
            if line is None:
                break
            parser.line(line)
    return records


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--vmid", required=True)
    cli.add_argument("--fixture", choices=CASES, required=True)
    args = cli.parse_args()
    try:
        path = serial_path(args.vmid)
        with socket.socket(socket.AF_UNIX) as sock:
            connect(sock, path)
            records = observe(sock, args.fixture,
                              lambda event, record: print(json.dumps(
                                  dict(event=event, boot=record)), flush=True))
    except (OSError, Fault) as exc:
        print(json.dumps(dict(status="failed", failure=str(exc) if isinstance(exc, Fault)
                              else type(exc).__name__)))
        return 1
    print(json.dumps(dict(status="serial_complete", fixture=args.fixture, boots=records,
                          acceleration="unobserved", reset_origin="unobserved")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
