#!/usr/bin/env bash
# Match the two media-free power fixtures in Cosmo/pectin tests/cpu/run.py.
set -euo pipefail
(cd pectin && sha256sum --strict --check ../qualification/power.sha256)
mkdir -p build
s=pectin/kernel/shim
t=pectin/tests/cpu
cc=(aarch64-linux-gnu-gcc -ffreestanding -nostdlib -static -s -no-pie -fno-pic -fno-stack-protector
    "-Wl,--build-id=none" -mcpu=cortex-a76 -mgeneral-regs-only -Wall -Wextra -Werror -I "$s")
shim=(-Os -DTARGET_PI5 -DGICD_BASE=0x08000000 -DGICC_BASE=0x08010000 -DPOWER_BASE=0x5f000000
      -T "$s/resident.ld" "-Wl,--defsym=resident_base=0x40080000,--defsym=resident_bytes=65536")
"${cc[@]}" "${shim[@]}" -DCORE_AFFINITY_SHIFT=0 -DFIRMWARE_TREE_RECORD_PA=0x5e000000 \
    "$s/cpu.S" "$s/el2.c" -o build/sleep.elf
"${cc[@]}" -O2 -mstrict-align -Wl,--section-start=.entry=0x45ed0480,-Ttext=0x45ed1000,--no-warn-rwx-segments \
    "$t/sleep.c" -o build/guest.elf
# The upstream deep sleep fixture moves the debug UART and test guest on virt.
sed -e 's/^#define UART10_BASE .*/#define UART10_BASE 0x09000000ULL/' \
    -e 's/^#define KERNEL_ENTRY_PA .*/#define KERNEL_ENTRY_PA 0x45000000ULL/' "$s/el2.c" >build/deep.c
"${cc[@]}" "${shim[@]}" -mstrict-align -DCORE_AFFINITY_SHIFT=8 \
    -DFIRMWARE_TREE_PA=0x46000000 -DFIRMWARE_TREE_RECORD_PA=0x46001000ULL \
    -Wl,-e,monitor_entry,--section-start=.monitor=0x44000000,--section-start=.monitor.c=0x44010000 \
    -Wl,--section-start=.guest=0x45000000,--section-start=.guest.c=0x45010000 \
    "$s/cpu.S" build/deep.c "$t/deep_sleep_entry.S" "$t/deep_sleep.c" -o build/deep.elf
"${cc[@]}" -Wl,--section-start=.entry=0x45ed0480,-Ttext=0x45ed1000 firmware/route.S -o build/route.elf
