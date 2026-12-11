# Phase 6 final ISO: offline UEFI install (2026-12-09)

ISO: `out/kiri/kirios-2026.12.09-x86_64.iso` (4,282,449,920 bytes, the final Phase 6 ISO from
`../iso.md`). VM: `KIRI_VM_DIR=~/kirios-vm/p6-final-uefi` (new folder, new 40 GB disk, fresh OVMF vars),
`scripts/test-vm.sh … --uefi --offline --disk 40G --headless --monitor …/mon.sock`, so **no network
card** (`-nic none`) and the default std VGA. Driven only with QEMU HMP `sendkey` and `screendump`.
Command output came through the guest's `/dev/ttyS0` (QEMU serial log) or from Konsole screenshots.

Throwaway test account (VM only): user `testu`, password `kiritest6u`.

## Install

| Step | Result | Evidence |
|---|---|---|
| Live session boots offline, network icon shows no connection | yes | `01-live-offline.png` |
| Installer: Pacific/Rarotonga, English (New Zealand) preselected | yes | `02-location-rarotonga.png` |
| Erase disk: GPT, 300 MiB EFI (FAT32) + 39.71 GiB btrfs, swap to file | yes | `03-partitions-erase-btrfs.png`, `04-summary.png` |
| Install finished with no network | yes, about 10 min (14:14 to 14:24; the xz squashfs is slower than Phase 5's zstd) | `05-installing.png`, `06-install-done.png` |

## Installed system (first boot, then a second boot)

| Check | Result | Evidence |
|---|---|---|
| GRUB normal entry "kiriOS Linux, with Linux linux-lts" | PASS | `07-grub-first-boot.png`, grub.cfg line 98 in `c1-root-checks.txt` |
| Boot splash is the kiriOS vaka theme, not the Arch logo (both boots) | PASS | `08-splash-first-boot.png`, `15-splash-second-boot.png` |
| `grep -v ^# /etc/plymouth/plymouthd.conf` → `[Daemon]` `Theme=kirios`; `plymouth-set-default-theme` → `kirios` | PASS | `c1-root-checks.txt` |
| `lsinitcpio /boot/initramfs-linux-lts.img \| grep themes/kirios` → theme dir, `kirios.plymouth`, 24 throbber frames, watermark | PASS | `c1-root-checks.txt` |
| Kernel command line `… rootflags=subvol=@ quiet splash loglevel=3` | PASS | `c1-root-checks.txt` |
| `snapper -c root list`: snapshot 1 "kiriOS installed", `important=yes`, 14:19:06 | PASS | `c1-root-checks.txt` |
| GRUB submenu named **"kiriOS safety copies"** (already on the first boot), containing the install snapshot `@snapshots/1/snapshot` | PASS | `13-grub-safety-copies-entry.png`, `14-grub-safety-copies-submenu.png`, `/boot/grub/grub-btrfs.cfg` in `c1-root-checks.txt` |
| No `/etc/kiri/offline-repo.conf`; no `kiri-offline` in `pacman.conf` or `pacman.d/` | PASS (`/etc/kiri` has only `pacoloco.yaml`, `update.conf`) | `c1-root-checks.txt`, `16-second-boot-checks.png` |
| `pacman.conf`: `[core]`, `[extra]`, `[kiri]` in that order, online mirrorlists | PASS | `c2-state-checks.txt` |
| `systemctl --failed` empty (system and user), first and second boot | PASS | `c1-root-checks.txt`, `c2-state-checks.txt`, `16-second-boot-checks.png` |
| kiri-update **2026.12.09-15** installed (also kiri-update-policy -2, kiri-desktop-defaults -3, kiri-meta -7, kiri-branding -2; kiri-calamares-config correctly not on the target) | PASS | `c1-root-checks.txt` |
| `kiri-update-boot.service` enabled, ran at boot: `{"code": "ok", … "mode": "normal"}` | PASS | `c1-root-checks.txt`, `c2-state-checks.txt` |
| `kiri-update-autocheck.timer`: enabled (`preset: enabled`), active (waiting), next run about 1 h after boot (`OnBootSec=20min` + `RandomizedDelaySec=1h`). Design §5: the service's `ExecCondition=autocheck-allowed` decides at run time, and it needs full connectivity, so offline it will not download anything | PASS (as designed) | `c2-state-checks.txt`, `16-second-boot-checks.png` |
| Updates window offline: "Updates have not been checked yet", "Checking for updates downloads about 10 MB.", **"Not connected to the internet"** | PASS | `11-updates-window-offline.png` |
| "Check now" offline: **"No internet connection. Connect to the internet and try again. Nothing on your computer was changed."** with Try again / Close / Details for IT support | PASS | `12-updates-checknow-no-internet.png` |
| Tray icon | **Not shown, as designed.** The autostart entry `org.kirios.Update.tray.desktop` is installed (`kiri-update --tray-if-needed`, "Shows the updates icon only when something needs attention"; docs/PHASE6-DESIGN.md, line 160: "The tray icon appears only when something needs attention"). On a fresh offline install nothing needs attention, so the process exits and no StatusNotifierItem is registered, even while the Updates window is open. `kiri-update-notify.path` (user unit) is active (waiting) | see note | `c2-state-checks.txt`, `c3-tray-sni.txt`, `10-desktop.png` |

## Observations (not defects in kiri-update)

1. **GRUB menu on UEFI lists firmware entries:** "UEFI Firmware Settings", "BootManagerMenuApp (EFI
   BootNext)", "EFI Firmware Setup (EFI BootNext)", "UEFI QEMU DVD-ROM … (EFI BootNext)", "UEFI Misc
   Device (EFI BootNext)", "EFI Internal Shell (EFI BootNext)", "kiriOS (EFI BootNext)", between the
   normal entry and "kiriOS safety copies". On a real PC the list will differ but will be similar. For
   non-technical users this pushes "kiriOS safety copies" down to the 9th line, and the USER-GUIDE
   rollback steps should not rely on its position. These seem to come from GRUB 2.16's UEFI BootNext
   script; disabling it would need a `/etc/default/grub` setting. Owner decision.
2. **Keyboard focus in the Updates window:** when the window opens, Space/Enter do nothing until Tab
   moves focus to "Check now". Mouse users are not affected. Minor accessibility point.
3. **Login screen (SDDM)** uses the stock Plasma background, not kiriOS branding (`09-login.png`).
   Not in Phase 6 scope.
4. **Live ISO under std VGA (`--headless`)** showed text boot messages instead of the splash
   (`i00`, and the live shutdown). `iso.md` saw the splash with `-vga virtio`. Not re-checked here.
5. My own test error: a `sudo -S` inside a pipe read the pipe as the password three times and
   pam_faillock locked `testu` for 10 minutes on the second boot (`16-second-boot-checks.png`, faillock
   lines). This is the normal Arch faillock behaviour; checks after that were run without root.
6. `/var/lib/pacman/sync/` does not exist after an offline install (no databases until the first
   check). Expected; the Updates window handles it ("not been checked yet").

VM shut down with `systemctl poweroff` from the session; afterwards no qemu process was running.
The disk is kept in `~/kirios-vm/p6-final-uefi/disk-uefi.qcow2` (6.5 GB).
