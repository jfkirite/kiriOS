# Phase 6 ISO build and checks (2026-12-09)

> **Moved 2026-12-09 18:22:** this ISO is now `out/phase6/kirios-2026.12.09-x86_64.iso` (same file, same SHA-256), because the Phase 7 build writes the same file name to `out/kiri/` (docs/test-results/phase7/iso.md).

This is the final Phase 6 ISO, built with the review fixes (kiri-update -15). It was **rebuilt at 15:12 with kiri-calamares-config -7** (`GRUB_DISABLE_BOOTNEXT`, see [install-uefi-bootnext.md](install-uefi-bootnext.md)); the first build of this file had -6.
It is signed with the throwaway **test** key and built from `repo/test`. It was never
published.

## The ISO

| | |
|---|---|
| File | `out/kiri/kirios-2026.12.09-x86_64.iso` (checksum in `out/kiri/kirios-2026.12.09-x86_64.iso.sha256`) |
| Size | **4,282,449,920 bytes** (4.28 GB, under the 6 GB limit) |
| SHA-256 | `8ac9a15860e0635e514e78bbe9573bc1b98eab8edd2e594688564f7ed61ebde7` (rebuild with kiri-calamares-config -7, 2026-12-09 15:12) |
| Build | `./scripts/build-iso.sh` in kiriOS mode (default repo `repo/test`, **xz**, not `KIRI_ISO_FAST`), archiso 92-1 on the WSL2 builder `kirios-build`. The rebuild took 10 min 39 s and exited with 0, and the offline driver repo self-test passed (17 packages, 855 MB). Log: `logs/iso/build-iso-bootnext.log`. The first build (13:55, kiri-calamares-config -6) had the same size, SHA-256 `4a355288fe69206db0bf07ddcfb82bac4a15443cc12d216609968b1724d42add`, and took 10 min 22 s (`logs/iso/build-iso.log`) |
| Live system | 1146 packages. `airootfs.sfs` is xz-compressed with 1 MiB blocks and is 3,263,148,032 bytes. Kernel: linux-lts 6.18.67-1 |
| Offline driver repo | `kirios/repo`: 17 packages (38 files with signatures and DB), 855 MB. The build's self-test passed |

This build replaced the earlier `kirios-2026.12.09` file from 08:27, which was a zstd test build
(`KIRI_ISO_FAST`) with kiri-update -14 and kiri-calamares-config -5 and was 4,442,722,304 bytes.

## Package versions on the live system

I read these from `var/lib/pacman/local/` in `airootfs.sfs` with `unsquashfs -l`. Every
version matches the newest PKGBUILD in `pkgs/` and the file in `repo/test`.

| Package | Version |
|---|---|
| kiri-update | **2026.12.09-15** |
| kiri-update-policy | **2026.12.09-2** |
| kiri-cache-server | **2026.12.09-2** |
| kiri-branding | **2026.12.08-2** |
| kiri-calamares-config | **2026.12.08-7** (rebuild; its `grubcfg.conf` in the squashfs has `GRUB_DISABLE_BOOTNEXT: true`; -6 in the first build) |
| kiri-desktop-defaults | 2026.12.08-3 |
| kiri-hwdetect | 2026.12.08-3 |
| kiri-meta | 2026.12.08-7 |
| kiri-keyring / kiri-mirrorlist / kiri-live-overrides / kiri-pacific-defaults / kiri-printing | 2026.12.08-1 |
| kiri-office | 2026.12.08-2 |
| calamares | 3.4.3-2 |
| plymouth | 26.134.222-3 |

`pkgs/kiri-update-policy/PKGBUILD` was edited after -2 was built. Only its comments changed
(see HANDOFF), so the package contents are the same and it was not rebuilt.

## Plymouth theme (review finding 3a)

- **Live ISO:** all 9 boot entries carry `plymouth.splash=kirios`. That is 3 in
  `boot/grub/grub.cfg` (UEFI), 3 in `boot/grub/loopback.cfg` and 3 in syslinux (BIOS), along
  with `copytoram=n cow_spacesize=50%`. `/etc/plymouth/plymouthd.conf` is left as Arch ships
  it, with every line commented out, so the setting comes only from the kernel parameter. The
  live boot is a text boot (no `splash`), so no graphical splash is expected in the live
  session (screenshot `uefi-35s.png`).
- **Theme files:** `usr/share/plymouth/themes/kirios/` (from kiri-branding) holds
  `kirios.plymouth` (`Name=kiriOS`, `ModuleName=two-step`) and the PNGs.
