# ARM-3A hosted rehearsal and private operator handoff

Use **ARM64 qualification** on a reviewed revision. Hosted Linux launches QEMU directly with a private chardev socket, a serial0 UART and PVE-style VirtIO identifiers. Each eligible image and direct payload is exercised again through the same observer used for the later private test. The hosted supervisor independently checks QMP events and the merged storage marker. This rehearses the serial path only. Proxmox management, target firmware, KVM and real device support remain untested.

## Retrieve the fixtures

1. Require successful contract and emulation jobs on the intended commit. Download **arm64-handoff**, **arm64-observations** and **arm64-storage** from the same run. Treat pull request artifacts as untrusted until the code and run have been reviewed. Checksums establish integrity only.
2. In a fresh, unprivileged directory extract the handoff. Confirm there are exactly the four files below plus manifest.json and SHA256SUMS. Run `sha256sum --strict -c SHA256SUMS`. Compare the run number (GitHub run ID) and revision with the reports. Pull request runs record the GitHub merge SHA. Compare storage.raw against image.sha256 in storage.json and the other files against images in results.json.
3. Retain the original media read-only. Ship no hosted firmware, writable overlays, credentials, or EFI stores. Stage verified copies privately only after explicit target approval.

| Observer fixture | File | Required launch |
|---|---|---|
| efi | esp.img | AAVMF inventory, EL1, one CPU, GICv2 |
| storage | storage.raw | AAVMF GPT, EL1, one CPU, GICv2, exact 48 MiB virtual size |
| smp | probe.bin | Direct kernel load, EL1, four CPUs, GICv2, PSCI |
| el2 | el2.bin | Direct kernel load, EL2, one CPU, GICv3, virtualization on under TCG |

Never write these files onto physical media. The direct payloads require the pinned virt board layout. Do not use them as disks.

## Later private trial, approval required

Start with the inventory EFI case. Verify current memory and storage headroom, identify an unused VMID and record ownership, creation time and every disposable volume ID. Create only a top-level, non-HA ARM64 VM on the approved node with autostart off, 512 MiB RAM, one vCPU, no network, no passthrough, serial0 set to socket, standard ARM OVMF and an independent persistent EFI volume. Use a disposable copy of the inventory disk on virtio0, first in boot order. Verify effective launch parameters before starting. Require virt-9.2, Cortex-A76, GICv2, virtualization off and explicit TCG for reference parity. If PVE cannot express the profile, stop and record the difference.

On the same host, run from the reviewed source checkout using Python 3.11 or newer. Set VMID to that verified disposable instance. Close any competing console. Confirm the serial socket in the generated command matches the [PVE serial mapping](https://github.com/proxmox/qemu-server/blob/master/src/PVE/QemuServer.pm#L3156-L3165) at /var/run/qemu-server/VMID.serial0. Start the observer immediately before powering on. It waits up to 30 seconds for the socket and 90 seconds per challenge.

```sh
python3 -B -m qualification.observe --vmid "$VMID" --fixture efi
```

This sends challenge bytes and must only be used with known disposable fixtures. Fixture IDs prevent accidental protocol mix-ups. They cannot authenticate a guest or distinguish two instances of the same fixture. If readiness was missed, stop the trial and retry with a fresh fixture. Never send arbitrary commands to the serial port.

- Require serial_complete and a fresh matching nonce. Capture effective accelerator, QMP query-kvm, firmware, vCPU count, device mapping and reset origin independently using authorized host facilities. Serial success cannot prove them. The EFI probe parks after completion, so stop the disposable VM through PVE.
- For storage repeat with a fresh disk copy and private EFI volume, selecting storage. At reset_required issue one supervisor reset to this VM only. Require the second challenge to recover both original markers. Keep one observer connected through reset. Repeat sequentially for B, compare distinct markers, then check isolation and cleanup. Storage expects the hosted 62.5 MHz timer. Measure inventory first and record a different timer as a profile mismatch.
- Later KVM comparison requires CPU host, explicit KVM and observed enabled KVM. Reject fallback. Record guest EL2 as unsupported where nested virtualization is unavailable. Use EL2 direct load only for a separately approved TCG test. SMP requests its own reset and shutdown. A direct load must use a validated board layout, with no EFI disk or guest network.
- On success, timeout or interruption stop only the owned VM after rechecking ownership. Confirm no process still uses its disks. Delete only the recorded disposable VM and its private disks and EFI volume. Check inventory, remaining volumes and base hashes. If ownership or cleanup is uncertain, leave resources isolated and report the discrepancy. Keep observations private.
