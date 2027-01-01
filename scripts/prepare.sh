#!/bin/bash
# Disposable Ubuntu 26.04 amd64 hosted runner only.
set -euo pipefail
mkdir build
sudo apt-get -o APT::Update::Error-Mode=any -o Acquire::Retries=3 update
sudo apt-get install -y --no-install-recommends clang-21 lld-21 qemu-system-arm qemu-utils gdisk mtools device-tree-compiler
# Use the immutable release pocket for the compiler, linker and EFI firmware.
python3 - <<'PY'
import hashlib
import json
from pathlib import Path
import subprocess
for pkg, (version, expected) in json.loads(Path("qualification/inputs.json").read_text())["packages"].items():
    if pkg == "qemu-efi-aarch64":
        folder, arch = "main/e/edk2", "all"
    else:
        pocket = "main" if pkg.startswith("lib") else "universe"
        folder, arch = pocket + "/l/llvm-toolchain-21", "amd64"
    filename = f"{pkg}_{version.split(':')[-1]}_{arch}.deb"
    package = Path("build") / filename
    url = f"https://archive.ubuntu.com/ubuntu/pool/{folder}/{filename}"
    subprocess.run(["curl", "-fsSL", "--retry", "3", "-o", package, url], check=True)
    if hashlib.sha256(package.read_bytes()).hexdigest() != expected:
        raise SystemExit("Unexpected package digest for " + pkg)
    subprocess.run(["dpkg-deb", "-x", package, "build/pinned"], check=True)
PY
export LD_LIBRARY_PATH="$PWD/build/pinned/usr/lib/x86_64-linux-gnu"
bin=build/pinned/usr/lib/llvm-21/bin
"$bin/clang" -target aarch64-pc-windows-msvc -O2 -ffreestanding -fshort-wchar \
    -fno-stack-protector -Wall -Wextra -Werror -c firmware/inventory.c -o build/inventory.obj
"$bin/lld-link" /machine:arm64 /subsystem:efi_application /entry:efi_main /nodefaultlib \
    /timestamp:0 /out:build/BOOTAA64.EFI build/inventory.obj
"$bin/clang" -target aarch64-none-elf -c firmware/probe.S -o build/probe.o
"$bin/ld.lld" -Ttext=0x40080000 --oformat=binary build/probe.o -o build/probe.bin
"$bin/clang" -target aarch64-none-elf -DFIXTURE_EL2 -c firmware/probe.S -o build/el2.o
"$bin/ld.lld" -Ttext=0x40080000 --oformat=binary build/el2.o -o build/el2.bin
cp -L build/pinned/usr/share/AAVMF/AAVMF_CODE.fd build/code.fd
cp -L build/pinned/usr/share/AAVMF/AAVMF_VARS.fd build/vars.fd
truncate -s 32M build/esp.img
mformat -i build/esp.img -N 12345678 ::
mmd -i build/esp.img ::/EFI ::/EFI/BOOT
mcopy -i build/esp.img build/BOOTAA64.EFI ::/EFI/BOOT/
"$bin/clang" -target aarch64-pc-windows-msvc -O2 -ffreestanding -fshort-wchar \
    -fno-stack-protector -Wall -Wextra -Werror -c firmware/storage.c -o build/storage.obj
"$bin/lld-link" /machine:arm64 /subsystem:efi_application /entry:efi_main /nodefaultlib \
    /timestamp:0 /out:build/storage.efi build/storage.obj
cp build/esp.img build/storage.img
mcopy -o -i build/storage.img build/storage.efi ::/EFI/BOOT/BOOTAA64.EFI
