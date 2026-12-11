# Phase 6 final ISO: offline BIOS install (2026-12-09)

- ISO: `out/kiri/kirios-2026.12.09-x86_64.iso` (the final Phase 6 ISO, see `../iso.md`).
- VM: `scripts/test-vm.sh … --bios --offline --disk 40G --monitor …` with
  `KIRI_VM_DIR=~/kirios-vm/p6-final-bios` (new folder and new 40 GB disk; nothing else touched),
  `QEMU_DISPLAY=none`, no network card (`-nic none`). Driven only through the QEMU HMP monitor
  (`sendkey`, `screendump`), as described in `../../phase5/README.md`.
- Throwaway test account (VM only): user `tbios`, password `Kiri6bios`, hostname `tbios-standardpc`.
- Times are Pacific/Rarotonga.

## Install (offline, SeaBIOS)

| Step | Result | Screenshot |
|---|---|---|
| Live ISO boots under BIOS (text boot by design: no `splash` in the live kernel line, see `profiledef.sh`) | yes | `b01-boot`, `b02-live` |
| Installer starts from KRunner ("install kirios") | yes | `b03-welcome` |
| Rarotonga / English (New Zealand) / US keyboard preselected | yes | `b04-location`, `b05-keyboard`, `b08-summary` |
| Erase disk, btrfs, MBR, boot loader on /dev/vda | yes | `b06-partition`, `b08-summary` |
| Users page | filled | `b07-users` |
| Install finished offline | about 4 min (14:14–14:18) | `b10-installing`, `b11-progress` |

## Installed system (booted from the disk, still offline)

| Check | Result | Evidence |
|---|---|---|
| GRUB menu: normal entry "kiriOS Linux, with Linux linux-lts" and submenu "kiriOS safety copies" | PASS | `b12-grub-menu`, `b18b-konsole-3-top` (grub.cfg line 98 menuentry, line 160 `submenu 'kiriOS safety copies'`) |
| Safety-copies submenu lists the install snapshot (2026-12-09 14:18:04, `@snapshots/1/snapshot`, "kiriOS installed") | PASS | `b26a-grub-menu-safety-selected`, `b26-grub-safety-copies-submenu` |
| `sudo snapper -c root list`: snapshot 1 "kiriOS installed", cleanup number, important=yes; grub-btrfs.cfg has the matching submenu | PASS | `b17-konsole-2` |
| Boot splash is the kiriOS vaka theme (not Arch's logo or bgrt), at boot and at shutdown | PASS | `b13-boot-splash`, `b27-boot-splash-2`, `b25-shutdown-splash` |
| `grep -v ^# /etc/plymouth/plymouthd.conf` → `[Daemon]` / `Theme=kirios` | PASS | `b16-konsole-1` |
| `sudo lsinitcpio /boot/initramfs-linux-lts.img \| grep themes/kirios` lists the kirios theme files (throbber-*.png, watermark.png, …) | PASS | `b17-konsole-2` (as a normal user the file is unreadable, root only, as expected: `b16-konsole-1`) |
| No `/etc/kiri/offline-repo.conf` (only `pacoloco.yaml`, `update.conf` in /etc/kiri) | PASS | `b16-konsole-1` |
| `systemctl --failed`: 0 loaded units listed | PASS | `b16-konsole-1` |
| `pacman -Q kiri-update` → 2026.12.09-15; kiri-update-policy 2026.12.09-2; kiri-calamares-config removed from the target (installer-only) | PASS | `b16-konsole-1` |
| `kiri-update-boot.service`: enabled, active | PASS | `b18-konsole-3` |
| `kiri-update-autocheck.timer`: enabled, active (waiting), next run about 1 h after boot (`OnBootSec=20min` + random delay); design §2: the preset enables it and the service itself decides (unlimited connections only) | PASS | `b18-konsole-3` |
| `/run/kiri-update/boot.json` mode `normal`; cmdline `rootflags=subvol=@ quiet splash` | PASS | `b18-konsole-3` |
| Updates window (KRunner "Updates") offline: "Updates have not been checked yet … Not connected to the internet"; Check now → "No internet connection. Connect to the internet and try again. Nothing on your computer was changed." with Try again / Close / Details for IT support | PASS | `b19-krunner`, `b20-updates-window`, `b22-updates-offline-result` |
| Tray icon | NOT SHOWN, by design | `b15-desktop`, `b23-tray-process`, `b24-tray-if-needed` |

Tray notes: the autostart entry `org.kirios.Update.tray.desktop` runs `kiri-update --tray-if-needed`,
which by design (PHASE6-DESIGN §2, "The tray icon appears only when something needs attention")
exits at once when there is nothing to report. On a fresh offline install nothing needs attention,
so no icon is shown: no kiri-update process, 0 registered StatusNotifierItems, and running
`kiri-update --tray-if-needed` by hand returns rc=0 in 0.08 s. The user unit
`kiri-update-notify.path` (which starts the tray when the system side writes a notice) is enabled
and active. The tray itself was tested with a real notice in `../gui-plasma.md`.

## Observations (not defects of Phase 6)

1. `pacman -Q` warns that the sync databases for core, extra and kiri do not exist: the offline
   install leaves no sync databases. Expected (no network); the first check downloads them
   (the window says "Checking for updates downloads about 10 MB").
2. The login screen (plasma-login-manager) shows Plasma's default wallpaper (`b14-login`,
   `b28-sddm-after-reboot`): known follow-up, PLAN.md D11.
3. Harness only: a `mouse_move`/`mouse_button` click through HMP on "Check now" did not register
   (`b21b`, `b21c`), and a key press before the button had keyboard focus did nothing
   (`b21`, `b21d`); after Tab gave it focus (`b21e`) Space worked. Not a product defect.
4. When the installer restarts the PC, the live session shuts down in text mode
   (`b11b-live-shutdown-text`). This is expected, because the live ISO boots in text mode.

## Defects found

None.

## End state

VM powered off with `system_powerdown` from the monitor; no QEMU process for `p6-final-bios` is left.
The disk `~/kirios-vm/p6-final-bios/disk-bios.qcow2` is kept for later tests.