- **Installed systems:** `/etc/calamares/settings.conf` defines and runs
  `shellprocess@kiri_plymouth` (`shellprocess_kiri_plymouth.conf`). The step script
  `/usr/lib/kiri-calamares/kiri-plymouth` sets `THEME=kirios` with
  `plymouth-set-default-theme` and then checks the result.
- No offline install was run from this ISO. review-15.md and its screenshots
  `review-15/01`, `02` show that the installer step shows the splash on an installed system.

## test-offline-repo.sh: 29/29 PASS

`./scripts/test-offline-repo.sh out/kiri/kirios-2026.12.09-x86_64.iso` ran with no network
and took 2 min 25 s:

- kiri-cleanup ran offline.
- **GTX 1080 → 580xx:** DKMS built nvidia.ko for the ISO kernel.
- **RTX 2060 → nvidia-open-lts**, and the 580xx driver was removed.
- **Intel + GTX 1050 → 580xx + nvidia-prime + switcheroo-control.**
- After each step: the offline config and DB were gone, nothing was copied into the target's
  package cache, and `pacman -Dk` was clean.

Logs: `logs/iso/test-offline-repo.log` (summary) and `logs/iso/offline-test-full.log`.

## QEMU UEFI boot (headless)

I ran `scripts/smoke-vm.sh` (which calls `scripts/test-vm.sh --uefi --monitor`, with 6 GB RAM
and 4 CPUs) with `KIRI_VM_DIR=~/kirios-vm/p6-iso`, so the Phase 5 disks and UEFI variables
were not touched. It took screendumps at 3–240 s, and the VM was stopped afterwards.

| Screenshot | What it shows |
|---|---|
| [iso/uefi-3s.png](iso/uefi-3s.png) | OVMF firmware: "Start boot option" |
| [iso/uefi-6s.png](iso/uefi-6s.png) | **Boot menu (GRUB 2.16)**: "kiriOS live / install (x86_64, UEFI)", safe graphics, speech, Memtest86+, UEFI Shell, firmware settings, shutdown, restart. 15 s countdown. `uefi-10s`/`uefi-20s` show the same menu |
| [iso/uefi-35s.png](iso/uefi-35s.png) | Text boot (systemd units), as intended for the live session |
| [iso/uefi-60s.png](iso/uefi-60s.png) | Black screen while the login manager starts |
| [iso/uefi-90s.png](iso/uefi-90s.png) | **Live desktop**: kiriOS ocean wallpaper with the vaka, the "Install kiriOS" desktop icon, panel with launcher, Settings, Discover, Dolphin and Firefox, and the clock at 09/12/2026 (NZ date format). `uefi-130s`/`180s`/`240s` show the same, steady |

**Result: PASS.** The ISO builds with xz, carries the Phase 6 packages and the review fixes,
passes the offline driver-repo test, and boots under UEFI to the kiriOS live desktop.

**Not done in that first run:**
- a BIOS boot. It was done later on the rebuild; see the section below.
- an offline install. Later installs: `install-uefi/`, `install-bios/`, and `install-uefi-bootnext.md` from the rebuild.

## Rebuild with kiri-calamares-config -7 (2026-12-09 15:12)

The only change is kiri-calamares-config **2026.12.08-7**, which adds `GRUB_DISABLE_BOOTNEXT: true` to the installer's grubcfg defaults. I read the versions again from the squashfs, and every other version in the table above is unchanged. Other details of the rebuild:
- calamares 3.4.3-2, grub 2:2.16-1, grub-btrfs 4.14-1, plymouth 26.134.222-3.
- `airootfs.sfs` is still xz with 1 MiB blocks and is 3,263,148,032 bytes.
- `plymouth.splash=kirios` is still on 3 + 3 + 3 boot entries.

Results from the rebuilt ISO (all PASS):
- **Offline UEFI install:** the GRUB menu has no "(EFI BootNext)" entries, and "kiriOS safety copies" is line 3. See [install-uefi-bootnext.md](install-uefi-bootnext.md).
- **Legacy BIOS boot of the live ISO (headless, first time for the Phase 6 ISO):** the syslinux kiriOS menu, then the live desktop. Screenshots `install-uefi-bootnext/20`–`23`.

`test-offline-repo.sh` was not run again, because the driver repo and kiri-hwdetect did not change. The build's own self-test passed.
