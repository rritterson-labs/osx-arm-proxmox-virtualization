# Qualification contract

The [fixture manifest](../qualification/inputs.json) fixes the machine, CPU model, memory and reviewed upstream references. No upstream project is downloaded. The hosted job verifies the Ubuntu release packages for Clang, LLD and AAVMF before extraction. Dependencies and QEMU use the runner's signed archive updates. Record the emulator version separately from the versioned machine type.

From the repository root on a clean disposable Ubuntu 26.04 x86-64 runner, the workflow runs the following commands.

```sh
python3 -B -m unittest discover -s tests -v
bash scripts/prepare.sh
python3 -B -m qualification.storage
(cd storage-reports && sha256sum --strict -c storage.sha256)
python3 -B -m qualification.run
(cd reports && sha256sum --strict -c SHA256SUMS)
python3 -B -m qualification.handoff
(cd handoff && sha256sum --strict -c SHA256SUMS)
```

Only package preparation uses sudo. Use an empty build and report destination each time. Keep private paths and credentials outside the checkout. No input images are accepted. The EFI fixture is read-only FAT media attached via VirtIO PCI. Each launch has a private variables file and monitor socket. Direct fixtures use the synthetic board's device tree to check UART and interrupt controller layout before launch.

## Evidence

Schema 1 uses ASCII records on serial with an @ marker, field name, equals sign and 16 lowercase hexadecimal digits. The first ready record encodes schema 1 and the fixture ID. Expect 0x101 for inventory, 0x102 for storage, 0x103 for EL2 and 0x104 for SMP. Older generic ready records are rejected before sending any challenge. The host replies with a fresh challenge after observing readiness. The guest returns nonce, fixture-specific observations in [protocol order](../qualification/protocol.py), and done with the same challenge. Sequence errors, conflicting values, panic, incomplete output, missing reset or deadline expiry invalidate an attempt. Challenges distinguish runs and do not authenticate an untrusted guest.

The host separately observes the vCPU count, KVM state and reset origin through QMP. Only TCG is configured. EFI boots receive a supervisor reset. The EL2 fixture enters EL1, handles a synchronous exception at EL2 and verifies control returns to EL1. The SMP fixture requests a PSCI reboot followed by power off. The first and second challenge have distinct low bits to select those operations. Do not infer timer delivery or guest reboot from an EFI prompt.

Reports include input and fixture hashes, the requested topology, cold start index, observed accelerator, per-boot observations, reset and shutdown evidence where applicable, elapsed time and failure category. Raw serial stays out of artifacts. Checksums detect damaged transfer. Failures before report creation appear only in the Actions job log.

## Acceptance checks

The expected matrix contains eight fresh launches and fifteen challenged boots. The EL1 GICv2 single-core EFI baseline runs three times. Each EFI case repeats after a supervisor reset. The direct EL2 probe runs once. The four-core EL1 probe boots twice within one launch. The report validator checks observations and lifecycle origins against each case. The workflow records the GitHub checkout revision and run ID.

Two extra launches exercise the failure paths. A paused emulator must time out and be reaped. A dedicated EL2 payload started with virtualization disabled must report EL1 and stop before attempting the transition. These controls cannot replace any positive case. An unexpected mismatch in the main matrix fails qualification.

Clang, LLD, libclang-cpp, libLLVM and firmware packages are checked against the manifest. The compiler uses the extracted LLVM libraries. Other runtime dependencies and QEMU follow the runner archive. The input hashes describe this build, including the FAT image's creation metadata. Byte-for-byte reproduction of the filesystem is outside this test.

See the [ARM-3A serial rehearsal](handoff.md) for the separate handoff artifact and limits of serial-only observations.

## Physical SMP comparison

The direct EL1 probe starts with address translation disabled. On a physical KVM host the original shared exclusive-store loop timed out, although it passed under TCG. The probe now gives each secondary a separate byte, cleared by the primary before CPU_ON. CPU 1 writes 2, CPU 2 writes 4 and CPU 3 writes 8. The primary combines all three bytes and requires exactly 14 on both boots. Keep the timer interrupt, reset and shutdown checks intact. A timeout alone cannot identify the failing instruction.

Compare accelerators using separate launches. Record the guest counter frequency for each profile before selecting a storage test. Keep the hosted timer requirement unchanged. For performance comparisons record MMU and cache state alongside elapsed time. A bare-metal loop with translation disabled is a poor proxy for application performance.
