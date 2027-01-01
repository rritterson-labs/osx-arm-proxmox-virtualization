# ARM-4 headless qualification

## 1. Prove the observer on open inputs

The ARM headless qualification workflow builds a minimal system on hosted ARM Linux. APT supplies the Ubuntu generic kernel, modules and static BusyBox. The package filenames and SHA-256 digests record exactly what was used. Versions follow the archive, so a later build needs a new qualification. The builder extracts the Linux Image from the EFI container and builds a private initramfs and two 32 MiB ext4 roots. This direct-boot fixture needs a kernel and initrd alongside the disk.

The first boot must report a missing executable in response to a fresh challenge. Only that exact outcome allows the prepared correction. Two full copies of the fixed root must each start empty, return the count of primes through one million, save their own marker, reboot with a new boot ID, read back their marker and power off. The observer checks RTC agreement within 120 seconds and QMP accelerator, CPU count, reset and shutdown evidence. Each boot gets 90 seconds. The correction is prebuilt. Autonomous source editing and unattended job dispatch remain outside this test.

Only transfer a reviewed run. Verify the repository, event, tested merge revision and parents, run ID, artifact digests and exact member list. Extract ubuntu-arm-fixture under candidate in a clean checkout. Set GITHUB_SHA to the tested merge revision and GITHUB_RUN_ID to the run ID from trusted run metadata. With QEMU supporting virt-9.2, run one case at a time and archive headless-report.json after each.

| python3 -B -m qualification.headless mode | Purpose |
| --- | --- |
| tcg | Five boots on two emulated cores, GICv2, 1 GiB |
| kvm | Same sequence on an eligible ARM host with KVM required |
| restore | Linux hardware rehearsal with four emulated cores, EL2 exposed, GICv3, 4 GiB |
| pci | Same Linux rehearsal with GICv2 |

All cases use a modern VirtIO PCI disk, serial console and no NIC. The larger cases test one corrected root through reboot. They do not load a restore OS or prove an Apple driver works. QMP confirms the accelerator. Guest privilege transitions are measured separately in the ARM platform fixtures.

## 2. Use pinned upstream Malum with an adapter here

Use [ProjectMalum at db4b9f4](https://github.com/Cam396/ProjectMalum/tree/db4b9f42205ab2ce087280f680297f55176c7d7d). Keep the historical ARM qualification references intact. The new workflow checks out this separate commit without persisted credentials. A temporary copy of the interrupt test selects virt-9.2, TCG and no NIC. GPT, APFS and Linux image assembly tests exercise upstream code with synthetic inputs. Review dependency changes by full commit and rerun all tests. Keep the original licenses and third-party notices with any redistributed components.

The Linux producer supports regular-file output. Restrict any future adapter to new files in an empty scratch directory. Exclude the board installer, device writers, account creation and interactive launcher. Start with the upstream QEMU restore model, then separately qualify the PCI disk model. The restore script builds vma2_el2_qemu.bin and uses GICv3. The PCI experiment expects vma2_el2.bin and uses GICv2. No matching producer for that exact filename was identified. Verify memory layout, timer and interrupt compatibility before selecting a stub. Never substitute the Pi hardware stub by renaming it. A disk import alone cannot supply the direct-load inputs.

Keep [Pectin at 16b66d3](https://github.com/Cosmo/pectin/tree/16b66d3cb0c54562de380cceac16e0426f2d0c6f) as an independent comparator. Its preparation tool needs native Apple silicon and Xcode. The Ampere work remains a hardware comparison. A fork becomes useful if the project needs lasting upstream source changes. A subtree would copy a much larger board and driver tree into this repository and complicate updates. Neither is needed for the tests here.

## 3. Exercise the reporter and keep guest acceptance separate

On hosted Apple silicon, compile the Swift reporter, bootstrap a temporary user launchd job and remove it on exit. The observer checks the allocation, source revision, single-use challenge, host boot session UUID and a fixed Swift computation. Restart discards pending state. The file transport is confined to the hosted test. An actual guest needs an isolated serial transport, a trusted observer outside the VM and image provenance. Guest responses are operational evidence only.

Keep Apple media and derived binaries out of public Actions, releases and logs. Remaining gates include a supervised restore boot, independent persistent OS roots, isolated network and time tests, guest launchd readiness, reproducible Swift builds and tests across reboot and clones, and cleanup on interruption. Each OS build needs fresh evidence. No live runner approval follows from these checks.
