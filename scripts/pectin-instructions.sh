#!/usr/bin/env bash
set -euo pipefail
(cd pectin && sha256sum --strict --check ../qualification/instructions.sha256)
mkdir -p build
t=pectin/tests/cpu
s=pectin/kernel/translation
cc=(aarch64-linux-gnu-gcc -ffreestanding -nostdlib -static -s -fno-stack-protector -no-pie -fno-pic
    "-Wl,--build-id=none,-Ttext=0x40080000,--no-warn-rwx-segments" -mcpu=cortex-a76
    -mgeneral-regs-only -ffixed-x18 -mstrict-align -Wall -Wextra -I "$s")
"${cc[@]}" -O2 -Werror "$t/fast_path_entry.S" "$t/fast_path.c" "$s/fast_path.S" "$s/x86_float.S" -o build/fast.elf
# Keep only the independent arithmetic, atomics and page-handling cases.
sed '/^static void check_signed_loads(void) {/,/^}/d; /^    check_signed_loads();$/d' "$t/emulation.c" >build/arithmetic.c
if grep -q check_signed_loads build/arithmetic.c; then exit 1; fi
"${cc[@]}" -Os -Werror "$t/emulation_entry.S" build/arithmetic.c "$s/el1_shim.c" "$s/float_path.c" \
    "$s/x86_float.S" "$s/complex_float.S" "$s/unaligned.S" -o build/arithmetic.elf
"${cc[@]}" -O2 -Wl,-e,test_entry "$t/device_memory.c" "$s/float_path.c" "$s/x86_float.S" \
    "$s/complex_float.S" -o build/device.elf
(cd pectin && python3 -B - <<'PY'
from kernel.image import keep_panic_log
from pathlib import Path
Path("../build/keep.S").write_text(keep_panic_log(0x48200004, 0x4820002c, 0x42d00000, 0x100000, 0x4820003c))
PY
)
"${cc[@]}" -I build "$t/panic_log.S" -o build/diagnostic.elf
