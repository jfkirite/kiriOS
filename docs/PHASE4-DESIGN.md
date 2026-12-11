# Phase 4 design: kiriOS ISO + Calamares installer (2026-12-08)

The shared contract for every Phase 4 piece. Sources: docs/research/phase4-research.txt
(verified research), docs/PHASE3-HANDOVER.md, docs/PLAN.md §2, §3, §6, §8, §9.

## Fixed names and paths

| Item | Value |
|---|---|
| Profile | `iso/kiri-desktop/`, copied from archiso 92-1 `releng`; every change from releng listed in `docs/UPSTREAM-DIFF.md` |
| `iso_name` / `install_dir` | `kirios` / `kirios` |
| `iso_label` | `KIRIOS_YYYYMM` (same date code as releng) |
| `iso_publisher` | `kiriOS project` (no URL until hosting exists) |
| `iso_application` | `kiriOS Live/Installer` |
| Bootmodes | `bios.syslinux` + `uefi.grub` (GRUB's loopback.cfg serves multi-ISO USB sticks); `efiboot/` deleted |
| Kernel | `linux-lts` only (`vmlinuz-linux-lts`, `initramfs-linux-lts.img`); no `linux` package |
| Live kernel parameters | `copytoram=n` (the Phase 5 driver repo may live on the boot medium) |
| Squashfs | xz for release builds, zstd level 19 for test builds (`KIRI_ISO_FAST=1`) |
| Squashfs at runtime | mounted at `/run/archiso/airootfs`; file at `/run/archiso/bootmnt/kirios/x86_64/airootfs.sfs` |
| Live user | `live`, UID/GID 1000, groups `wheel`; empty password; created by airootfs `etc/passwd`, `shadow`, `group`, `gshadow`; home `/home/live` from airootfs (`file_permissions` per file, never recursive and per-file on the same tree) |
| Login manager | `plasma-login-manager` (`plasmalogin.service`, D11). Live auto-login via `/etc/plasmalogin.conf.d/50-kiri-live.conf`. `sddm` is never installed |
| Session | Plasma Wayland (`plasma.desktop`, `/usr/bin/startplasma-wayland`) |

## `[kiri]` at ISO build time

- `build-iso.sh` (kiri mode) takes the repo to install from with `--repo DIR`. The default is `repo/test`; release builds use `repo/release`.
- **Temporary GPG dir.** `build-iso.sh` copies the builder's pacman keyring to a temp dir. It then imports `kiri.asc`, lsigns the fingerprint from `kiri.fpr`, and sets `GPGDir` in the staged build-time `pacman.conf`. The host keyring is never changed.
- **Build-time `pacman.conf`.** This is the profile's `pacman.conf`, staged:
  - stock Arch repos;
  - `[kiri]` LAST, with `SigLevel = Required DatabaseRequired`;
  - `Server = file://<repo dir>`, written in by `build-iso.sh`.

  The arch-only check accepts exactly this. One extra repo is allowed: `[kiri]`, last, with a `file://` server and Required signatures.
- **The live system's own `/etc/pacman.conf`** comes from airootfs. It is the normal online one:
  - stock Arch;
  - `ParallelDownloads = 3`;
  - `NoExtract` lines for Discover's PackageKit/KNS plugins, from the handover;
  - `[kiri]` last with `Include = /etc/pacman.d/kiri-mirrorlist`.

  The target gets this same file.
- **Mirrorlist.** The live and target `/etc/pacman.d/mirrorlist` is the Pacific list from `/usr/share/kiri/arch-mirrorlist-pacific`. A small customize step in the profile does the copy, or the airootfs carries a copy that the build script refreshes. Releng's `choose-mirror` and its pacman hooks are dropped.
- **Live keyring.** releng's `pacman-init.service` (tmpfs keyring at boot) must populate `archlinux` AND `kiri`.

## Live-only files: package `kiri-live-overrides`

Everything that must exist only in the live session lives in ONE package. The installer removes it from the target with pacman, so pacman tracks every file. Some live settings must go in the live user's home instead, so `userdel -r` removes them: either another package owns the system-wide file, or the setting is per user.

`kiri-live-overrides` (`pkgs/kiri-live-overrides/`) contains:
- `/etc/plasmalogin.conf.d/50-kiri-live.conf`: auto-login for `live`, with `Relogin=false`.
- `/etc/sudoers.d/10-kiri-live`: `live ALL=(ALL) NOPASSWD: ALL`, mode 0440.
- `/usr/share/polkit-1/rules.d/49-kiri-live.rules`. While the live user is logged in it:
  - lets user `live` do anything without a password (Calamares, Discover);
  - DENIES `org.freedesktop.udisks2.filesystem-mount-system` for internal disks, so the permissive 50-kiri-udisks rule never mounts the target disk.
- `/usr/share/applications/kiri-install.desktop`: "Install kiriOS", using the Calamares launcher below.
- `/usr/bin/kiri-install-launcher`: starts Calamares as root correctly under Plasma Wayland.
- `/etc/xdg/plasma-welcomerc`: not this package. See below.

In `/home/live` (airootfs):
- `.config/kded_device_automounterrc`: `AutomountOnLogin=false`, `AutomountUnknownDevices=false`; plug-in automount stays on for USB.
- `.config/kscreenlockerrc`: no lock.
- `.config/powerdevilrc`: no suspend.
- `.config/plasma-welcomerc`: live: no pop-up, or KDE's live page with an install button.
- `Desktop/kiri-install.desktop`: root-owned 0644 per `file_permissions`, so Plasma runs it without the "untrusted" dialog.

`kiri-desktop-defaults` gets small Phase 4 fixes (pkgrel 2):
- `depends += plasma-login-manager which inotify-tools`;
- the preset enables `plasmalogin.service`;
- `/etc/xdg/plasma-welcomerc` sets `ShowUpdatePage=false`, if no Arch package owns that path.

## Calamares

### Packages
- `pkgs/aur/calamares`: 3.4.3 from Codeberg.
  - sha256 `144cbbf6bdcebfb21685950db4f0777218519df095f62f4aa392f28348110d18`;
  - `validpgpkeys=('00ACD15E25A79FEE028B0EE57FEA3DA6169C77D6')`, with `keys/pgp/<fpr>.asc` shipped;
  - `-DINSTALL_CONFIG=OFF`, plus the `SKIP_MODULES` list from the research.
- `pkgs/aur/ckbcomp`: 1.249, GPL-2.0-or-later.
- Both are live-only. The installer removes them from the target.

### `pkgs/kiri-calamares-config` (our config; GPL-3.0-or-later scripts, CC0-1.0 .conf)
- Owns `/etc/calamares/`:
  - `settings.conf`;
  - `modules/*.conf`;
  - `branding/kirios/` (`branding.desc`, logo, QML slideshow in brand colours);
  - `/usr/lib/kiri-calamares/*` (scripts called by shellprocess).
- **Show sequence.** Welcome, Location, Keyboard, Partition, Users, Summary, (Install), Finished. There is no packagechooser in Phase 4: OnlyOffice comes from Flathub later.
- **Exec order.** As verified in the research:

  ```
  partition, mount, unpackfs, shellprocess@kiri_checkcopy, machineid, fstab, locale, keyboard,
  localecfg, shellprocess@kiri_keyboard, removeuser, shellprocess@kiri_cleanup, users,
  displaymanager, shellprocess@kiri_dmcleanup, networkcfg, hwclock, packages@kiri_removelive,
  initcpiocfg, shellprocess@kiri_hwdetect, initcpio, services-systemd, grubcfg, bootloader,
  shellprocess@kiri_snapper, preservefiles, umount
  ```

- **Defaults.**
  - Timezone `Pacific/Rarotonga`; NO geoip.
  - Locale `en_NZ.UTF-8`.
  - Keyboard `us`. `kiri_keyboard` adds `nz(mao)` as the second layout: `/etc/X11/xorg.conf.d/00-keyboard.conf` and `/etc/xdg/kxkbrc`, with switching from the panel.
  - Partitions: btrfs default; ext4 allowed; no LVM; EFI at `/boot/efi`; swap choice "none" (zram later) or as research says.
  - btrfs subvolumes `@`, `@home`, `@cache`, `@log`, `@snapshots` (→ `/.snapshots`), with `compress=zstd:1`.
  - Bootloader GRUB, with fallback EFI install on.
  - `users`: first user is in `wheel` (D10); `setRootPassword: false`; no autologin group.
  - `displaymanager`: `[plasmalogin]` with the explicit Plasma Wayland DE.
  - `welcome`: checks storage ≥ 30 GB, RAM ≥ 2 GB and power; NOT internet.
  - Branding: upload server `none`.
- **`kiri_cleanup`** runs chrooted, BEFORE any pacman transaction in the target. It:
  - re-creates `/boot/vmlinuz-linux-lts` from `/usr/lib/modules/*/vmlinuz` (mkarchiso empties `/boot`);
  - removes `/etc/mkinitcpio.conf.d/archiso.conf`;
  - removes releng live units and links (`pacman-init`, `etc-pacman.d-gnupg.mount`, `livecd-*`, `choose-mirror` if present, the systemd-networkd/resolved aliases and wait-online links, cloud-init wants);
  - re-inits the pacman keyring: `rm -rf /etc/pacman.d/gnupg`, `pacman-key --init`, `pacman-key --populate archlinux kiri`;
  - fixes `/etc/resolv.conf` for NetworkManager;
  - deletes `/etc/plasmalogin.conf.d/50-kiri-live.conf` if left behind;
  - sets root's shell to bash.
- **`packages@kiri_removelive`**: `pacman -Rs` of `kiri-live-overrides kiri-calamares-config calamares ckbcomp mkinitcpio-archiso memtest86+ memtest86+-efi edk2-shell syslinux` (try_remove, offline).
- **`kiri_hwdetect`**: `kiri-hwdetect --install --root /` chrooted. It uses `--config /etc/kiri/offline-repo.conf` if the Phase 5 offline repo exists; otherwise it logs "skipped (Phase 5)" and exits 0. Never `-Sy` against online mirrors here. Exit 4 is non-fatal.
- **`kiri_snapper`**: when snapper is installed, writes `/etc/snapper/configs/root` from the template and registers it in `/etc/conf.d/snapper`; `/.snapshots` is the `@snapshots` subvolume. Phase 6 builds on it.
- **Launcher.** `kiri-install-launcher` starts Calamares as root under Plasma Wayland. The research must confirm the method (e.g. `pkexec` with the env forwarded, or `sudo -E`).

## ISO package list (`packages.x86_64`)

releng's list, minus:
- the rescue/CLI-only tools: archinstall, clonezilla, irssi, cloud-init, PXE/nbd/nfs/iscsi, testdisk, VM guest daemons unless needed, and anything else the research lists;
- `linux`.

Plus:
- `linux-lts linux-lts-headers`;
- `kiri-meta`, `kiri-live-overrides`, `kiri-calamares-config`, `calamares`, `ckbcomp`;
- `plasma-meta`, which comes through kiri-desktop-defaults anyway;
- `which inotify-tools`, `grub`, `efibootmgr`, `os-prober`, `btrfs-progs`, `snapper`, `snap-pac`, `grub-btrfs`, `plymouth`.

Keep `brltty`/`espeakup` and the speech boot entry (D8).

## Tests (Phase 4 "done when")

1. `build-iso.sh` builds `out/kiri/kirios-*.iso`. Size is noted; the target is under 6 GB.
2. `smoke-vm.sh` (UEFI and BIOS) reaches the live Plasma desktop, with branding and the Install icon visible.
3. An install in QEMU (UEFI, blank 40 GB disk) with defaults through Calamares, driven via QEMU monitor input. Then boot the installed disk and check:
   - Rarotonga time, en_NZ, us + nz(mao);
   - btrfs with subvolumes;
   - kiriOS branding;
   - live user and Calamares gone;
   - pacman works (`pacman -Q` clean; keyring OK).
4. The guard, repo and meta tests stay green.

### Findings from the first install test (2026-12-08, ISO 05d436ad…)

The first full install in QEMU (UEFI, blank 40 GB disk) finished in about 3 minutes, offline.
It found four problems. All of them are fixed in the next build:

| Problem | Cause | Fix |
|---|---|---|
| Location page: Rarotonga was preselected, but the language/locale was **en_US**. | Calamares picks the locale from the zone's country (CK). Its locale table has no entry for CK, so it falls back to en_US. | Calamares patch `0001-locale-countryLocaleFallback.patch` plus `countryLocaleFallback: {CK, NU, TK: en_NZ.UTF-8}` in `locale.conf`. |
| Keyboard page preselected "A user-defined custom Layout". The target got `KEYMAP=custom` and `XkbLayout "custom,nz"`. | `useLocale1: true` reads the current layout from systemd-localed. The live ISO had no `/etc/X11/xorg.conf.d/00-keyboard.conf`, so localed reported none and Calamares took the first list entry. | The live ISO now ships `00-keyboard.conf` (us, pc105). |
| The installed disk did not boot: GRUB said `premature end of file /@/boot/vmlinuz-linux-lts`. | The copied live system holds `vmlinuz` as a sparse file: its last 512 zero bytes are a hole. `kiri-cleanup` copied it to /boot with `install`, which keeps holes and reflinks. GRUB 2.16's btrfs reader cannot read a file that ends in a hole. Linux reads the file fine, which is why every offline check passed. | `kiri-cleanup` now writes the /boot copy with `cp --reflink=never --sparse=never` and warns if it still looks sparse. Kernel updates later go through pacman's mkinitcpio hook, which writes a normal file. |
| The desktop "Install kiriOS" icon could not be opened in the VM. | The QEMU monitor's mouse commands do not reach this guest: the active pointer is an absolute device, and HMP `mouse_move` only sends relative motion. This is a limit of the test setup, not of the ISO. The icon is a symlink into `/usr/share/applications`, which Plasma trusts. | Nothing to fix. The installer was opened with KRunner (Alt+F2, "install kirios"). Clicking the icon is on the real-hardware checklist. |

Verified on the installed disk (checked offline; it did not boot yet):

- btrfs subvolumes `@ @home @cache @log @snapshots @swap`, zstd:1, plus a swap file;
- `Pacific/Rarotonga`, `LANG=en_NZ.UTF-8`;
- hostname and user created; the user is in wheel; root is locked;
- every live-only file and package (calamares, ckbcomp, kiri-live-overrides, mkinitcpio-archiso, archiso units, autologin drop-in) is gone;
- all 11 kiri packages and `linux-lts` are installed;
- os-release says kiriOS (`ID=kirios`, `ID_LIKE=arch`);
- GRUB menu "kiriOS Linux" plus "kiriOS snapshots" (grub-btrfs);
- mkinitcpio HOOKS include plymouth and grub-btrfs-overlayfs;
- a fresh pacman keyring with the Arch and kiri keys;
- `pacman.conf` lists `[kiri]` after core and extra;
- the Pacific mirrorlist is installed;
- the snapper `root` config exists;
- NetworkManager, CUPS, avahi, firewalld and grub-btrfsd are enabled, and plasmalogin is the display manager.
