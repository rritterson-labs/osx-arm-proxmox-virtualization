#!/bin/bash
# Disposable Ubuntu 26.04 amd64 hosted runner only.
set -euo pipefail
mkdir build
sudo apt-get -o APT::Update::Error-Mode=any -o Acquire::Retries=3 update
sudo apt-get install -y --no-install-recommends clang-21 lld-21 qemu-system-arm mtools device-tree-compiler
# Use the immutable release pocket for the compiler, linker and EFI firmware.
python3 - <<'PY'
import hashlib
import json
from pathlib import Path
import subprocess
for pkg, (version, expected) in json.loads(Path("qualification/inputs.json").read_text())["packages"].items():
    subprocess.run(["apt-get", "download", pkg + "=" + version], cwd="build", check=True)
    package, = Path("build").glob(pkg + "_*.deb")
    if hashlib.sha256(package.read_bytes()).hexdigest() != expected:
        raise SystemExit("Unexpected package digest for " + pkg)
    subprocess.run(["dpkg-deb", "-x", package, "build/pinned"], check=True)
PY
bin=build/pinned/usr/lib/llvm-21/bin
"$bin/clang" -target aarch64-pc-windows-msvc -O2 -ffreestanding -fshort-wchar \
    -fno-stack-protector -Wall -Wextra -Werror -c firmware/inventory.c -o build/inventory.obj
"$bin/lld-link" /machine:arm64 /subsystem:efi_application /entry:efi_main /nodefaultlib \
    /timestamp:0 /out:build/BOOTAA64.EFI build/inventory.obj
"$bin/clang" -target aarch64-none-elf -c firmware/probe.S -o build/probe.o
"$bin/ld.lld" -Ttext=0x40080000 --oformat=binary build/probe.o -o build/probe.bin
cp -L build/pinned/usr/share/AAVMF/AAVMF_CODE.fd build/code.fd
cp -L build/pinned/usr/share/AAVMF/AAVMF_VARS.fd build/vars.fd
truncate -s 32M build/esp.img
mformat -i build/esp.img -N 12345678 ::
mmd -i build/esp.img ::/EFI ::/EFI/BOOT
mcopy -i build/esp.img build/BOOTAA64.EFI ::/EFI/BOOT/
