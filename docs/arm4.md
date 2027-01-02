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

The Linux producer supports regular-file output. Restrict any future adapter to new files in an empty scratch directory. Exclude the board installer, device writers, account creation and interactive launcher. The restore and PCI experiments use different virtual interrupt controllers and direct-load files. A disk import alone cannot supply those inputs. Limit reuse to the storage and platform tests. The upstream kernel translator disables cryptographic integrity checks. Exclude it from the build and launch process. Guest acceptance requires a supported boot path preserving those protections.

Keep [Pectin at 16b66d3](https://github.com/Cosmo/pectin/tree/16b66d3cb0c54562de380cceac16e0426f2d0c6f) as an independent comparator. Its preparation tool needs native Apple silicon and Xcode. The Ampere work remains a hardware comparison. A fork becomes useful if the project needs lasting upstream source changes. A subtree would copy a much larger board and driver tree into this repository and complicate updates. Neither is needed for the tests here.

## 3. Exercise the reporter and keep guest acceptance separate

On hosted Apple silicon, compile the Swift reporter, bootstrap a temporary user launchd job and remove it on exit. The observer checks the allocation, source revision, single-use challenge, host boot session UUID and a fixed Swift computation. Restart discards pending state. The file transport is confined to the hosted test. An actual guest needs an isolated serial transport, a trusted observer outside the VM and image provenance. Guest responses are operational evidence only.

Keep Apple media and derived binaries out of public Actions, releases and logs. Remaining gates include a supervised restore boot, independent persistent OS roots, isolated network and time tests, guest launchd readiness, reproducible Swift builds and tests across reboot and clones, and cleanup on interruption. Each OS build needs fresh evidence. No live runner approval follows from these checks.

## 4. Measure a clean build

The hosted Mac and an emulated Linux ARM guest build zlib 1.3.1 from 51b7f2abdade71cd9bb0e7a373ef2610ec6f9daf. Each does three clean builds with four Make jobs, runs the upstream example and verifies minigzip compression and decompression of 13,073,640 bytes of repeated source by byte comparison. The source corpus digest is checked before measurement. The host measures elapsed wall time at phase boundaries. Work includes compile, archive, link, test and round trip. Guest boot is reported separately. Provisioning, guest disk copying and teardown are excluded.

In a clean ARM Linux workspace with the pinned zlib checkout and the verified headless candidate, run bash bench/root.sh once, then python3 -B -m qualification.benchmark kvm tcg tcg-el1. The modes rotate across trials and use a fresh ext4 root each time. The default TCG profile exposes EL2. The other TCG profile disables it. KVM requires an eligible ARM host. Each uses four vCPUs, 4 GiB, GICv2, no NIC and host-side QMP checks. The hosted ARM job transfers the measured Linux guest to the hosted x86 job as a one-day artifact. It includes Ubuntu package versions for source lookup through [Ubuntu Launchpad](https://launchpad.net/ubuntu/+sources) and the baseline timings. The x86 job verifies the archive digest from the producer and checks every trial against the same three guest file hashes. Timing artifacts last seven days.

To repeat on another x86 host, use the same checkout and verified guest archive. Extract candidate/Image, candidate/initrd.gz, bench.raw and tcg.jsonl into a clean working directory with the qualification package. Run `python3 -B -m qualification.benchmark tcg > x86.jsonl` and then `python3 -B -m qualification.compare`. Record the host CPU and QEMU version separately. The speed ratio divides ARM host time by x86 host time.

Compare identical guest bytes on the same host for the accelerator effect. The hosted Mac uses native Clang and the platform linker. Linux uses GCC and static linking. The two hosted environments give context for this specific C workflow. They cannot predict Swift, Xcode, macOS guest performance or aggregate runner throughput.
