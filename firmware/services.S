// Test only, QEMU virt direct boot. x19 = UART, x20 = expected trap class,
// x21 = expected ELR, x22 = word echoed after all checks, x23 = IRQ count.
.section .text
.global _start
.macro mark value
    mov w8, #\value
    str w8, [x19]
    mov w8, #10
    str w8, [x19]
.endm
.macro trap ec, pc
    mov x20, #\ec
    adr x21, \pc
.endm
_start:
    mrs x0, CurrentEL
    mov x19, #0x09000000
    cmp x0, #8
    b.ne fail
    msr daifset, #15
    adr x0, upper_vectors
    msr vbar_el2, x0
    adr x0, lower_vectors
    msr vbar_el1, x0
    // AArch64, trap SMC, implementation-defined registers, ID group 1 and WFI.
    ldr x0, =((1<<31)|(1<<20)|(1<<19)|(1<<16)|(1<<13))
    msr hcr_el2, x0
    mov x0, #3
    msr cnthctl_el2, x0
    msr cntvoff_el2, xzr
    mrs x0, midr_el1
    msr vpidr_el2, x0
    mov x0, #0x80000000
    msr vmpidr_el2, x0
    isb
    mark 'R'
    mov x22, #0
    mov x3, #8
1:  ldr w0, [x19, #24]
    tbnz w0, #4, 1b
    ldrb w0, [x19]
    lsl x22, x22, #8
    orr x22, x22, x0
    subs x3, x3, #1
    b.ne 1b
    adr x0, lower
    msr elr_el2, x0
    mov x0, #0x3c5
    msr spsr_el2, x0
    eret
lower:
    mrs x0, CurrentEL
    cmp x0, #4
    b.ne fail
    mrs x0, cntpct_el0
    mrs x0, mpidr_el1
    tst x0, #0xff
    b.ne fail
    mark 'L'
    trap 0x16, after_call
    hvc #0x42
after_call:
    cbnz x20, fail
    mark 'H'
    trap 0x17, power
    mov w0, #0x84000000
power:
    smc #0
    cbnz x20, fail
    cbz w0, fail
    tbnz w0, #31, fail
    mark 'S'
    // Require both a group-1 ID trap and an implementation-defined
    // register trap. Neither returned value is consumed or synthesized.
    trap 0x18, id_read
id_read:
    mrs x4, revidr_el1
    cbnz x20, fail
    mark 'I'
    trap 0x18, impl_read
impl_read:
    mrs x4, S3_0_C15_C15_7
    cbnz x20, fail
    mark 'T'
    mov x23, #0
    trap 1, idle
idle:
    wfi
    cbnz x20, fail
    msr daifclr, #2
    isb
2:  cbz x23, 2b
    cmp x23, #1
    b.ne fail
    mark 'V'
    trap 0x16, after_start
    hvc #0x43
after_start:
    cbnz x20, fail
    adr x2, arrived
3:  ldar x1, [x2]
    cbz x1, 3b
    cmp x1, #0x76
    b.ne fail
    mark 'C'
    mov x3, #56
4:  lsr x0, x22, x3
    strb w0, [x19]
    subs x3, x3, #8
    b.ge 4b
    mov w0, #10
    str w0, [x19]
    trap 0x16, fail
    hvc #0x44
fail:
    mark 'X'
park:
    wfe
    b park

irq:
    add x23, x23, #1
    trap 0x16, ack
    hvc #0x45
ack:
    cbnz x20, fail
    eret

sync:
    mrs x9, esr_el2
    lsr x10, x9, #26
    cmp x10, x20
    b.ne fail
    mrs x11, elr_el2
    cmp x11, x21
    b.ne fail
    mov x20, #0
    cmp x10, #0x16
    b.eq hypercall
    // SMC, WFI and MRS trap on the instruction itself.
    add x11, x11, #4
    msr elr_el2, x11
    cmp x10, #0x17
    b.eq forward
    cmp x10, #1
    b.ne resume
    mrs x0, hcr_el2
    orr x0, x0, #(1<<4)
    orr x0, x0, #(1<<7)
    msr hcr_el2, x0
    b resume
hypercall:
    and x9, x9, #0xffff
    cmp x9, #0x42
    b.eq resume
    cmp x9, #0x45
    b.eq clear_irq
    cmp x9, #0x44
    b.eq shutdown
    cmp x9, #0x43
    b.ne fail
    ldr w0, =0xc4000003
    mov x1, #1
    adr x2, secondary
    mov x3, #0x76
    smc #0
    cbnz x0, fail
    b resume
clear_irq:
    mrs x0, hcr_el2
    bic x0, x0, #(1<<7)
    bic x0, x0, #(1<<4)
    msr hcr_el2, x0
    b resume
shutdown:
    ldr w0, =0x84000008
    smc #0
    b fail
forward:
    smc #0
resume:
    eret
secondary:
    mrs x1, CurrentEL
    cmp x1, #8
    b.ne park
    mrs x1, mpidr_el1
    and x1, x1, #0xff
    cmp x1, #1
    b.ne park
    adr x2, arrived
    stlr x0, [x2]
    b park
.ltorg
.balign 8
arrived: .quad 0
.balign 2048
upper_vectors:
.rept 8
    b fail
    .balign 128
.endr
    b sync
    .balign 128
.rept 7
    b fail
    .balign 128
.endr
.balign 2048
lower_vectors:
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
