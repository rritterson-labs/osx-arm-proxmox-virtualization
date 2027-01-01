// Freestanding AArch64 UEFI application. No disk writes or network services.
#include "efi.h"
#include "platform.h"
static u64 descriptors[16384];

u64 efi_main(void *image, System *system) {
    (void)image;
    sys = system;
    platform();
    u64 bytes = sizeof(descriptors), stride, key, pages = 0;
    u32 version;
    if (sys->boot->map(&bytes, descriptors, &key, &stride, &version) ||
        stride < 40 || bytes % stride) return 1;
    for (u64 i = 0; i < bytes; i += stride) {
        const u8 *p = (const u8 *)descriptors + i;
        if (le(p, 4) == 7) pages += le(p + 24, 8);
    }
    u64 nonce = challenge(0x101);
    send("el", READ(CurrentEL) >> 2);
    send("timer", READ(CNTFRQ_EL0));
    send("mmfr0", READ(ID_AA64MMFR0_EL1));
    send("descriptors", bytes / stride);
    send("freepages", pages);
    send("acpi", acpi);
    send("fdt", fdt);
    send("gic", gic);
    send("gicd", distributor);
    send("uart", uart);
    send("cpus", cores);
    send("done", nonce);
    for (;;) __asm__ volatile("wfi");
}
