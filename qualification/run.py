"""Run only repository-built fixtures. No supplied disks, shell commands or networking."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import select
import shutil
import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager

from .protocol import FIELDS, Boot, Fault, observations, require

LOCK = Path("qualification/inputs.json")
SPEC = json.loads(LOCK.read_text())
BUILD = Path("build").resolve()
OUTPUT = Path("reports")
IMAGES = ("BOOTAA64.EFI", "esp.img", "code.fd", "vars.fd", "probe.bin", "el2.bin")
# kind, exception level, interrupt controller version, CPU count, cold starts
MATRIX = (("efi", 1, 2, 1, 3), ("efi", 1, 3, 1, 1),
          ("efi", 2, 3, 1, 1), ("efi", 1, 2, 4, 1),
          ("el2", 2, 3, 1, 1), ("smp", 1, 2, 4, 1))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fingerprints():
    return {name: digest(BUILD / name) for name in IMAGES}


@contextmanager
def child(args, directory):
    with subprocess.Popen(args, cwd=directory, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, start_new_session=True) as proc:
        try:
            yield proc
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=3)


def remaining(end):
    delay = end - time.monotonic()
    require(delay > 0, "timeout")
    return delay


class Monitor:
    def __init__(self, sock, path, proc, *, expect_kvm=False):
        self.sock = sock
        end = time.monotonic() + 10
        while True:
            try:
                sock.connect(str(path))
                break
            except (FileNotFoundError, ConnectionRefusedError):
                require(proc.poll() is None, "launch")
                time.sleep(min(0.05, remaining(end)))
        self.events = []
        self.buffer = b""
        require("QMP" in self.read(end), "greeting")
        self.command("qmp_capabilities")
        # Require the requested accelerator and reject silent fallback.
        require(self.command("query-kvm")["enabled"] is expect_kvm, "accelerator")

    def read(self, end):
        while b"\n" not in self.buffer:
            self.sock.settimeout(remaining(end))
            data = self.sock.recv(4096)
            require(data and len(self.buffer) < 65536, "monitor")
            self.buffer += data
        msg, self.buffer = self.buffer.split(b"\n", 1)
        message = json.loads(msg)
        if message.get("event") in ("RESET", "SHUTDOWN", "GUEST_PANICKED"):
            self.events.append((message["event"], message.get("data", {}).get("guest")))
        return message

    def command(self, name):
        self.sock.sendall(json.dumps({"execute": name}).encode() + b"\n")
        end = time.monotonic() + 5
        while True:
            msg = self.read(end)
            require("error" not in msg, "qmp_command")
            if "return" in msg:
                return msg["return"]

    def expect(self, name, guest):
        end = time.monotonic() + 8
        while not self.events:
            self.read(end)
        require(self.events.pop(0) == (name, guest), "lifecycle")


class Console:
    def __init__(self, proc):
        self.proc = proc
        self.pending = b""
        self.total = 0

    def line(self, end):
        while b"\n" not in self.pending:
            stream = self.proc.stdout
            require(select.select([stream], [], [], remaining(end))[0], "timeout")
            part = os.read(stream.fileno(), 4096)
            if not part:
                require(not self.pending, "truncated")
                return None
            self.total += len(part)
            require(self.total <= 131072, "serial_limit")
            self.pending += part
        line, self.pending = self.pending.split(b"\n", 1)
        return line.rstrip(b"\r")

    def challenge(self, kind, el, gic, cpus, index, record, timeout=30):
        nonce = (secrets.randbits(63) << 1) | index
        parser = Boot(kind, nonce)
        end = time.monotonic() + timeout
        record.update(challenge=f"{nonce:016x}", last="start")
        while not parser.complete:
            data = self.line(end)
            require(data is not None, "early_exit")
            if kind == "efi" and record["last"] == "start":
                for marker in ("BdsDxe", "UEFI Interactive Shell", "Shell>", "failed to load", "starting Boot"):
                    if marker.encode() in data:
                        record["firmware_stage"] = marker
            if kind == "storage" and data.startswith(b"@error="):
                raise Fault("fixture_error" + (data[-1:].decode() if data[-1:] in b"123456789a" else ""))
            key = parser.line(data)
            if key:
                record["last"] = key
            if key == "el":
                record["entry_el"] = parser.values["el"]
                require(record["entry_el"] == el, "incompatible_exception_level")
            if key == "ready":
                self.proc.stdin.write(f"{nonce:016x}".encode())
                self.proc.stdin.flush()
        record["observed"] = parser.values
        record["observed"] = parser.result(kind, el, gic, cpus)
        return parser

    def drain(self, parser):
        end = time.monotonic() + 3
        while (line := self.line(end)) is not None:
            parser.line(line)


def command(kind, el, gic, cpus):
    machine = SPEC["machine"] + f",virtualization={'on' if el == 2 else 'off'},gic-version={gic}"
    return ["qemu-system-aarch64", "-machine", machine, "-accel", "tcg",
            "-cpu", SPEC["cpu"], "-smp", str(cpus), "-m", str(SPEC["memory_mib"]),
            "-nodefaults", "-no-user-config", "-display", "none", "-nic", "none"]


def check_dtb(args, work):
    # Restrict the direct payload to the virtual board layout it was built for.
    cmd = args.copy()
    cmd[2] += ",dumpdtb=board.dtb"
    subprocess.run(cmd, cwd=work, check=True, timeout=10)
    def prop(node, key):
        return subprocess.check_output(["fdtget", "-tx", "board.dtb", node, key],
                                       text=True, cwd=work, timeout=5).split()
    require(prop("/pl011@9000000", "reg")[:2] == ["0", "9000000"], "serial_layout")
    if "gic-version=2" in cmd[2]:
        reg = prop("/intc@8000000", "reg")
        require(reg[:2] == ["0", "8000000"] and reg[4:6] == ["0", "8010000"], "gic_layout")


def execute(kind, el, gic, cpus, result, work):
    args = command(kind, el, gic, cpus)
    if kind == "efi":
        shutil.copyfile(BUILD / "vars.fd", work / "vars.fd")
        args += ["-drive", f"if=pflash,format=raw,unit=0,readonly=on,file={BUILD}/code.fd",
                 "-drive", "if=pflash,format=raw,unit=1,file=vars.fd",
                 "-drive", f"if=none,id=esp,readonly=on,format=raw,file={BUILD}/esp.img",
                 "-device", "virtio-blk-pci,drive=esp,bootindex=1"]
    else:
        check_dtb(args, work)
        args += ["-kernel", str(BUILD / ("el2.bin" if kind == "el2" else "probe.bin"))]
    args += ["-S", "-no-shutdown", "-monitor", "none", "-serial", "stdio",
             "-qmp", "unix:monitor,server=on,wait=off"]
    with child(args, work) as proc, socket.socket(socket.AF_UNIX) as sock:
        qmp = Monitor(sock, work / "monitor", proc)
        result["acceleration"] = "tcg"
        require(len(qmp.command("query-cpus-fast")) == cpus, "cpu_count")
        qmp.command("cont")
        console = Console(proc)
        for index in range(1 if kind == "el2" else 2):
            if index:
                if kind == "efi":
                    qmp.command("system_reset")
                qmp.expect("RESET", kind == "smp")
                result["reset"] = "guest" if kind == "smp" else "supervisor"
            record = {}
            result["boots"].append(record)
            parser = console.challenge(kind, 2 if kind == "el2" else el, gic, cpus, index, record)
        if kind == "smp":
            qmp.expect("SHUTDOWN", True)
            result["shutdown"] = "guest"
        else:
            qmp.command("stop")
        qmp.command("query-status")
        require(not qmp.events, "unexpected_event")
        qmp.command("quit")
        console.drain(parser)
        require(proc.wait(timeout=5) == 0, "emulator_exit")


def controls():
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        args = command("el2", 1, 3, 1)
        check_dtb(args, work)
        args += ["-kernel", str(BUILD / "el2.bin"), "-S", "-monitor", "none",
                 "-serial", "stdio", "-qmp", "unix:monitor,server=on,wait=off"]
        with child(args, work) as proc, socket.socket(socket.AF_UNIX) as sock:
            monitor = Monitor(sock, work / "monitor", proc)
            require(monitor.command("query-status")["status"] == "prelaunch", "not_paused")
            try:
                Console(proc).line(time.monotonic() + 0.5)
            except Fault as exc:
                require(str(exc) == "timeout" and proc.poll() is None, "wrong_timeout")
            else:
                raise Fault("unexpected_progress")
        require(proc.poll() is not None, "not_reaped")
    record = {"boots": []}
    with tempfile.TemporaryDirectory() as temp:
        try:
            execute("el2", 1, 3, 1, record, Path(temp))
        except Fault as exc:
            require(str(exc) == "incompatible_exception_level" and
                    record["boots"][0]["entry_el"] == 1, "wrong_incompatibility")
        else:
            raise Fault("missing_incompatibility")
    return {"paused_qemu": "timeout_reaped", "el2_at_el1": "unsupported"}


def validate_run(run, case, seen):
    kind, el, gic, cpus, cold = case
    require(tuple(run.get(k) for k in ("fixture", "el", "gic", "cpus", "cold")) == case,
            "wrong_case")
    require(run.get("status") == "passed" and "failure" not in run and
            run.get("acceleration") == "tcg", "failed_case")
    require(run.get("network") == "none" and
            run.get("block") == ("virtio-blk-pci" if kind == "efi" else "none"), "transport")
    require(run.get("reset") == {"efi": "supervisor", "smp": "guest"}.get(kind) and
            run.get("shutdown") == ("guest" if kind == "smp" else None), "lifecycle")
    require(len(run.get("boots", [])) == (1 if kind == "el2" else 2), "boot_count")
    for index, boot in enumerate(run["boots"]):
        challenge = boot.get("challenge")
        require(isinstance(challenge, str) and re.fullmatch("[0-9a-f]{16}", challenge)
                and int(challenge, 16) % 2 == index, "challenge")
        require(challenge not in seen, "duplicate_challenge")
        seen.add(challenge)
        require(boot.get("last") == "done" and boot.get("entry_el") == el, "incomplete")
        observed = boot.get("observed", {})
        require(all(type(observed.get(f)) is int and 0 <= observed[f] < 2**64
                    for f in FIELDS[kind]), "missing_observation")
        facts = {f: observed[f] for f in FIELDS[kind]}
        require(observed == observations(facts, kind, el, gic, cpus), "contradiction")


def validate(report):
    require(report["schema"] == 1 and report["runs"], "empty_or_unknown")
    require(report["images"] == fingerprints(), "image_changed")
    require(report["inputs"] == digest(LOCK) and report["platform"] == SPEC, "inputs_changed")
    expected = [(k, e, g, c, i+1) for k, e, g, c, count in MATRIX for i in range(count)]
    require(len(report["runs"]) == len(expected), "missing_case")
    seen = set()
    for run, case in zip(report["runs"], expected):
        validate_run(run, case, seen)
    require(report.get("controls") == {"paused_qemu": "timeout_reaped",
                                       "el2_at_el1": "unsupported"}, "controls")


def main():
    OUTPUT.mkdir()
    report = dict(schema=1, profile="arm64-virt", status="failed", runs=[],
                  revision=os.getenv("GITHUB_SHA"), run_id=os.getenv("GITHUB_RUN_ID"),
                  evidence=["serial", "qmp", "dtb"], inputs=digest(LOCK), platform=SPEC, images=fingerprints(),
                  qemu=subprocess.check_output(["qemu-system-aarch64", "--version"],
                                               text=True).splitlines()[0])
    for kind, el, gic, cpus, times in MATRIX:
        for cold in range(times):
            start = time.monotonic()
            result = dict(fixture=kind, el=el, gic=gic, cpus=cpus, cold=cold+1, boots=[],
                          acceleration="unobserved", status="failed",
                          block="virtio-blk-pci" if kind == "efi" else "none", network="none")
            report["runs"].append(result)
            try:
                with tempfile.TemporaryDirectory() as temp:
                    execute(kind, el, gic, cpus, result, Path(temp))
                result["status"] = "passed"
            except Fault as exc:
                result["failure"] = str(exc)
            except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
                result["failure"] = type(exc).__name__
            result["seconds"] = round(time.monotonic() - start, 3)
            print(json.dumps(result), flush=True)
            (OUTPUT / "results.json").write_text(json.dumps(report, indent=2) + "\n")
            if result["status"] != "passed":
                break
    try:
        report["controls"] = controls()
        validate(report)
    except Fault as exc:
        report["failure"] = str(exc)
    else:
        report["status"] = "passed"
    path = OUTPUT / "results.json"
    path.write_text(json.dumps(report, indent=2) + "\n")
    (OUTPUT / "SHA256SUMS").write_text(f"{digest(path)}  results.json\n")
    return int(report["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
