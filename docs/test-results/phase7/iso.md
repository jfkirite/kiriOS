# Phase 7 ISO build and checks (2026-12-09)

This is the Phase 7 ISO: the Phase 6 ISO plus the Welcome window (`kiri-welcome`) and the
packages it changed. It is signed with the throwaway **test** key, built from `repo/test`, and
was never published.

## The ISO (final build, with the walkthrough fixes)

| | |
|---|---|
| File | `out/kiri/kirios-2026.12.09-x86_64.iso` (checksum in `out/kiri/kirios-2026.12.09-x86_64.iso.sha256`) |
| Size | **4,282,449,920 bytes** (4.28 GB, under the 6 GB limit). xorriso pads the image, so the byte count is the same as the earlier builds |
| SHA-256 | **`1ec5a07ef854be94a30a021932b148b3c41e90407fd9d16dd13dd4355d1ce51d`** |
| Build | `./scripts/build-iso.sh` in kiriOS mode (default repo `repo/test`, **xz**, not `KIRI_ISO_FAST`), archiso 92-1 on the WSL2 builder `kirios-build`. Started 19:12, took 10 min 49 s (649 s), exit 0. Log: `logs/iso/build-iso-final2.log`; checks: `logs/iso/check-iso-final2.log` |
| Live system | 1148 packages. `airootfs.sfs` is xz with 1 MiB blocks, 3,263,307,776 bytes. Kernel linux-lts 6.18.67-1 |
| Offline driver repo | `kirios/repo`: 17 packages (38 files), 855 MB. The build's self-test passed |
| What changed | kiri-update **2026.12.09-18** (USB pages and `usb-import`: removable drives only) and kiri-welcome **2026.12.09-5** (plain graphics names, ids under "Details for IT support"; depends on `hwdata`, which was already on the live system) |
| Earlier Phase 7 ISO | Kept: moved (not copied) to `out/phase7-first/kirios-2026.12.09-x86_64.iso` before this build, SHA-256 `4659889995dc…68420a` (kiri-update -17, kiri-welcome -4) |
| Phase 6 ISO | Still in `out/phase6/` (SHA-256 `8ac9a158…1ebde7`) |

**Three builds.** The first build (18:22–18:33, SHA-256 `234528b3…3178aa`, log
`logs/iso/build-iso-build1.log`) had kiri-branding -3. While writing the user guide I found that
the guide on that ISO named three screen texts wrongly ("This could cost money", "Not now",
"Test my camera and microphone"). The Help page opens a packaged copy of the guide, so I fixed
docs/USER-GUIDE.md, copied it into `pkgs/kiri-branding/user-guide.md`, built
**kiri-branding 2026.12.08-4** with `build-packages.sh --test-key --only kiri-branding`, and
rebuilt the ISO (18:40, SHA-256 `4659889995dc…68420a`, log `logs/iso/build-iso.log`). The first
two builds passed test-offline-repo.sh (29/29) and the UEFI live boot below. The third (final)
build adds the two walkthrough fixes. kiri-hwdetect, the boot files and the offline driver set did
not change, so test-offline-repo.sh was not run again. The final build was checked with the offline
install ([install-offline.md](install-offline.md)) and the BIOS live boot below.

## Package versions on the live system

Read from `var/lib/pacman/local/` in `airootfs.sfs` with `unsquashfs -l` (`logs/iso/check-iso.log`;
for the final build `logs/iso/check-iso-final2.log`, which shows kiri-welcome -5, kiri-update -18,
hwdata 0.412-1 and the same versions as below for every other kiri package).
Every version matches the newest PKGBUILD in `pkgs/` and the only file of that package in
`repo/test`.

| Package | Version | Phase 7 change |
|---|---|---|
| **kiri-welcome** | **2026.12.09-5** | new (-5: plain graphics names; depends on hwdata 0.412-1) |
| kiri-update | **2026.12.09-18** | `bring_forward()`, socket in `$XDG_RUNTIME_DIR`; -18: removable drives only on the USB pages |
| kiri-hwdetect | **2026.12.08-4** | metered guard (exit 11, `--allow-metered`), GUI forwards to the welcome window |
| kiri-desktop-defaults | **2026.12.08-4** | `LastSeenVersion=6.8.4`, `ntfs_drivers=ntfs,ntfs3` |
| kiri-pacific-defaults | **2026.12.08-2** | picker locales |
| kiri-branding | **2026.12.08-4** | offline HTML user guide (with the new Welcome chapter) |
| kiri-meta | **2026.12.08-8** | depends on kiri-welcome |
| kiri-update-policy / kiri-cache-server | 2026.12.09-2 / -2 | — |
| kiri-calamares-config | 2026.12.08-7 | — |
| kiri-keyring, kiri-mirrorlist, kiri-live-overrides, kiri-printing | 2026.12.08-1 | — |
| kiri-office | 2026.12.08-2 | — |
| Arch: calamares 3.4.3-2 (ours), plasma-welcome 6.8.4-1, flatpak 1:1.18.6-1, flatpak-kcm 6.8.4-1, ntfs-3g 2026.11.30-1, udisks2 2.12.0-1, python-pyqt6 6.12.1-2, plymouth 26.134.222-3 | | |

## Files on the live system (from the squashfs; second build)

- `/etc/xdg/autostart/org.kirios.Welcome.desktop`: `Exec=/usr/bin/kiri-welcome --autostart`,
  `OnlyShowIn=KDE;`, `NoDisplay=true`,
  `X-KDE-autostart-condition=kiri-welcomerc:General:ShowOnStartup:true`.
- `/home/live/.config/kiri-welcomerc`: `[General] ShowOnStartup=false` (so the condition above is
  false for the live user).
