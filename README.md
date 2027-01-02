# ARM64 virtual platform qualification

Measure which features an ARM64 guest can use before choosing an operating system image or a hypervisor target. The [roadmap](docs/roadmap.md) and [three-project source review](docs/arm64-source-review.md) track the PiMox feasibility work.

[The Pectin CPU entry experiment](docs/pectin-entry.md) checks whether the pinned upstream assembly requires guest EL2.

Run **Actions → ARM64 qualification** on a reviewed branch. GitHub-hosted x86 Linux runners cross-compile independent firmware and CPU fixtures, then run a versioned QEMU virt machine under TCG. The guest has no network and no Apple software. No physical machine or live disk is required.

The **contract** job exercises invalid evidence, timeouts and cleanup. The **emulation** job measures EFI inventory across a small CPU and interrupt-controller matrix. A second payload checks EL2 transitions and, separately, a four-core guest timer, restart and shutdown. See the [qualification contract](docs/qualification.md).

Download the **arm64-observations** artifact and run `sha256sum -c SHA256SUMS` inside its extracted directory. Inspect the overall status and every run in results.json. A passing run describes only the recorded emulator configuration. KVM, PiMox, Apple OS eligibility and workload qualification require separate evidence.

The [ARM-2 storage test](docs/storage.md) boots two disposable overlays from one synthetic GPT disk, checks independent EFI and disk state across reset and reopens the first VM. Its **arm64-storage** artifact contains the report and checksum. The separate **arm64-handoff** artifact contains the four synthetic fixtures after successful hosted serial rehearsal. See the [handoff and operator checklist](docs/handoff.md).

[ARM-4 headless qualification](docs/arm4.md) adds a disposable Ubuntu kernel and BusyBox workload, pinned upstream component tests and a hosted Apple silicon launchd rehearsal. The public workflow accepts no customer media or machine credentials.
