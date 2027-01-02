#!/usr/bin/env bash
# Compile only Pectin's media-free CPU entry and its test handlers.
set -euo pipefail
test "$(git -C pectin rev-parse HEAD)" = 16b66d3cb0c54562de380cceac16e0426f2d0c6f
git -C pectin diff --exit-code HEAD -- kernel/shim tests/cpu
s=pectin/kernel/shim
t=pectin/tests/cpu
mkdir -p build
cc=aarch64-linux-gnu-gcc
flags=(-ffreestanding -nostdlib -static -no-pie -fno-pic -fno-stack-protector "-Wl,--build-id=none" -DTARGET_PI5)
"$cc" "${flags[@]}" -Os -mcpu=cortex-a76 -mgeneral-regs-only -I "$s" -T "$s/resident.ld" \
    -Wl,--defsym=resident_base=0x40090000,--defsym=resident_bytes=65536,-e,test_entry \
    "$s/cpu.S" "$t/entry.S" "$t/handlers.c" -o build/entry.elf
aarch64-linux-gnu-objdump -d build/entry.elf >build/entry.txt
pc=$(awk 'tolower($0) ~ /msr[[:space:]]+vbar_el2,/ {sub(":","",$1);print $1}' build/entry.txt)
entry=$(aarch64-linux-gnu-nm build/entry.elf | awk '$3=="test_entry"{print $1}')
[[ "$pc" =~ ^4009[0-9a-f]{4}$ && "$entry" =~ ^0*4009[0-9a-f]{4}$ ]]
echo "test_entry=$entry VBAR_EL2=$pc"
"$cc" "${flags[@]}" -Wl,-Ttext=0x40080000,--defsym=upstream_test=0x"$entry",--defsym=expected_pc=0x"$pc" \
    firmware/observe-entry.S -o build/observer.elf
aarch64-linux-gnu-objcopy -O binary --pad-to=0x40090000 build/observer.elf build/prefix
test "$(stat -c %s build/prefix)" = 65536
aarch64-linux-gnu-objcopy -O binary build/entry.elf build/entry
cat build/prefix build/entry >build/entry.bin
sha256sum build/entry.bin
