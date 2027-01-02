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
