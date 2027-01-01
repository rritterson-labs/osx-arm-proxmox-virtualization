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
    void *watchdog, *connect, *disconnect, *open, *close, *info, *per_handle;
    u64 (*locate)(u32, Guid *, void *, u64 *, void ***);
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

static u64 challenge(u64 fixture) {
    send("ready", fixture);
    u64 nonce = 0;
    for (int i = 0; i < 16;) {
        Key k;
        if (sys->in->read(sys->in, &k)) {
            sys->boot->stall(1000);
            continue;
        }
        if (k.ch >= '0' && k.ch <= '9') nonce = nonce * 16 + k.ch - '0';
        else if (k.ch >= 'a' && k.ch <= 'f') nonce = nonce * 16 + k.ch - 'a' + 10;
        else {
            send("error", 11);
            for (;;) __asm__ volatile("wfi");
        }
        ++i;
    }
    send("nonce", nonce);
    return nonce;
}
