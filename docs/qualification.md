# Qualification contract

The [fixture manifest](../qualification/inputs.json) fixes the machine, CPU model, memory and reviewed upstream references. No upstream project is downloaded. The hosted job verifies the Ubuntu release packages for Clang, LLD and AAVMF before extraction. Dependencies and QEMU use the runner's signed archive updates. Record the emulator version separately from the versioned machine type.

From the repository root on a clean disposable Ubuntu 26.04 x86-64 runner, the workflow runs the following commands.

```sh
python3 -B -m unittest discover -s tests -v
bash scripts/prepare.sh
python3 -B -m qualification.run
(cd reports && sha256sum --strict -c SHA256SUMS)
```

Only package preparation uses sudo. Use an empty build and report destination each time. Keep private paths and credentials outside the checkout. No input images are accepted. The EFI fixture is read-only FAT media attached via VirtIO PCI. Each launch has a private variables file and monitor socket. Direct fixtures use the synthetic board's device tree to check UART and interrupt controller layout before launch.

## Evidence

Schema 1 uses ASCII records on serial with an @ marker, field name, equals sign and 16 lowercase hexadecimal digits. The first record is ready with schema 1. The host replies with a fresh challenge after observing readiness. The guest returns nonce, fixture-specific observations in [protocol order](../qualification/protocol.py), and done with the same challenge. Sequence errors, conflicting values, panic, incomplete output, missing reset or deadline expiry invalidate an attempt. Challenges distinguish runs and do not authenticate an untrusted guest.

The host separately observes the vCPU count, KVM state and reset origin through QMP. Only TCG is configured. EFI boots receive a supervisor reset. The EL2 fixture enters EL1, handles a synchronous exception at EL2 and verifies control returns to EL1. The SMP fixture requests a PSCI reboot followed by power off. The first and second challenge have distinct low bits to select those operations. Do not infer timer delivery or guest reboot from an EFI prompt.

Reports include input and fixture hashes, the requested topology, cold start index, observed accelerator, per-boot observations, reset and shutdown evidence where applicable, elapsed time and failure category. Raw serial stays out of artifacts. Checksums detect damaged transfer. Failures before report creation appear only in the Actions job log.
