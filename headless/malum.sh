#!/usr/bin/env bash
# Pin machine type, prohibit NICs, and keep upstream test assertions intact.
set -euo pipefail
cd upstream
test "$(git rev-parse HEAD)" = db4b9f42205ab2ce087280f680297f55176c7d7d
command -v aarch64-linux-gnu-gcc qemu-system-aarch64
tmp=$(mktemp tests/isolated-XXXXXXXX)
trap 'rm -f "$tmp"' EXIT
export tmp
python3 - <<'PY'
from pathlib import Path
p = Path('tests/test_el2_irq.py')
s = p.read_text()
key = '"virt,gic-version=2,virtualization=on"'
if s.count(key) != 1:
    raise SystemExit('Unexpected upstream machine configuration')
import os
Path(os.environ["tmp"]).write_text(s.replace(key, '"virt-9.2,gic-version=2,virtualization=on", "-nic", "none", "-accel", "tcg"'))
PY
python3 -B "$tmp" -v
python3 -B -m unittest discover -s tests -p test_gpt.py
python3 -B -m unittest discover -s tests -p test_apfs_write.py
python3 -B -m unittest discover -s tests -p test_linux_build.py
