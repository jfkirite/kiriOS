# Offline UEFI install: GRUB without "(EFI BootNext)" entries (2026-12-09)

**Result: PASS.**

**What changed:** kiri-calamares-config **2026.12.08-7** adds `GRUB_DISABLE_BOOTNEXT: true` to the
installer's grubcfg defaults (`pkgs/kiri-calamares-config/grubcfg.conf`, owner decision 2026-12-09).
GRUB 2.16's `/etc/grub.d/31_efi_bootnext` (owned by Arch's `grub` 2:2.16-1) checks this switch
and exits at once (lines 33–35), so it adds no "(EFI BootNext)" entries. The first install from the Phase 6 ISO showed
7 firmware entries between the kiriOS entry and "kiriOS safety copies" ([install-uefi/install-uefi.md](install-uefi/install-uefi.md),
observation 1). Those were "UEFI Firmware Settings" plus 6 "(EFI BootNext)" entries.

**ISO:** `out/kiri/kirios-2026.12.09-x86_64.iso`, rebuilt with kiri-calamares-config -7 (see [iso.md](iso.md)).
It is 4,282,449,920 bytes, SHA-256 `8ac9a15860e0635e514e78bbe9573bc1b98eab8edd2e594688564f7ed61ebde7`.
The test key was used. Nothing was published.

**How it was run:** the same steps as install-uefi.md:
- `scripts/test-vm.sh … --uefi --offline --disk 40G --headless --monitor` (no network card).
- A new VM folder `~/kirios-vm/p6-bn-uefi/` (no other VM folder was touched).
- Driven with HMP `sendkey` / `screendump`.
- Installer: Erase disk, btrfs, Pacific/Rarotonga, en_NZ.
- Throwaway user `testu` with a throwaway password.
- Root checks ran in Konsole with `sudo`, and their output went to the serial log.

## Results

| Check | Result | Evidence |
|---|---|---|
| Offline install from the rebuilt ISO (Erase disk, btrfs, Rarotonga defaults) completes ("All done.") | PASS | `01`–`05` |
| **GRUB menu (UEFI) on the installed system:** `kiriOS Linux, with Linux linux-lts`, `UEFI Firmware Settings`, `kiriOS safety copies`. That is 3 lines, with **no "(EFI BootNext)" entries**. "kiriOS safety copies" is now line **3** (it was line 9) | PASS | `06-grub-menu-uefi.png`, `07-grub-safety-copies-selected.png` |
| "kiriOS safety copies" submenu lists the install snapshot `@snapshots/1/snapshot`, "kiriOS installed" | PASS | `08-grub-safety-copies-submenu.png`, `c1-root-checks.txt` (grub-btrfs.cfg, `snapper list`) |
| `/etc/default/grub` has `GRUB_DISABLE_BOOTNEXT='true'` (line 65, after `GRUB_BTRFS_SUBMENUNAME='kiriOS safety copies'`) | PASS | `12-konsole-etc-default-grub.png`, `c1-root-checks.txt` |
| `/boot/grub/grub.cfg`: the `31_efi_bootnext` section is empty (`### BEGIN` and `### END` only); entries are only the kiriOS entry, the fwsetup entry and the safety-copies submenu | PASS | `c1-root-checks.txt` |
| The firmware boot options still exist (`efibootmgr`: BootManagerMenuApp, EFI Firmware Setup, DVD-ROM, Misc Device, EFI Internal Shell, kiriOS). Only the GRUB menu lines are gone | as expected | `c1-root-checks.txt` |
| kiriOS splash at boot (`Theme=kirios`, `quiet splash` on the kernel command line) | PASS | `09-kirios-splash-boot.png`, `c1-root-checks.txt` |
| Login and desktop; `systemctl --failed` is empty; kiri-update 2026.12.09-15; grub 2:2.16-1; grub-btrfs 4.14-1; kiri-calamares-config correctly not on the target | PASS | `10`, `11`, `c1-root-checks.txt` |

"UEFI Firmware Settings" comes from `30_uefi-firmware`, which has no switch. It stays, as expected.

## Live ISO in legacy BIOS mode (headless)

This had not been checked for the Phase 6 ISO before.
- **How it was run:** `scripts/test-vm.sh … --bios --offline --headless --monitor`, with no disk, in a new folder `~/kirios-vm/p6-bn-bios-live/`. Screendumps were taken from 4 s to 130 s.

| Screenshot | What it shows |
|---|---|
| `20-bios-live-boot-menu.png` (8 s) | syslinux **kiriOS** boot menu with the vaka logo: "kiriOS live / install (x86_64, BIOS)", safe graphics, speech, Boot existing OS, Memtest86+, HDT, Reboot, Power Off. It shows "Automatic boot in 8 seconds" |
| `21-bios-live-60s.png` | Black screen while the session starts (the Plasma splash footer is visible) |
| `22-bios-live-desktop-90s.png`, `23-bios-live-desktop-130s.png` | **Live desktop**: the kiriOS ocean wallpaper, the "Install kiriOS" icon, the panel and the clock 09/12/2026. The desktop stays steady |

The serial log shows that the kernel and initramfs loaded from `/kirios/boot/x86_64/`. **Result: PASS.**

## Clean-up

- **Installed system:** it was shut down with `systemctl poweroff` from the session.
- **BIOS live VM:** it was stopped with an ACPI power-down, and then QEMU `quit` if it was still running.
- **Afterwards:** no qemu process was running.
- **Disk kept:** `~/kirios-vm/p6-bn-uefi/disk-uefi.qcow2` (6.5 GB).

The scratch driver scripts were reused from the install-uefi run, with the VM folder changed. They are not part of the repo.