- `/home/live/.config/plasma-welcomerc` and `/etc/xdg/plasma-welcomerc`: `LastSeenVersion=6.8.4`,
  `ShowUpdatePage=false` (no KDE tour).
- `/etc/udisks2/mount_options.conf`: `ntfs_drivers=ntfs,ntfs3`.
- `/usr/bin/kiri-welcome` and `/usr/share/applications/org.kirios.Welcome.desktop` (menu entry).
- `/usr/share/doc/kirios/user-guide.html` has the anchors `welcome`, `welcome-first`,
  `welcome-buttons`, `welcome-admin`, `welcome-live` and the corrected screen words.
- `plymouth.splash=kirios` is still on all 9 boot entries (3 GRUB, 3 loopback, 3 syslinux).

## test-offline-repo.sh: 29/29 PASS (second build)

kiri-hwdetect changed (-3 → -4), so the offline driver test was run again:
`./scripts/test-offline-repo.sh out/kiri/kirios-2026.12.09-x86_64.iso`, no network, 2 min 34 s.

- kiri-cleanup ran offline.
- **GTX 1080 → 580xx:** DKMS built nvidia.ko for the ISO kernel.
- **RTX 2060 → nvidia-open-lts**, and the 580xx driver was removed.
- **Intel + GTX 1050 → 580xx + nvidia-prime + switcheroo-control.**
- After each: the offline config and DB were gone, nothing was copied into the target's package
  cache, and `pacman -Dk` was clean.

Log: `logs/iso/test-offline-repo.log`. This is the installer path (`kiri-hwdetect-step`), which
the new metered guard does not touch: the guard only applies when kiri-hwdetect runs through
pkexec (the Welcome window), and the installer step starts it with `env -u PKEXEC_UID`. Its unit
tests (pkexec forms, exit 11) are in kiri-hwdetect's `check()`.

## QEMU UEFI boot of the live ISO (headless; second build)

`scripts/smoke-vm.sh … --uefi --at "6 35 90 150 240 330"` with `KIRI_VM_DIR=~/kirios-vm/p7-iso`
(6 GB RAM, 4 CPUs, user networking), so the Phase 5 disks and UEFI variables were not touched.
The VM was stopped by the script; the folder was deleted afterwards. No VM is running.

| Screenshot | What it shows |
|---|---|
| [iso/uefi-6s.png](iso/uefi-6s.png) | Black (firmware hand-over; the GRUB menu was between screenshots) |
| [iso/uefi-35s.png](iso/uefi-35s.png) | Text boot (systemd units), as intended for the live session |
| [iso/uefi-90s.png](iso/uefi-90s.png) | Black while the login manager starts |
| [iso/uefi-150s.png](iso/uefi-150s.png) | **Live desktop:** kiriOS ocean wallpaper with the vaka, the "Install kiriOS" icon, the panel (launcher, Settings, Discover, Dolphin, Firefox), tray and clock 09/12/2026. **No "Welcome to kiriOS" window** |
| [iso/uefi-240s.png](iso/uefi-240s.png), [iso/uefi-330s.png](iso/uefi-330s.png) | The same desktop, steady, still no Welcome window (the autostart would show it about 5 s after sign-in) |

**Result: PASS.** The window does not open by itself in the live session, and the live desktop
is the normal one. What the window shows when opened from the menu in the live session (banner,
greyed-out installs, "Install kiriOS first") was checked on the test ISO with kiri-welcome -2
(gui-plasma.md check 23, screenshots 73–77); the live-session code did not change in -3 or -4.

## QEMU legacy BIOS boot of the live ISO (headless; final build)

The run used a new folder, `~/kirios-vm/p7-final-bios-live`. The VM had SeaBIOS, no disk, **no network card**,
6 GB RAM, 4 CPUs, virtio VGA and a USB tablet. It was driven through the HMP monitor (`sendkey`,
`screendump`). It was stopped with an ACPI power-down; no qemu process was left running.

| Screenshot | What it shows |
|---|---|
| [iso/bios-8s.png](iso/bios-8s.png) | syslinux **kiriOS** boot menu with the vaka: "kiriOS live / install (x86_64, BIOS)", safe graphics, speech, Boot existing OS, Memtest86+, HDT, Reboot, Power Off; "Automatic boot in 9 seconds…" |
| [iso/bios-35s.png](iso/bios-35s.png), [iso/bios-60s.png](iso/bios-60s.png) | Boot and session start |
| [iso/bios-90s.png](iso/bios-90s.png), [iso/bios-130s.png](iso/bios-130s.png) | **Live desktop**, the "Install kiriOS" icon and the panel; **no Welcome window opened by itself** |
| [iso/bios-live-welcome-home.png](iso/bios-live-welcome-home.png) | Opened with Alt+F2 "welcome to kiri" → Welcome to kiriOS: the banner "You are trying kiriOS. Nothing you do here is saved. To add apps or drivers, install it with the “Install kiriOS” icon." with an **Install kiriOS** button; under the administrator heading, "Not available while you are trying kiriOS."; no sign-in tick box |
| [iso/bios-live-apps-greyed.png](iso/bios-live-apps-greyed.png) | Get more apps: "To add apps, install kiriOS first."; the Install… buttons are greyed out |
| [iso/bios-live-graphics.png](iso/bios-live-graphics.png) | Graphics page with kiri-welcome **-5** wording: "Graphics: virtual machine display", built-in drivers, no install button |

**Result: PASS.** BIOS boots to the menu and the live desktop. The live rules hold with the current
kiri-welcome -5.

## Not done on this ISO

- test-offline-repo.sh on the final build (it ran on the second build; kiri-hwdetect and the driver set
  did not change).
- The UEFI live boot of the final build on its own. The final build was installed offline in
  UEFI mode, and the installed system booted ([install-offline.md](install-offline.md)).
