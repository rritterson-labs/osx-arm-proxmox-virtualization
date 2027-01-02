#!/usr/bin/env bash
# Linux adaptation of the pinned Apple silicon comparison. No changes to
# instruction generation, operands, reference arithmetic or flag checks.
set -euo pipefail
mkdir -p build
s=pectin/kernel/translation
sed -e 's|#include <sys/sysctl.h>|#include <sys/auxv.h>\n#include <asm/hwcap.h>|' \
    -e '/^    int supported = 0;/,/^    if (sysctlbyname/c\    unsigned long saved, observed;\
    const unsigned long mask = FPCR_AH | FPCR_NEP;\
    __asm__ volatile("mrs %0, fpcr" : "=r"(saved));\
    __asm__ volatile("msr fpcr, %1; isb; mrs %0, fpcr; msr fpcr, %2; isb" : "=\&r"(observed) : "r"(saved | mask), "r"(saved) : "memory");\
    printf("AFP auxv=%d FPCR bits=%lu\\n", !!(getauxval(AT_HWCAP2) \& HWCAP2_AFP), observed \& mask);\
    if ((observed \& mask) != mask) {' \
    -e 's/this Mac/Linux ARM reference/g' \
    -e 's/"_entries:/".global entries, entries_end, execute\\nentries:/; s/"_entries_end:/"entries_end:/; s/"_execute:/"execute:/' \
    pectin/tests/cpu/x86_float.c >build/afp.c
grep -q 'getauxval(AT_HWCAP2)' build/afp.c
aarch64-linux-gnu-gcc -static -std=c11 -O2 -Wall -Wextra -Werror -Wno-format \
    -I"$s" build/afp.c "$s/x86_float.S" -o build/afp
