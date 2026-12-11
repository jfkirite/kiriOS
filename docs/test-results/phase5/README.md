# Phase 5 test results: offline installation (2026-12-08)

ISO: `out/kiri/kirios-2026.12.08-x86_64.iso`, 4,429,561,856 bytes (4.43 GB, zstd test
build `KIRI_ISO_FAST=1`), sha256 `4ed888fdd0768a4be8161096d7ca76fae582c1f6c6ee3c7a5068ed5fd9b20d21`.
Built from the packages kiri-hwdetect 2026.12.08-2, kiri-calamares-config 2026.12.08-3,
kiri-branding 2026.12.08-2 (signed with the **test** key, not for release).

Design: docs/PHASE5-DESIGN.md.

## 1. ISO build: offline driver repository

`build-iso.sh` resolved the 4 sets from `kiri-hwdetect --package-sets` against the live
system and put **17 packages (855 MB)** in `kirios/repo` on the ISO. The self-test
(every set resolves from the offline repo alone; every package passes pacman's checksum
and signature checks) passed. The ISO is 4.43 GB, under the 6 GB target. A release
build (xz) will be smaller; it has not been measured yet.

## 2. `scripts/test-offline-repo.sh`: NVIDIA driver install with no network: 29/29

Runs the installer's real steps from the ISO (kiri-cleanup, then kiri-hwdetect-step)
against an unpacked copy of the live system, in a network namespace with only `lo`,
with fake PCI devices. Log: `logs/offline-test.log`.

| Case | Result |
|---|---|
| kiri-cleanup offline (new keyring) | pass |
| GTX 1080 (10de:1b80) | nvidia-580xx-dkms + utils installed, DKMS built `nvidia.ko` for 6.18.67-1-lts |
| RTX 2060 (10de:1e89) | switched to nvidia-open-lts + nvidia-utils, 580xx removed |
| Intel + GTX 1050 (8086:3e92 + 10de:1c8d) | 580xx + nvidia-prime + switcheroo-control, service enabled, open driver removed |
| After every step | offline-repo.conf and the kiri-offline database gone; nothing copied into the package cache; boot medium unmounted; `pacman -Dk` clean; step log has no warnings |

The only expected message is mkinitcpio's "failed to detect root filesystem": the test
target is a folder, not a mounted disk (a real install has a mounted root, and Calamares
runs initcpio afterwards).

## 3. Full installs in QEMU with no network card (`test-vm.sh --offline`)

| | UEFI (OVMF) | BIOS (SeaBIOS) |
|---|---|---|
| Live session, network icon shows no connection | yes (`u01-live`) | yes |
| Rarotonga / English (NZ) preselected | yes (`u03-location`) | yes |
| Partition plan | GPT, 300 MiB EFI + btrfs (`u06b`) | MBR, one btrfs, GRUB on /dev/vda (`b03-part`) |
| Install finished, offline | about 4 min (`u11-installing`) | about 4 min (`b06-done`) |
| Driver step in the install log | ran from the offline repo; nothing to install for the virtual GPU; no warnings | same |
| Offline leftovers on disk | none (no /etc/kiri, no kiri-offline db, no db.lck) | none |
| Installed system boots offline to login and desktop | yes (`u14-desktop`) | yes (`b07-login`) |
| cups.socket, cups.service, avahi-daemon, NetworkManager | all active; `lpstat -r`: scheduler running (`u15-konsole`) | all active (`b08-konsole`) |
| Failed systemd units | none | none |
| LibreOffice Writer opens, language English (New Zealand) | yes (`u17-writer`) | not repeated |
| New wallpapers installed (kiriOS + Lagoon, Maunga, Sunset Vaka, Tiare, Wayfinding Night) | yes | yes |

Test account in the VMs: `testu` (throwaway, VM only).

Notes:
- No printer queue exists until a printer is connected: by design (Phase 3), kiriOS adds
  no CUPS-PDF queue; apps print to PDF with their own "Print to file".
- The login screen screenshot right after typing the password (`u13-login-stale`) still
  showed the greeter: QEMU's screen capture was a frame behind. The session had logged in.

## Not covered

- **NVIDIA on real hardware.** QEMU cannot emulate NVIDIA GPUs. The offline driver install
  is proven by section 2 (real packages, real DKMS build, fake PCI IDs) but must still be
  checked on real GTX 9xx/10xx, RTX and hybrid laptops (docs/HARDWARE-TESTED.md).
- Booting from USB through Ventoy or with `copytoram`, where the boot medium may not be at
  `/run/archiso/bootmnt`. The installer then warns and installs without the NVIDIA driver
  (designed fallback, not yet tested).
- Release (xz) ISO size.
- First online update after an offline install (Phase 6).
