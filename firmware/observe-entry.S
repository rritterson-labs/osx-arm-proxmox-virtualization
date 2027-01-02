// Raw QEMU virt prefix. No guest firmware, kernel or OS inputs.
// Record actual entry privilege, then enter the unmodified upstream test.
.text
.global _start
_start:
    mrs x3, CurrentEL
    mov x2, #0x09000000
    cmp x3, #8
    b.eq high
    cmp x3, #4
    b.ne fail
    msr daifset, #15
    msr spsel, #1
    adr x0, vectors
    msr vbar_el1, x0
    isb
    adr x0, low_msg
    bl emit
    b upstream_test
high:
    adr x0, high_msg
    bl emit
    b upstream_test

.balign 2048
vectors:
    .rept 4
    b fail
    .balign 128
    .endr
    b sync
    .balign 128
    .rept 11
    b fail
    .balign 128
    .endr
sync:
    mrs x0, elr_el1
    ldr x1, =expected_pc
    cmp x0, x1
    b.ne fail
    mrs x0, esr_el1
    lsr x0, x0, #26
    cbnz x0, fail
    adr x0, trap_msg
    b stop
fail:
    adr x0, fail_msg
stop:
    mov x2, #0x09000000
    bl emit
1:  wfe
    b 1b
emit:
    ldrb w1, [x0], #1
    cbz w1, 1f
    str w1, [x2]
    b emit
1:  ret
low_msg: .asciz "EL1\n"
high_msg: .asciz "EL2\n"
trap_msg: .asciz "UNDEFINED VBAR_EL2\n"
fail_msg: .asciz "UNEXPECTED\n"
