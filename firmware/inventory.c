// Freestanding AArch64 UEFI application. No disk writes or network services.
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long long u64;
typedef struct { u32 a; u16 b, c; u8 d[8]; } Guid;
typedef struct { Guid guid; const u8 *table; } Config;
typedef struct { u16 scan, ch; } Key;
typedef struct { void *reset; u64 (*read)(void *, Key *); } Input;
typedef struct { void *reset; u64 (*write)(void *, const u16 *); } Output;
typedef struct {
    u8 header[24];
    void *tpl[2], *pages[2];
    u64 (*map)(u64 *, void *, u64 *, u64 *, u32 *);
    void *pool[2], *events[6], *protocols[9], *images[5], *monotonic;
    u64 (*stall)(u64);
} Services;
typedef struct {
    u8 header[24];
    void *vendor;
    u32 revision;
    void *in_handle;
    Input *in;
    void *out_handle;
    Output *out;
    void *err_handle, *err, *runtime;
    Services *boot;
    u64 count;
    Config *config;
} System;
_Static_assert(__builtin_offsetof(System, config) == 112, "EFI system layout");
_Static_assert(__builtin_offsetof(Services, stall) == 248, "EFI boot layout");

static System *sys;
static u64 uart, distributor, gic, cores, acpi, fdt;
static u64 descriptors[16384];

static void send(const char *s, u64 value) {
    u16 line[60];
    int n = 0;
    line[n++] = '@';
    while (*s) line[n++] = *s++;
    line[n++] = '=';
    for (int i = 60; i >= 0; i -= 4)
        line[n++] = "0123456789abcdef"[(value >> i) & 15];
    line[n++] = '\r';
    line[n++] = '\n';
    line[n] = 0;
    sys->out->write(sys->out, line);
}

static u64 le(const u8 *p, int bytes) {
    u64 n = 0;
    while (bytes) n = (n << 8) | p[--bytes];
    return n;
}

static int same(const u8 *a, const void *b, unsigned n) {
    const u8 *p = b;
    for (unsigned i = 0; i < n; ++i) if (a[i] != p[i]) return 0;
    return 1;
}

static int valid(const u8 *p, u64 n) {
    if (n < 20 || n > 1024 * 1024) return 0;
    u8 sum = 0;
    for (u64 i = 0; i < n; ++i) sum += p[i];
    return !sum;
}

// ACPI pointers come from the trusted firmware in the test VM.
static void inspect(const u8 *r) {
    if (!same(r, "RSD PTR ", 8) || r[15] < 2 || !valid(r, 20) ||
        le(r + 20, 4) != 36 || !valid(r, 36)) return;
    const u8 *x = (const u8 *)le(r + 24, 8);
    if (!x || !same(x, "XSDT", 4)) return;
    u64 size = le(x + 4, 4);
    if (size < 36 || (size - 36) % 8 || !valid(x, size)) return;
    acpi = 1;
    for (u64 i = 36; i < size; i += 8) {
        const u8 *t = (const u8 *)le(x + i, 8);
        if (!t) continue;
        u64 n = le(t + 4, 4);
        if (n < 36 || !valid(t, n)) continue;
        if (same(t, "SPCR", 4) && n >= 52 && t[40] == 0)
            uart = le(t + 44, 8);
        if (!same(t, "APIC", 4) || n < 44) continue;
        for (u64 j = 44; j < n; ) {
            const u8 *e = t + j;
            if (j + 2 > n || e[1] < 2 || j + e[1] > n) {
                acpi = 0;
                return;
            }
            if (e[0] == 11 && e[1] >= 16 && (e[12] & 1)) ++cores;
            if (e[0] == 12 && e[1] >= 21) {
                distributor = le(e + 8, 8);
                gic = e[20];
            }
            j += e[1];
        }
    }
}

#define READ(reg) ({u64 v; __asm__ volatile("mrs %0, " #reg : "=r"(v)); v;})
u64 efi_main(void *image, System *system) {
    (void)image;
    sys = system;
    static const Guid rsdp = {0x8868e871,0xe4f1,0x11d3,{0xbc,0x22,0,0x80,0xc7,0x3c,0x88,0x81}};
    static const Guid tree = {0xb1b621d5,0xf19c,0x41a5,{0x83,0x0b,0xd9,0x15,0x2c,0x69,0xaa,0xe0}};
    for (u64 i = 0; i < sys->count; i++) {
        Config *c = sys->config + i;
        if (!c->table) continue;
        if (same((const u8 *)&c->guid, &rsdp, 16)) inspect(c->table);
        if (same((const u8 *)&c->guid, &tree, 16) &&
            le(c->table, 4) == 0xedfe0dd0) fdt = 1;
    }
    u64 bytes = sizeof(descriptors), stride, key, pages = 0;
    u32 version;
    if (sys->boot->map(&bytes, descriptors, &key, &stride, &version) ||
        stride < 40 || bytes % stride) return 1;
    for (u64 i = 0; i < bytes; i += stride) {
        const u8 *p = (const u8 *)descriptors + i;
        if (le(p, 4) == 7) pages += le(p + 24, 8);
    }
    send("ready", 1);
    u64 nonce = 0;
    for (int i = 0; i < 16;) {
        Key k;
        if (sys->in->read(sys->in, &k)) {
            sys->boot->stall(1000);
            continue;
        }
        if (k.ch >= '0' && k.ch <= '9') nonce = nonce * 16 + k.ch - '0';
        else if (k.ch >= 'a' && k.ch <= 'f') nonce = nonce * 16 + k.ch - 'a' + 10;
        else return 1;
        ++i;
    }
    send("nonce", nonce);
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
