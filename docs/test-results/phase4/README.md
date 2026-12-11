# Phase 4 test results: kiriOS ISO and installer (2026-12-08)

The ISO tested: `out/kiri/kirios-2026.12.08-x86_64.iso`
- 3,524,788,224 bytes (3.3 GiB);
- sha256 `e182126bbf7b1ab649c8e55730bcfb5bcd76fe10428a1c2523962c0a32a4ec22`;
- built with `KIRI_ISO_FAST=1 ./scripts/build-iso.sh`, i.e. squashfs zstd level 19. A release build uses xz and comes out smaller;
- installed from `repo/test`: calamares 3.4.3-2 and kiri-calamares-config 2026.12.08-2, plus the Phase 3 packages.

The VMs were QEMU/KVM, 40 GB virtio disk, driven through the QEMU monitor (`sendkey`, `screendump`). Every install ran with the ISO as its only source: nothing was downloaded.

## 1. Live ISO (`shots/`)

| Firmware | Result |
|---|---|
| UEFI (OVMF) | Boots to the kiriOS Plasma live desktop with autologin. The vaka wallpaper and the "Install kiriOS" icon are shown. |
| BIOS (SeaBIOS) | Same. |

## 2. Install, UEFI (`install-uefi/`)

The installer was started from KRunner (Alt+F2, "install kirios").

| Page | Preselected (nothing changed by hand) |
|---|---|
| Location | Pacific / Rarotonga; language and formats **English (New Zealand)** |
| Keyboard | **English (US)**, Default; model Generic 105-key PC |
| Partitions | Erase disk: GPT, 300 MiB EFI (FAT32), the rest **btrfs**, swap to a file |
| Users | Name, login and password typed; the computer name was filled in automatically |

Results:
- The install took about 3 minutes and ended with "All done".
- The installed disk boots through GRUB ("kiriOS Linux", plus a "kiriOS snapshots" submenu) to the Plasma login screen, and the test user logs in to the kiriOS desktop.

Checked in the installed system (`08-…`, `09-…`):
- no failed systemd units;
- `LANG=en_NZ.UTF-8`, VC keymap `us`;
- X11 layout `us,nz`, variant `,mao`, `grp:win_space_toggle`; the panel shows "us";
- `Pacific/Rarotonga (-10)`;
- root is `/dev/vda2[/@]` on btrfs;
- subvolumes `@ @home @cache @log @snapshots @swap`;
- snapper snapshot 1 "kiriOS installed" (important=yes);
- `pacman -Dk`: no database errors; 1127 packages installed;
- the kiri test key is in the pacman keyring;
- `calamares` and `kiri-live-overrides` are not installed;
- the Flathub remote is configured (system);
- the user is in `wheel`, `lp` and `scanner`.

Expected warning: pacman says the core/extra/kiri sync databases do not exist yet. They are downloaded the first time the machine goes online (Phase 5/6).

## 3. Install, BIOS (`install-bios/`)

The same defaults were preselected. The partition plan was an MBR (msdos) table with one bootable btrfs partition, and GRUB on `/dev/vda`. The disk boots to the login screen and desktop.

Checked: no failed units; root `/dev/vda1[/@]` btrfs; snapshot 1; `en_NZ.UTF-8`; `us,nz`; time zone −10.

## 4. Bugs found by the first install and fixed (`first-install-bugs/`)

The first install used ISO `05d436ad…`. Details are in `docs/PHASE4-DESIGN.md`, under "Findings from the first install test".

1. The locale was en_US instead of en_NZ. Fixed with a Calamares patch plus `countryLocaleFallback`.
2. The keyboard page preselected "custom". Fixed with a live `/etc/X11/xorg.conf.d/00-keyboard.conf`.
3. **The installed system did not boot:** GRUB reported "premature end of file" on a sparse `vmlinuz`. `kiri-cleanup` now writes `/boot/vmlinuz-*` with no holes.

   A reviewed check (workflow, 7 agents) confirmed that later kernel upgrades through pacman and mkinitcpio cannot bring the holes back. pacman never extracts files sparse, and mkinitcpio writes the initramfs as a stream.

## 5. Regression suites

Logs are in `logs/`.

| Suite | Result |
|---|---|
| `test-build-guards.sh` | **42/42** |
| `test-repo.sh` | **19/19** |
| `test-meta.sh` | **61/61** (58 before, plus 3 new checks that the ISO-only packages calamares, kiri-calamares-config and kiri-live-overrides are not pulled in by kiri-meta) |

The first meta run gave 57/58. That was a test bug, not a package bug. The `pacman -Qkk` check listed every `kiri-*` package in the repo, which now includes the ISO-only packages that are correctly not installed. The check now runs only on the installed kiri packages.

## Not covered (needs real hardware or a person)

- Clicking the desktop icon. QEMU monitor mouse commands do not reach this guest, so the installer was started from KRunner instead.
- The login-screen look. `plasma-login-manager` still shows Plasma's default wallpaper; kiriOS branding for it waits on decision D11.
- NVIDIA driver choice on real cards; Wi-Fi, sound, printers, scanners; suspend.
- The Plymouth splash in a real boot. The screenshots were taken after it.
- Encrypted installs. "Encrypt system" was left unticked.
