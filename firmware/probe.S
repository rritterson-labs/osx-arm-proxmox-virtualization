// Synthetic QEMU virt fixture only. Host checks UART and GICv2 against the DTB.
// Linked as a raw image at 0x40080000. No stack or writable firmware needed.
.section .text
.global _start
_start:
    msr daifset, #0xf
    mov x20, #0x09000000
    mrs x21, CurrentEL
    lsr x21, x21, #2
    adr x0, ready
#ifdef FIXTURE_EL2
    mov x1, #0x103
#else
    mov x1, #0x104
#endif
    bl send
    mov x22, #0
    mov x3, #16
1:  ldr w0, [x20, #24]
    tbnz w0, #4, 1b
    ldr w0, [x20]
    sub w0, w0, #'0'
    cmp w0, #9
    b.ls 2f
    sub w0, w0, #39
2:  lsl x22, x22, #4
    orr x22, x22, x0
    subs x3, x3, #1
    b.ne 1b
    adr x0, nonce
    mov x1, x22
    bl send
    adr x0, level
    mov x1, x21
    bl send
#ifdef FIXTURE_EL2
    cmp x21, #2
    b.ne failed
    b el2
#endif
    cmp x21, #1
    b.ne failed

// EL1 fixture. Bring up all secondary vCPUs through PSCI and check an
// actual virtual timer interrupt via the non-secure GICv2 CPU interface.
    adr x23, arrived
    str xzr, [x23]
    dsb sy
    mov x24, #1
cpu_on:
    movz x0, #0xc400, lsl #16
    movk x0, #3
    mov x1, x24
    adr x2, secondary
    mov x3, x24
    hvc #0
    cbnz x0, failed
    add x24, x24, #1
    cmp x24, #4
    b.ne cpu_on
wait_cpu:
    // Each secondary writes its own byte. Avoid exclusive stores with the MMU off.
    ldrb w1, [x23, #1]
    ldrb w2, [x23, #2]
    orr w1, w1, w2
    ldrb w2, [x23, #3]
    orr w1, w1, w2
    dmb sy
    cmp x1, #0x0e
    b.ne wait_cpu
    adr x0, mask
    bl send

    adr x0, vectors
    msr vbar_el1, x0
    isb
    mov x25, #0x08000000
    add x26, x25, #0x10, lsl #12
    mov w0, #1
    str w0, [x25]
    str w0, [x26]
    mov w0, #0xff
    str w0, [x26, #4]
    mov w0, #0x80
    strb w0, [x25, #0x41b]
    mov w0, #(1 << 27)
    str w0, [x25, #0x100]
    dsb sy
    mov x27, #0
    mrs x28, cntvct_el0
    mov x0, #10000
    msr cntv_tval_el0, x0
    mov x0, #1
    msr cntv_ctl_el0, x0
    isb
    msr daifclr, #2
3:  cbz x27, 3b
    mrs x1, cntvct_el0
    sub x1, x1, x28
    adr x0, ticks
    bl send
    mov x1, x27
    adr x0, irq
    bl send
    b done

secondary:
    adr x1, arrived
    mov x2, #1
    lsl x2, x2, x0
    // PSCI passes the CPU index as context in x0.
    strb w2, [x1, x0]
    dsb sy
    b park

timer_irq:
    ldr w27, [x26, #12]
    cmp w27, #27
    b.ne failed
    msr cntv_ctl_el0, xzr
    isb
    str w27, [x26, #16]
    dsb sy
    eret

// EL2 fixture. Enter EL1, take a synchronous HVC, then resume at EL1.
el2:
    adr x0, vectors
    msr vbar_el2, x0
    mov x0, #(1 << 31)
    msr hcr_el2, x0
    mov x0, #0x3c5
    msr spsr_el2, x0
    adr x0, lower
    msr elr_el2, x0
    mov x23, #0
    isb
    eret
lower:
    mrs x0, CurrentEL
    cmp x0, #4
    b.ne failed
    hvc #0x51
resumed:
    mrs x0, CurrentEL
    cmp x0, #4
    b.ne failed
    cmp x23, #0x51
    b.ne failed
    adr x0, trip
    mov x1, x23
    bl send
    b done
sync:
    mrs x0, esr_el2
    lsr x1, x0, #26
    cmp x1, #0x16
    b.ne failed
    and x23, x0, #0xffff
    mrs x0, elr_el2
    adr x1, resumed
    cmp x0, x1
    b.ne failed
    eret

done:
    adr x0, complete
    mov x1, x22
    bl send
    cmp x21, #1
    b.ne park
    // The guest picks SYSTEM_RESET on the first challenge, SYSTEM_OFF on the next.
    // The host supplies a fresh challenge with a different low bit after reset.
    movz x0, #0x8400, lsl #16
    movk x0, #9
    tbz x22, #0, 5f
    movk x0, #8
5:  hvc #0
failed:
    adr x0, error
    mov x1, #1
    bl send
park:
    wfi
    b park

send:
    ldrb w2, [x0], #1
    cbz w2, hex
    str w2, [x20]
    b send
hex:
    mov x3, #60
6:  lsr x2, x1, x3
    and w2, w2, #15
    add w4, w2, #48
    add w2, w2, #87
    cmp w4, #57
    csel w2, w4, w2, ls
    str w2, [x20]
    subs x3, x3, #4
    b.ge 6b
    mov w2, #10
    str w2, [x20]
    ret

.balign 2048
vectors:
.rept 5
    b failed
    .balign 128
.endr
    b timer_irq
    .balign 128
.rept 2
    b failed
    .balign 128
.endr
    b sync
    .balign 128
.rept 7
    b failed
    .balign 128
.endr
arrived: .quad 0
ready: .asciz "@ready="
nonce: .asciz "@nonce="
level: .asciz "@el="
mask: .asciz "@secondaries="
ticks: .asciz "@ticks="
irq: .asciz "@irq="
trip: .asciz "@roundtrip="
complete: .asciz "@done="
error: .asciz "@error="
