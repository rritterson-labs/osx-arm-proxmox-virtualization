// Standalone EL1 guest behind the Pectin power fixture. Only CPU0 is online.
.section .entry,"ax"
.global _start
_start:
    mrs x0, CurrentEL
    cmp x0, #4
    b.ne fail
    msr daifset, #15
    msr spsel, #1
    adr x0, vectors
    msr vbar_el1, x0
    isb
    // PSCI version must agree through HVC and trapped SMC.
    mov x0, #0x84000000
    hvc #0
    mov x16, #0x10000
    add x16, x16, #1
    cmp x0, x16
    b.ne fail
    mov x0, #0x84000000
    smc #0
    cmp x0, x16
    b.ne fail

    mov x20, #0x08000000
    add x21, x20, #0x10, lsl #12
    // Clear the existing target, then request routing of SPI 50.
    strb wzr, [x20, #0x832]
    dsb sy
    ldrb w0, [x20, #0x832]
    cbnz w0, fail
    mov x0, #0x77770000
    add x0, x0, #8
    mov x1, #50
    mov x2, #1
    hvc #0
    cbnz x0, fail
    ldrb w0, [x20, #0x832]
    cmp w0, #1
    b.ne fail
    mov w0, #1
    str w0, [x20]
    str w0, [x21]
    mov w0, #255
    str w0, [x21, #4]
    mov w0, #128
    strb w0, [x20, #0x432]
    mov w0, #(1 << 18)
    str w0, [x20, #0x104]
    mov w22, #0
    str w0, [x20, #0x204]
    dsb sy
    msr daifclr, #2
    isb
1:  cbz w22, 1b
    adr x0, ok
    bl emit
2:  ldr w0, [x2, #24]
    tbnz w0, #4, 2b
    ldrb w1, [x2]
    mov x0, #0x84000000
    cmp w1, #'R'
    b.ne 3f
    add x0, x0, #9
    hvc #0
    b fail
3:  cmp w1, #'S'
    b.ne fail
    add x0, x0, #8
    hvc #0
fail:
    adr x0, bad
    bl emit
4:  wfe
    b 4b
irq:
    cbnz w22, fail
    ldr w22, [x21, #12]
    cmp w22, #50
    b.ne fail
    str w22, [x21, #16]
    dsb sy
    eret
emit:
    mov x2, #0x09000000
5:  ldrb w1, [x0], #1
    cbz w1, 6f
    str w1, [x2]
    b 5b
6:  ret
ok: .asciz "PASS EL1 HVC SMC IRQ50\n"
bad: .asciz "FAIL\n"
.text
.balign 2048
vectors:
    .rept 5
    b fail
    .balign 128
    .endr
    b irq
    .balign 128
    .rept 10
    b fail
    .balign 128
    .endr
