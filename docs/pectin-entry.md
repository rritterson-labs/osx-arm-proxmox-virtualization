# Pectin CPU entry experiment

**Decision.** The pinned Pi entry path requires EL2 even after removal of the interrupt relay. An EL1-only guest cannot execute this path unchanged.

[The packer](https://github.com/Cosmo/pectin/blob/16b66d3cb0c54562de380cceac16e0426f2d0c6f/kernel/pack.py#L660-L671) links the same CPU assembly used by [the standalone frame test](https://github.com/Cosmo/pectin/blob/16b66d3cb0c54562de380cceac16e0426f2d0c6f/tests/cpu/entry.S#L10-L16). The shared primary and secondary setup [writes VBAR_EL2](https://github.com/Cosmo/pectin/blob/16b66d3cb0c54562de380cceac16e0426f2d0c6f/kernel/shim/cpu.S#L8-L22) before reaching the C handlers. [Direct interrupt delivery](https://github.com/Cosmo/pectin/blob/16b66d3cb0c54562de380cceac16e0426f2d0c6f/docs/runtime.md#interrupt-delivery) describes a later phase.

## Repetition and controls

The entry workflow pins the upstream checkout and compiles only CPU entry, frame tests and test handlers. It uses the Pi preprocessor flag and a 64 KiB relocation for a separate diagnostic prefix. The observer reads CurrentEL first. At EL1 it installs an exception recorder that stops without resuming. It reports the expected fault only for a synchronous undefined instruction at the unique vector register write located by disassembly. A different exception, a launch failure or silence fails the experiment.

| Mode | Measured entry | Required observation in each of three independent processes |
| --- | --- | --- |
| tcg-el2 | EL2 | Upstream frame test passes |
| tcg-el1 | EL1 | Undefined instruction at the VBAR_EL2 write |
| kvm | EL1 | Same undefined instruction on the tested EL1-only ARM host |

Hosted CI exercises the TCG pair. On an authorized ARM host with the same pinned checkout, run bash scripts/pectin-entry.sh and python3 -B -m qualification.entry tcg-el2 tcg-el1 kvm. Compare the reported binary SHA-256 to the hosted build. The harness checks active KVM through QMP and supplies one CPU, 512 MiB RAM, GICv2, serial and no NIC or disks. A green negative control confirms a reproduced incompatibility. On a different host exposing EL2 this expectation would need reassessment.

The fixture does not boot an OS, test the board firmware or claim that all possible ARM guests require EL2. It measures the prerequisite for this particular entry path. No Apple files or kernel translator are involved.

## TCG runtime qualification

After entry, the same workflow checks the pinned Pectin EL2 CPU assembly and C runtime with three separate EL1 test guests. The tests use four emulated Cortex-A76 CPUs on virt-9.2 with GICv2, 512 MiB and no NIC or disk. Each runs three times in a fresh process. The monitor verifies TCG, vCPU count, serial results and process termination. Only the test guests and Pectin shim run. Host CPUs, power controls and firmware receive no guest power commands.

| Case | Evidence and boundary |
| --- | --- |
| route | An independent EL1 guest compares PSCI version responses through HVC and SMC. With only the primary online, it clears the target mask, asks EL2 to route SPI 50 and verifies its target. It sets the GIC pending bit and requires an EL1 interrupt, acknowledgement and end of interrupt. It repeats after a guest reset. QMP must see a guest reset and guest shutdown in order. |
| sleep | Upstream sleep.c exercises secondary CPU on/off, rejected requests, 200 suspend cycles, an RTC alarm, pending and early wake sources, watchdog register simulation and interrupt state. Many cycles wake immediately. |
| deep | Upstream deep_sleep.c uses an emulated EL3 monitor with secure=on. It checks interrupt target, priority, trigger, serial and CPU restoration, concurrent core transitions, early wake and refused suspend. The monitor stands in for secure firmware. |

Run bash scripts/pectin-power.sh after checking out the same pinned sources under pectin. Then run python3 -B -m qualification.power. Input SHA-256 checks cover the selected source files. The two address changes applied to a temporary copy for deep sleep follow the upstream QEMU fixture. The workflow publishes JSON lines with per-process image hashes and elapsed times. Native and cross compilers can produce different binaries.

These are whole-machine TCG tests. They establish behavior of the tested EL2 operations on the virtual platform. They do not measure a complete OS, physical sleep, PCI interrupt generation or a mixed KVM/TCG execution mode.

## Instruction correctness

The same pinned tree supplies three additional standalone Cortex-A76 fixtures. They enter EL1 directly, with GICv2 and 128 MiB, matching the memory range assumed by the device test. Each exact upstream success message must appear alone, with a clean observer-controlled exit, three times. Each run measures elapsed time from QMP continue through the serial result. These timings include test setup in the guest and are unsuitable for predicting CI throughput.

- The single-core fast path checks undefined instruction handling against reference arithmetic and register state.
- The four-core arithmetic subset checks unaligned atomics, page transitions, complex arithmetic and concurrent execution. It explicitly omits the signed-load substitution subtest. It is not the entire upstream suite.
- The device-memory fixture distinguishes ordinary memory from addresses outside RAM and verifies rejected operations leave guest state unchanged.

The workflow records hashes, core counts and timings in instructions.jsonl. These fixtures use no Apple media, kernel translation pipeline, or network.

A fourth standalone fixture uses 1 GiB to check panic-record retention and watchdog marker handling in synthetic RAM. The native Apple silicon comparison runs the pinned CPU interface script with Clang. It checks platform semantics, flag and rounding behavior, complex arithmetic, x86 floating-point behavior when FEAT_AFP is exposed, and instruction substitution parity on synthetic Rosetta test data. Hardware skips are reported separately. This does not run an Intel application.

### Native reference discrepancy

The pinned native flag test disagreed with Apple silicon on FJCVTZS for a positive subnormal double when flush-to-zero was enabled. Both produced zero and the input-denormal flag. Hardware also set the Z bit. The workflow preserves the original test result, recognizes only the recorded mismatch, and tests a [candidate change](../experiments/fjcvtzs.patch) in a temporary header. The candidate follows the sign of the flushed zero for the exactness bit. The hosted reference checked 6,258,000 flag and rounding cases with that header. Neither the pinned checkout nor the guest fixtures receive the patch.

A separate Linux adaptation of x86_float.c reports the ARM hardware capability vector and verifies that both FPCR.AH and FPCR.NEP can be set and restored before the comparison. It requires an unsupported-feature result for Cortex-A76 and checks the alternate floating-point comparison under QEMU's max CPU. This is a software comparison, so any native hardware skip remains a coverage gap.
