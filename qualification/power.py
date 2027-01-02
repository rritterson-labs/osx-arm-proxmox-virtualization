"""Run the pinned Pectin power tests sequentially in disposable TCG processes."""
import json
from pathlib import Path
import socket
import tempfile
import time

from .protocol import require
from .run import Console, Monitor, child, command, digest

BUILD = Path("build").resolve()
EXPECTED = {"route": b"PASS EL1 HVC SMC IRQ50",
            "sleep": b"PASS core off, suspend and wake", "deep": b"PASS deep sleep and wake"}


def machine(case):
    require(case in EXPECTED, "case")
    args = command("power", 2, 2, 4)
    if case == "deep":
        args[args.index("-machine")+1] += ",secure=on"
        args += ["-serial", "null"]
    else:
        guest = "route.elf" if case == "route" else "guest.elf"
        args += ["-device", "loader,file="+guest]
    if case == "route":
        args += ["-no-shutdown"]
    else:
        args += ["-no-reboot"]
    kernel = "deep" if case == "deep" else "sleep"
    return args + ["-kernel", kernel+".elf", "-S", "-monitor", "none",
                   "-serial", "stdio", "-qmp", "unix:qmp,server=on,wait=off"]


def finish(qmp):
    require(qmp.command("query-status")["running"] and not qmp.events, "lifecycle")
    qmp.command("quit")
    # QEMU may send host SHUTDOWN before or after the quit response.
    require(qmp.events in ([], [("SHUTDOWN", False)]), "lifecycle")


def lifecycle(qmp, console):
    for signal, event in ((b"R", "RESET"), (b"S", "SHUTDOWN")):
        require(console.line(time.monotonic()+10) == EXPECTED["route"], "delivery")
        require(qmp.command("query-status")["running"] and not qmp.events, "early_event")
        console.proc.stdin.write(signal)
        console.proc.stdin.flush()
        qmp.expect(event, True)
    require(qmp.command("query-status")["status"] == "shutdown" and not qmp.events, "shutdown")
    qmp.command("quit")


def trial(case):
    start = time.monotonic()
    files = ["sleep.elf", "guest.elf"] if case == "sleep" else ["deep.elf"]
    if case == "route":
        files = ["sleep.elf", "route.elf"]
    hashes = {name: digest(BUILD/name) for name in files}
    with tempfile.TemporaryDirectory() as path, socket.socket(socket.AF_UNIX) as sock:
        for name in files:
            (Path(path)/name).symlink_to(BUILD/name)
        with child(machine(case), path) as proc:
            qmp = Monitor(sock, Path(path)/"qmp", proc)
            require(len(qmp.command("query-cpus-fast")) == 4, "cores")
            console = Console(proc)
            qmp.command("cont")
            if case == "route":
                lifecycle(qmp, console)
            else:
                line = console.line(time.monotonic() + (20 if case == "sleep" else 30))
                require(line == EXPECTED[case], "power_result")
                finish(qmp)
            require(proc.wait(timeout=5) == 0 and console.line(time.monotonic()+2) is None, "exit")
    require(not Path(path).exists() and all(digest(BUILD/k) == v for k, v in hashes.items()), "cleanup")
    return dict(case=case, sha256=hashes, seconds=round(time.monotonic()-start, 3),
                result=EXPECTED[case].decode(), accelerator="tcg", cores=4)


if __name__ == "__main__":
    for index in range(3):
        for case in EXPECTED:
            print(json.dumps(dict(trial(case), trial=index+1)), flush=True)
