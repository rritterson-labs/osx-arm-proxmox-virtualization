// Test-only AAVMF guest. The sole writable disk is a disposable overlay.
#include "efi.h"
#include "platform.h"

typedef struct {
    u8 header[24];
    void *clock[4], *virtual_map, *convert;
    u64 (*get)(const u16 *, Guid *, u32 *, u64 *, void *);
    void *next;
    u64 (*set)(const u16 *, Guid *, u32, u64, void *);
} Runtime;

typedef struct {
    u32 id;
    u8 removable, present, logical, readonly, caching;
    u32 size, align;
    u64 last;
} Media;
typedef struct Block Block;
struct Block {
    u64 revision;
    Media *media;
    void *reset;
    u64 (*read)(Block *, u32, u64, u64, void *);
    u64 (*write)(Block *, u32, u64, u64, void *);
    u64 (*flush)(Block *);
};

_Static_assert(__builtin_offsetof(Services, locate) == 312, "LocateHandleBuffer");
_Static_assert(__builtin_offsetof(Runtime, set) == 88, "SetVariable");
_Static_assert(__builtin_offsetof(Media, last) == 24, "LastBlock");

static Guid block_io = {0x964e5b21,0x6459,0x11d2,{0x8e,0x39,0,0xa0,0xc9,0x69,0x72,0x3b}};
static Guid vendor = {0x8b5fc491,0x4a92,0x4cb3,{0x81,0xf9,0xd4,0xae,0x72,0x19,0xce,0x52}};
static const u16 name[] = L"ArmFixture";
static u64 sector[64] __attribute__((aligned(4096)));
#define LBA 69632
#define PATTERN 0x5aa55aa55aa55aa5ULL
#define ABSENT 0x800000000000000eULL

static void fail(u64 code) {
    send("error", code);
    for (;;) __asm__ volatile("wfi");
}

static Block *disk(void) {
    void **handles;
    u64 count;
    Block *found = 0;
    if (sys->boot->locate(2, &block_io, 0, &count, &handles)) fail(1);
    typedef u64 (*HandleProtocol)(void *, Guid *, void **);
    HandleProtocol protocol = (HandleProtocol)sys->boot->protocols[3];
    for (u64 i = 0; i < count; ++i) {
        Block *b;
        if (protocol(handles[i], &block_io, (void **)&b)) fail(2);
        Media *m = b->media;
        if (!m->logical && m->present && !m->readonly && m->size == 512 &&
            m->last == 98303 && m->align <= 4096) {
            if (found) fail(3);
            found = b;
        }
    }
    if (!found) fail(4);
    return found;
}

static u64 read_sector(Block *b) {
    if (b->read(b, b->media->id, LBA, sizeof sector, sector)) fail(5);
    for (int i = 1; i < 64; ++i)
        if (sector[i] != PATTERN) fail(6);
    return sector[0];
}

static u64 variable(Runtime *rt) {
    u64 size = 8, value = 0;
    u32 flags;
    u64 status = rt->get(name, &vendor, &flags, &size, &value);
    if (status == ABSENT) return 0;
    if (status || size != 8 || flags != 7 || !value) fail(7);
    return value;
}

u64 efi_main(void *image, System *system) {
    (void)image;
    sys = system;
    u64 nonce = challenge(0x102);
    platform();
    send("el", READ(CurrentEL) >> 2);
    send("timer", READ(CNTFRQ_EL0));
    send("gic", gic);
    Runtime *rt = sys->runtime;
    Block *b = disk();
    u64 before = read_sector(b), prior = variable(rt);
    if (!(nonce & 1)) {
        if (before != PATTERN || prior) fail(8);
        sector[0] = nonce;
        if (b->write(b, b->media->id, LBA, sizeof sector, sector) || b->flush(b)) fail(9);
        if (rt->set(name, &vendor, 7, 8, &nonce)) fail(10);
    }
    send("before", before);
    send("prior", prior);
    send("disk", read_sector(b));
    send("variable", variable(rt));
    send("done", nonce);
    for (;;) __asm__ volatile("wfi");
}
