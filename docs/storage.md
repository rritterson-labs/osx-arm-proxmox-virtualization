# ARM-2 storage qualification

Run **ARM64 qualification** on GitHub-hosted Ubuntu. The emulation job builds an independent AArch64 EFI guest, runs the storage checks and runs the ARM-1 matrix. After preparation, each suite can report failures independently. Download **arm64-storage** and run `sha256sum --strict -c storage.sha256` inside its extracted directory. Inspect `storage.json` for the overall status, failure stage, verified image, controls and boot observations. The checksum detects a damaged transfer. The Actions run identifies the producer.

## Image preparation

The [target and file writer](../qualification/media.py) accept a synthetic virtual disk for AArch64, AAVMF, EL1, GICv2, a 62.5 MHz timer and VirtIO block PCI on the pinned QEMU virt machine. Board media and firmware payloads are separate output types. A direct boot needs its own kernel or payload, entry assumptions, device tree and launch options. This suite refuses those combinations.

The Pectin-style adapter validates ordered byte extents. The Malum-style adapter requires one terminal event matching the verified disk, source revision and digest. Both use generated records. Upstream programs, their native data formats and Apple media remain outside this test. Keep these fixtures with the qualification suite until an image factory consumer needs this format.

The writer uses exclusive creation in private temporary storage. It fills a 48 MiB GPT disk with a 32 MiB EFI system partition and a scratch partition starting at LBA 69632. It verifies the entire disk against the expected byte layout, checks GPT integrity and leaves the base read-only. Image results include logical and allocated bytes, SHA-256 and the GitHub checkout commit. GPT identifiers and FAT timestamps can differ across builds. Image verification alone cannot establish that the guest booted.

## Acceptance

1. Check the block device and its PCI identity over QMP before running guest code. Reject a missing drive and VirtIO MMIO. Kill a separate emulator after its first confirmed write, reap it and discard its private files.
2. Start A and B sequentially. Each gets a qcow2 overlay referencing the same base and a copy of the clean EFI variable store. The [guest](../firmware/storage.c) must see the initial sector pattern and an absent test variable. It stores a unique even challenge in both locations, flushes the disk and reads both values back.
3. Issue a supervisor reset for each instance and require a QMP reset event. The odd challenge requests read-only verification. Check the marker from the previous boot independently of the new challenge. Verify the exception level, timer and GIC from guest observations.
4. Reopen A after B. Verify A still sees its own marker. After each normal launch, check the overlay structure and independently read the scratch sector from a temporary merged disk. Check the original base and EFI seed hashes. Require distinct files with distinct contents.
5. Combine a copy of A’s overlay with a copy of B’s EFI variables. Require the exact mismatch, including B’s marker. Any other failure invalidates the control. Remove the scratch directory before declaring success.

The QEMU interruption check covers cleanup after a flushed write. A separate writer test injects an interruption during synchronization. Neither establishes crash durability during a hardware power failure. The hosted tests exercise TCG and synthetic media only. PiMox, KVM and macOS need separate evidence.
