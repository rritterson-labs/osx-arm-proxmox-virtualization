"""Hosted macOS launchd exercise with synthetic allocation and no job access."""
import os
from pathlib import Path
import plistlib
import secrets
import subprocess
import tempfile
import time
import uuid

from .protocol import require


class Pending:
    # No resume. A restarted observer issues a new challenge.
    def __init__(self, allocation, revision, boot):
        self.request = f"{allocation} {revision} {secrets.token_hex(16)}"
        self.expected = f"READY {self.request} {boot} 50005000\n"
        self.deadline = time.monotonic() + 30

    def accept(self, response):
        deadline, self.deadline = self.deadline, None
        require(deadline is not None and time.monotonic() < deadline, "expired")
        require(response == self.expected, "identity")


def main():
    domain = f"gui/{os.getuid()}"
    allocation = secrets.token_hex(16)
    label = "org.example.arm4." + allocation
    boot = uuid.UUID(subprocess.check_output(["sysctl", "-n", "kern.bootsessionuuid"],
                                             text=True).strip())
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        binary = root/"ready"
        subprocess.run(["xcrun", "swiftc", "-O", "headless/Ready.swift", "-o", binary],
                       check=True, timeout=120)
        challenge = Pending(allocation, os.environ["GITHUB_SHA"], boot)
        src, out, plist = root/"in", root/"out", root/(label+".plist")
        src.write_text(challenge.request+"\n")
        plist.write_bytes(plistlib.dumps(dict(Label=label, ProgramArguments=[str(binary)],
                          RunAtLoad=True, StandardInPath=str(src), StandardOutPath=str(out))))
        subprocess.run(["launchctl", "bootstrap", domain, plist], check=True, timeout=10)
        try:
            while time.monotonic() < challenge.deadline:
                if out.exists() and out.stat().st_size:
                    break
                time.sleep(.1)
            challenge.accept(out.read_text() if out.exists() else "")
            print("Hosted launchd readiness and Swift arithmetic passed")
        finally:
            subprocess.run(["launchctl", "bootout", domain+"/"+label], check=True, timeout=10)


if __name__ == "__main__":
    main()
