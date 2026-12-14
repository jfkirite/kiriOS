# kiriOS ISO profile vs archiso releng

`iso/kiri-desktop/` started as an exact copy of archiso **92-1**
`/usr/share/archiso/configs/releng` (copied on the Arch builder on 2026-12-08;
the pinned version is in `iso-upstream.conf`). This file lists **every**
difference, file by file, with the reason. Keep it current: CLAUDE.md rule 4
says every edit of an upstream file must be minimal and recorded here.

Paths are relative to the profile root (`iso/kiri-desktop/`).
"Unchanged" files are byte-identical to releng 92-1.

## How the Phase 8 sync re-diffs

1. Install the new archiso on the builder and keep a copy of the old releng
   (`/usr/share/archiso/configs/releng` from the pinned version).
2. `diff -ruN old-releng new-releng` shows what upstream changed.
3. For every changed file, look it up below:
   - **Unchanged** here: copy the new file over ours.
   - **Edited** here: re-apply our listed edit on top of the new file (each
     edit below is small and described exactly).
   - **Deleted** here: read the upstream change; usually nothing to do, but
     if upstream fixed a bug in something we replaced (for example the
     network setup), check our replacement needs the same fix.
   - **New** upstream file: decide keep / drop and add it to this list.
4. Symbolic links: `SYMLINKS` lists every link in our profile. Compare it with
   `find new-releng -type l -printf '%P %l\n'`.
5. `packages.x86_64`: diff the new releng list against the "kept" section of
   ours and the drop table below; any new upstream package needs a keep/drop
   decision (remember: everything on the ISO is copied to every installed PC).
6. Re-check: Discover's `NoExtract` paths (`pacman -Fl discover`), the
   `kernel_params`, the `file_permissions`, and that `uefi.grub` still exists.
7. Update `iso-upstream.conf` and this file, build, boot-test (UEFI + BIOS).

Phase 8's `upstream-sync.yml` automates steps 2-5 as a pull request; it never
merges by itself.

## Files and folders

### Profile root

| Path | Status | Change and reason |
|---|---|---|
| `profiledef.sh` | Edited | `iso_name=kirios`, `iso_label=KIRIOS_YYYYMM`, `iso_publisher="kiriOS project"`, `iso_application="kiriOS Live/Installer"`, `install_dir=kirios` (our name, never "Arch" as our brand). `bootmodes`: `uefi.systemd-boot` → `uefi.grub` (GRUB's loopback.cfg boots from multi-ISO USB sticks; installed systems use GRUB too). Squashfs: xz kept for release, `-Xbcj x86` only (we build x86_64 only, releng also lists arm64); `KIRI_ISO_FAST=1` switches to zstd level 19 for quick test builds (must reach mkarchiso through sudo: `sudo --preserve-env=SOURCE_DATE_EPOCH,KIRI_ISO_FAST mkarchiso …`). `kernel_params_x86_64="copytoram=n cow_spacesize=50% plymouth.splash=kirios"`: `plymouth.splash=kirios` (2026-12-09) makes plymouthd on the live system use our theme instead of Arch's `bgrt` (Arch logo) without changing `/etc/plymouth/plymouthd.conf` (owned by plymouth). The live boot itself stays a text boot (no `splash` argument, no plymouth in the live initramfs, Phase 4 decision), so the parameter only matters if a splash is shown, e.g. when someone adds `splash` at the boot menu. (2026-12-10: plymouth only looks at the first `splash` substring on the line, so `splash` must be added before `plymouth.splash=kirios`, e.g. right after the kernel path; in a VM also add `plymouth.use-simpledrm`, because the live initramfs has no GPU driver. Seen working: docs/test-results/realpc/.) `copytoram=n cow_spacesize=50%`: keep the boot medium mounted (Phase 5 driver repo), and a bigger RAM write layer for a desktop session than releng's 256M. Half of the RAM, not a fixed size: there is no swap, and a fixed 2G would exceed all the RAM of a 2 GB PC (the installer's minimum) and risk the installer being killed for lack of memory. The `%` form only works with `airootfs_image_type="squashfs"` (the ext4/erofs types `truncate` a file to this size). Test on a 2 GB VM. `file_permissions`: dropped the entries for deleted files (`/root`, `/root/.automated_script.sh`, `/root/.gnupg`, `choose-mirror`, `Installation_guide`); added `/etc/gshadow` 0400 (we ship gshadow now). Kept: `bootstrap_tarball_compression`, `kernel_params_aarch64` (unused by our x86_64 builds, left to keep the diff small). |
| `packages.x86_64` | Edited | See "Package list" below. |
| `packages.aarch64` | Unchanged | Not used (x86_64 only). |
| `bootstrap_packages` | Unchanged | Not used (ISO build mode only). |
| `pacman.conf` (build time) | Edited | Releng's file plus: four `NoExtract` lines (Discover's PackageKit and KNS back-ends, PackageKit notifier plugin, notifier autostart; Discover is Flatpak-only and kiri-update is the only updater; paths checked with `pacman -Fl discover`, 6.8.4-1), `[multilib]` switched on (uncommented, after `[extra]`; owner decision 2026-12-10, native Steam), and a last `[kiri]` section with `SigLevel = Required DatabaseRequired` and `Server = file://@KIRI_REPO@`, which `scripts/build-iso.sh` replaces with the local signed repo dir. `[kiri]` is last so it can never override Arch. |
| `SYMLINKS` | New | List of every symlink in the profile; `build-iso.sh` re-creates them in its Linux staging copy, because Windows tools can damage symlinks stored on the Windows drive. |
| `efiboot/` | Deleted | Only used by `uefi.systemd-boot`. |

### Boot menus

| Path | Status | Change and reason |
|---|---|---|
| `grub/grub.cfg` | Edited | Only the "Set default menu entry" and menu-entry block: `default=kirios`; entries "kiriOS live / install", "kiriOS live / install with safe graphics" (adds `nomodeset`, for black screens on older NVIDIA cards; on BIOS GRUB it sets `gfxpayload=1024x768x16,1024x768,auto` instead of `keep`, because GRUB's text console leaves no framebuffer for simpledrm), "kiriOS with speech (accessibility)" (`accessibility=on`, hotkey s; speakup reads the start-up text, then Orca reads the desktop and installer, see kiri-live-overrides) and (2026-12-14, audit K-007/K-031) "kiriOS live / install, calm (no motion)" (`kiri.calm=1`, no hotkey because GRUB uses c for its command line: kiri-calm.service from kiri-calamares-config makes the installer slideshow stand still and kiri-plymouth picks the still splash `kirios-calm`; `accessibility=on` does the same). The BIOS syslinux menu has no calm entry (its 8 rows are full): there the speech entry is calm too; kernel `vmlinuz-linux-lts`, initramfs `initramfs-linux-lts.img`; `--class kirios` instead of `--class arch`. Memtest86+, UEFI Shell, firmware settings, shutdown, restart and the start-up tune are unchanged. Header: 2026-12-10 kiri brand menu colours added after the graphics block (`color_normal=light-gray/black`, `menu_color_normal=white/black`, `menu_color_highlight=white/red`: night background, sand-like text, red highlight with white text (light-red is unreadable as a background, checked 2026-12-10); GRUB's text menu has only the 16 VGA colours). |
| `grub/loopback.cfg` | Edited | Same entry changes as grub.cfg (with releng's `img_dev`/`img_loop` arguments). |
| `syslinux/syslinux.cfg` | Edited | PXE switch removed: `DEFAULT sys` → `archiso_sys.cfg` (DVD/USB boot only). |
| `syslinux/archiso_sys.cfg` | Edited | `DEFAULT arch` → `DEFAULT kirios`. |
| `syslinux/archiso_sys-linux.cfg` | Edited | Same three entries as GRUB (labels `kirios`, `kiriossafe`, `kiriosspeech`), linux-lts file names, plain-English help text. The safe-graphics entry adds `nomodeset vga=791`: a BIOS PC starts Linux in VGA text mode, so without a VESA mode (1024x768, 16-bit) `nomodeset` leaves no framebuffer and Plasma cannot start. Boot-test it in QEMU BIOS with `-vga std`. |
| `syslinux/archiso_head.cfg` | Edited | `MENU TITLE kiriOS`; `MENU ROWS 8` and TABMSGROW/CMDLINEROW/HELPMSGROW +1, because we have 8 entries (releng 7). 2026-12-10 kiri brand: all `MENU COLOR` lines changed to sand `#F6EFE3` text, the selected entry night `#0A0C12` on coral `#F2784B`, hints mute `#9AA3B2`, transparent backgrounds over the night splash. |
| `syslinux/archiso_tail.cfg` | Unchanged | Boot existing OS, Memtest86+, HDT, reboot, power off. |
| `syslinux/splash.png` | Replaced | kiriOS boot-menu background, 640×480, rendered from `syslinux/splash.svg`: night `#0A0C12` with an ocean glow, the kiriOS wordmark ("kiri" sand + "OS" coral) above the menu, a coral line at the bottom (kiri brand, 2026-12-10; wordmark since 2026-12-13; generated by `docs/branding/kiri-brand/tools/kirios-art.py`). Not the Arch logo (trademark rule). |
| `syslinux/splash.svg` | New | Source of splash.png; re-render command in the file. mkarchiso copies only `*.cfg` and `splash.png`, so it does not reach the ISO. |
| `syslinux/archiso_pxe.cfg`, `syslinux/archiso_pxe-linux.cfg` | Deleted | Network (PXE) boot is not offered. |

### airootfs/etc

| Path | Status | Change and reason |
|---|---|---|
| `hostname` | Edited | `archiso` → `kirios`. |
| `locale.conf` | Edited | `LANG=C.UTF-8` → `LANG=en_NZ.UTF-8` (Cook Islands default). The locale itself is generated by kiri-pacific-defaults' install script, which pacman runs inside the airootfs during mkarchiso's pacstrap. |
| `vconsole.conf` | New | `KEYMAP=us`. |
| `X11/xorg.conf.d/00-keyboard.conf` | New | US layout, pc105. The installer's Keyboard page asks systemd-localed for the current layout; with no file it gets none and preselects the first list entry instead of English (US). Found in the Phase 4 VM test. |
| `kiri/offline-repo.conf` | New (Phase 5) | pacman config for the offline driver repo on the boot medium (`/run/archiso/bootmnt/kirios/repo`), used only by the installer's graphics-driver step, which deletes it from the installed system afterwards. |
| `localtime` (symlink) | Edited | `/usr/share/zoneinfo/UTC` → `/usr/share/zoneinfo/Pacific/Rarotonga`. |
| `passwd` | Edited | root's shell `/usr/bin/zsh` → `/usr/bin/bash` (zsh dropped); added `live` (UID/GID 1000, `/home/live`, bash). |
| `shadow` | Edited | root locked (`!*`) instead of an empty password (no root console auto-login any more; the live user has sudo); `live` with an empty password (auto-login; re-authentication works through pam_unix `nullok`). |
| `group`, `gshadow` | New | root, `wheel` (GID 998, member `live`) and `live` (GID 1000). wheel is normally created by systemd-sysusers with a dynamic GID; fixing it here lets the live user be a member before sysusers runs. Calamares' removeuser deletes `live` from these files on the installed system. |
| `mkinitcpio.conf.d/archiso.conf` | Edited | `archiso_pxe_common archiso_pxe_nbd archiso_pxe_http archiso_pxe_nfs` removed from HOOKS (no network boot). No plymouth in the live initramfs. Calamares deletes this file on the target. |
| `pacman.conf` | New | The live AND installed system's pacman.conf: Arch's stock file from pacman 7.1.0.r9.g54d9411-4, plus `ParallelDownloads = 3`, the Discover `NoExtract` lines, `[multilib]` switched on (2026-12-10, native Steam) and **no `[kiri]` section** (2026-12-10: installed systems update only from Arch; a comment says so). pacman writes a .pacnew next to it during the build; mkarchiso deletes it. |
| `pacman.d/mirrorlist` | New | Copy of `pkgs/kiri-pacific-defaults/arch-mirrorlist-pacific` (NZ/AU/SG first). Refresh it whenever that file changes. |
| `pacman.d/hooks/uncomment-mirrors.hook`, `pacman.d/hooks/zzzz99-remove-custom-hooks-from-airootfs.hook` | Deleted | We ship a ready mirrorlist; nothing to uncomment, so the clean-up hook is not needed either. |
| `motd` | Deleted | Text about the Arch install guide. |
| `resolv.conf` (symlink to systemd-resolved) | Deleted | NetworkManager manages DNS; the filesystem package's normal file is used. |
| `ssh/sshd_config.d/10-archiso.conf` | Deleted | No SSH server on kiriOS. |
| `systemd/journald.conf.d/volatile-storage.conf` | Moved | Into package `kiri-live-overrides` as `/usr/lib/systemd/journald.conf.d/50-kiri-live.conf`, so the installer's package removal takes it off installed systems. |
| `systemd/logind.conf.d/do-not-suspend.conf` | Moved | Into `kiri-live-overrides` as `/usr/lib/systemd/logind.conf.d/50-kiri-live.conf` (same reason). |
| `systemd/network/20-ethernet.network`, `20-wlan.network`, `20-wwan.network`, `systemd/networkd.conf.d/ipv6-privacy-extensions.conf` | Deleted | NetworkManager instead of systemd-networkd. |
| `systemd/resolved.conf.d/archiso.conf` | Deleted | systemd-resolved is not used. |
| `systemd/system-generators/systemd-gpt-auto-generator` (→ /dev/null) | Unchanged | Keeps the live system from mounting the hard disk's partitions by itself. |
| `systemd/system/pacman-init.service` | Edited | `pacman-key --populate` → `pacman-key --populate archlinux kiri` (the live keyring must trust the `[kiri]` key; naming it makes a missing keyring visible). |
| `systemd/system/etc-pacman.d-gnupg.mount` | Unchanged | |
| `systemd/system/livecd-talk.service`, `livecd-alsa-unmuter.service` | Unchanged | Speech boot entry (decision D8). |
| `systemd/system/choose-mirror.service` | Deleted | With its multi-user link and `/usr/local/bin/choose-mirror`; we ship a mirrorlist. |
| `systemd/system/getty@tty1.service.d/autologin.conf` | Deleted | Root console auto-login; the Plasma login manager uses tty1 and logs in `live` instead. |
| `systemd/system/systemd-networkd-wait-online.service.d/` | Deleted | networkd not used. |
| `systemd/system/display-manager.service` (symlink) | New | → `plasmalogin.service` (= `systemctl enable plasmalogin.service`). |
| enable links (see `SYMLINKS`) | Edited | **Removed:** cloud-init (5 links), hv_fcopy/kvp/vss_daemon, iwd, sshd, systemd-networkd (+ socket, `dbus-org.freedesktop.network1`), systemd-resolved (+ `dbus-org.freedesktop.resolve1`), systemd-networkd-wait-online, vboxservice, vmtoolsd, vmware-vmblock-fuse, pcscd.socket, choose-mirror. **Kept:** pacman-init, livecd-talk, livecd-alsa-unmuter, systemd-timesyncd (+ timesync1 alias), systemd-time-wait-sync, ModemManager (+ alias). **Added:** NetworkManager (+ nm-dispatcher alias, + `network-online.target.wants/NetworkManager-wait-online.service` from its `Also=`), bluetooth (+ `dbus-org.bluez`), cups (service, socket, path, printer.target), avahi-daemon (+ socket, alias), firewalld (+ alias), so network, Bluetooth, printing and the firewall work in the live session. The kiriOS packages' own `systemctl preset` calls create the same links during the build; listing them here makes the live session independent of that. |

### airootfs (other)

| Path | Status | Change and reason |
|---|---|---|
| `root/` (`.automated_script.sh`, `.zlogin`, `.gnupg/scdaemon.conf`) | Deleted | Root console auto-run script, zsh login hook and smart-card config of the Arch install medium. |
| `usr/local/bin/Installation_guide` | Deleted | Arch install guide. |
| `usr/local/bin/livecd-sound`, `usr/local/share/livecd-sound/asound.conf.in` | Unchanged | Used by the speech boot entry. |
| `home/live/.config/kded_device_automounterrc` | New | Live session: nothing is mounted by itself (the installer partitions disks, which Plasma sees as new devices); drives open with one click. |
| `home/live/.config/kscreenlockerrc` | New | No screen lock in the live session. |
| `home/live/.config/powerdevilrc` | New | No dimming, blanking, suspend or lid action in the live session. |
| `home/live/.config/plasma-welcomerc` | New | No Welcome Center pop-up in the live session. |
| `home/live/.config/kiri-welcomerc` | New | Phase 7: the "Welcome to kiriOS" window does not open by itself in the live session (`[General] ShowOnStartup=false`, read by its autostart condition); it stays in the menu with a "You are trying kiriOS" banner. |
| `home/live/.config/kxkbrc` | New | Live keyboard layout (US) with the `Model=`/`LayoutList=`/`VariantList=` lines Calamares rewrites (`keyboard.conf` `configure.kwin: true`), so a layout chosen in the installer also applies to the live desktop before the password is typed. |
| `home/live/Desktop/kiri-install.desktop` (symlink) | New | → `/usr/share/applications/kiri-install.desktop` (from `kiri-live-overrides`). Plasma trusts it without a prompt because the link resolves into an applications directory (KDesktopFile::isAuthorizedDesktopFile). A copied file would not work: mkarchiso chowns all of /home/live to the live user after `file_permissions` are applied, so "root-owned" cannot be kept. |

The live user's home is removed from installed systems by Calamares' removeuser
(`userdel -r`).

## Package list (`packages.x86_64`)

Everything on the ISO is copied to every installed PC, so releng's rescue and
command-line tools are dropped. Names checked with `pacman -Si` on 2026-12-08.

### Kept from releng (47)

alsa-utils, amd-ucode, base, bolt, brltty, btrfs-progs, cryptsetup, diffutils,
dmidecode, dnsmasq (NetworkManager hotspot/connection sharing), dosfstools,
e2fsprogs, edk2-shell (GRUB "UEFI Shell" entry; removed by the installer),
efibootmgr, espeakup, exfatprogs, fatresize, grub, intel-ucode, less,
linux-firmware, linux-firmware-marvell, livecd-sounds, lvm2, memtest86+,
memtest86+-efi, mkinitcpio, mkinitcpio-archiso, modemmanager, mtools, nano,
ntfsprogs, parted, ppp (USB/4G modems that dial with PPP), reflector, rsync
(Calamares unpackfs), smartmontools, sof-firmware, squashfs-tools (Calamares
unpackfs), sudo, syslinux, usb_modeswitch, usbmuxd, usbutils, wireless-regdb,
wpa_supplicant (NetworkManager's Wi-Fi back-end), xdg-utils.

### Dropped from releng

| Package(s) | Why |
|---|---|
| linux | Replaced by linux-lts (owner requirement). |
| archinstall, arch-install-scripts | Terminal installers; Calamares installs kiriOS. |
| clonezilla, partclone, partimage, fsarchiver, ddrescue, testdisk, gpart, gptfdisk | Terminal rescue/imaging tools. |
| cloud-init | Cloud images only. |
| mkinitcpio-nfs-utils, nbd, nfs-utils, open-iscsi | PXE/network boot and network block devices. |
| hyperv, open-vm-tools, qemu-guest-agent, virtualbox-guest-utils-nox | VM guest daemons; not needed on real PCs (could return later for VM users). |
| iwd, dhcpcd, systemd-resolvconf, iw, wireless_tools, wvdial, ethtool, ndisc6 | NetworkManager (internal DHCP, wpa_supplicant) does networking. |
| openssh, openconnect, openvpn, pptpclient, vpnc, xl2tpd | No SSH server; VPN support, if wanted, comes as NetworkManager plugins via kiri-meta. |
| bind, ldns, lftp, lynx, irssi, nmap, tcpdump, darkhttpd | Terminal network tools. |
| man-db, man-pages, vim, mc, screen, tmux, zsh, grml-zsh-config, gpm, terminus-font | Terminal tools; nano stays for IT staff. |
| foot-terminfo, ghostty-terminfo, kitty-terminfo, kmscon-terminfo, rxvt-unicode-terminfo | Only for remote terminals. |
| bcachefs-tools, f2fs-tools, jfsutils, nilfs-utils, xfsprogs, udftools, dmraid, mdadm | File systems/RAID kiriOS does not offer. |
| hdparm, sdparm, sg3_utils, lsscsi, nvme-cli, mmc-utils, pv | Low-level disk tools. |
| b43-fwcutter | Needs a manual firmware download in a terminal. |
| pcsclite, openpgp-card-tools, sequoia-sq, libfido2, libusb-compat, tpm2-tools, tpm2-tss | Smart-card/TPM/OpenPGP tools; dependencies pull in what is needed. |
| refind | Second boot manager; kiriOS uses GRUB. |

### Added for kiriOS

linux-lts, linux-lts-headers (DKMS for NVIDIA 580xx offline), kiri-meta (the
whole kiriOS set), plasma-meta, plasma-login-manager, xorg-xwayland (the
installer window runs through XWayland), kiri-live-overrides,
kiri-calamares-config, calamares, ckbcomp, os-prober, snapper, snap-pac,
grub-btrfs, inotify-tools (grub-btrfsd needs inotifywait), plymouth, which
(Calamares detects plymouth with `which`), orca (screen reader for the speech
entry, D8; stays on installed PCs for Plasma's screen-reader setting), ttf-jetbrains-mono (kiri brand 2026-12-10: version numbers in kiri-welcome's About page).

livecd-sounds (kept from releng) is only used by the speech boot path; it is
removed from installed PCs by `packages@kiri_removelive` in
kiri-calamares-config.

## Live-only package `kiri-live-overrides` (not a releng file)

Releng has no equivalent; listed here because two releng files moved into it
(journald and logind drop-ins, above). The installer removes the package, so
none of its files reach an installed system.

It also carries the graphical half of the speech boot entry (D8): releng's
entry relied on root's console auto-login, so speakup read a shell. kiriOS
starts the Plasma desktop on tty1 instead, so speakup alone would fall silent
after start-up. `/etc/xdg/autostart/kiri-live-screenreader.desktop` runs
`/usr/lib/kiri-live-overrides/kiri-live-screenreader`, which, only when
`/proc/cmdline` has `accessibility=on`, sets Plasma's screen-reader setting
(`kaccessrc [ScreenReader] Enabled=true`) and starts `orca --replace`. With
that boot option, `kiri-install-launcher` also gives the root Calamares the
live user's session-bus and accessibility-bus addresses, so Orca can read the
installer.

## Phase 6 (updates): files added next to Arch packages

This section is not about the releng profile. It lists how the Phase 6 packages
change the behaviour of **Arch** packages on installed PCs. **No file owned by an
Arch package is replaced or edited by a package.** Everything is a new file in a
directory the upstream program reads (drop-ins, `.d` folders, hooks), so Arch updates
apply unchanged. Two settings are written by the installer into Arch-owned `backup=`
config files that are meant for the administrator and have no drop-in directory:
`/etc/default/grub` (Calamares' grubcfg) and `/etc/plymouth/plymouthd.conf` (the boot
splash theme, row below).
Re-check these when the upstream package changes (Phase 8).

| Our file (package) | Upstream program it affects | What it does | Re-check when |
|---|---|---|---|
| `/etc/grub.d/09_kiri_recovery` (kiri-update) | grub (`grub-mkconfig`) | Static snippet: sources `${prefix}/kiri-recovery.cfg` if it exists (the "safety copy" entry during an update) | grub changes its script order or `prefix` handling |
| `/usr/lib/systemd/system-generators/kiri-update-safe-generator` (kiri-update) | systemd (`systemd-remount-fs.service`) | Masks it for one boot, only when the cmdline has `kiri.safe=1` (it fails on the overlay root of a snapshot boot) | systemd changes remount-fs |
| `/usr/lib/systemd/system/archlinux-keyring-wkd-sync.service.d/50-kiri-metered.conf` (kiri-update) | archlinux-keyring | `ExecCondition=` skips the weekly key refresh on metered links | the unit is renamed or changes `Exec*` |
| `/usr/share/libalpm/hooks/zz-kiri-update-record.hook` (kiri-update) | pacman | After any transaction, marks the update plan stale | pacman hook format |
| `/usr/lib/systemd/system/paccache.service.d/50-kiri.conf` (kiri-pacific-defaults) | pacman-contrib (`paccache.service`, run weekly by `paccache.timer`) | Empty `ExecStart=`, then `paccache -r -k2 $PACCACHE_ARGS`: keeps 2 versions of each package instead of 3 (design §2.4: roll back without downloading again, but save disk space). An admin can still set `PACCACHE_ARGS` in `/etc/conf.d/pacman-contrib` | `paccache.service` changes its `ExecStart` or environment file |
| `/usr/lib/systemd/system/pacoloco.service.d/50-kiri.conf` (kiri-cache-server) | pacoloco | Empty `ExecStart=`, then `ExecStart=/usr/bin/pacoloco -config /etc/kiri/pacoloco.yaml`; `ExecStartPre=+` refuses to start without firewalld and writes the mirror lists (into root-owned `/run/kiri-cache-server`, from tmpfiles, not `RuntimeDirectory=`, which would be the pacoloco user's); `ExecStartPost=+`/`ExecStopPost=+` open and close the subnet rule; `Wants=` our hourly timer and mirrors path unit; `ConditionPathExists=!/run/archiso`. Arch's `/etc/pacoloco.yaml` is not used or edited | pacoloco's unit changes `ExecStart`, `User=`, `KillMode=`, or the `-config` flag (checked: pacoloco 1.9-1) |
| `/usr/lib/systemd/system/kiri-cache-server-mirrors.{path,service}` (kiri-cache-server) | pacoloco | Watches `/etc/pacman.d/mirrorlist` and `kiri-mirrorlist`; a running cache is restarted when its generated lists would change, so it follows "Find a faster download server" and a moved `[kiri]` at once | — |
| `/etc/kiri/pacoloco.yaml` (kiri-cache-server) | pacoloco | Our config: `cache_dir` (not `cache_prefix`, which 1.9 ignores silently), port 9129, `purge_files_after: 5184000`, no `prefetch:`; repos read `mirrorlist:` files written at start from `/etc/pacman.d/mirrorlist` and `/etc/pacman.d/kiri-mirrorlist` (pacoloco strips `$repo/os/$arch` from `Server =` lines, checked 2026-12-09) | new pacoloco config keys or mirrorlist parsing |
| `/usr/lib/systemd/system-preset/50-kiri-cache-server.preset` (kiri-cache-server) | pacoloco | `disable pacoloco.service`: the cache is off until an admin turns it on | — |
| `/usr/lib/firewalld/services/kiri-cache.xml`, `/usr/lib/firewalld/zones/kiri-office.xml` (kiri-cache-server) | firewalld | New service (9129/tcp) and a new zone (same services as our `kiri` zone). The port is opened only by a runtime rich rule limited to the office subnet; the `kiri` zone is never changed | firewalld XML schema |
| `/usr/lib/NetworkManager/dispatcher.d/50-kiri-cache-server` (kiri-cache-server) | NetworkManager | Stops pacoloco while this PC's primary connection is metered, starts it again when it isn't, re-syncs the subnet rule; does nothing while the cache is off (the hourly timer and `set-connection-cost` run the same check) | NM dispatcher actions/environment (`pre-down` only reaches `dispatcher.d/pre-down.d/`, so it is not used) |
| `/etc/avahi/services/kiri-cache.service` (copied from `/usr/share/kiri-cache-server/` by kiri-update-admin, only while the cache is on) | avahi | Announces `_kiri-cache._tcp` on 9129 | avahi service-file format |
| `GRUB_BTRFS_SUBMENUNAME='kiriOS safety copies'` in `/etc/default/grub` (written by Calamares from kiri-calamares-config `grubcfg.conf`, like our other GRUB defaults) | grub-btrfs | Names the snapshot submenu "kiriOS safety copies" instead of grub-btrfs's default name (plain English, the same word the Updates window uses). grub-btrfs 4.14 sources `/etc/default/grub` after its own config, so this wins | grub-btrfs stops reading `/etc/default/grub` |
| `GRUB_DISABLE_BOOTNEXT='true'` in `/etc/default/grub` (written by Calamares from kiri-calamares-config `grubcfg.conf`, -7, 2026-12-09) | grub (`/etc/grub.d/31_efi_bootnext`, GRUB 2.16) | Stops `grub-mkconfig` from adding one "(EFI BootNext)" menu entry for each firmware boot option. On UEFI these pushed "kiriOS safety copies" down to line 9; now it is line 3 (install-uefi-bootnext.md). This is grub's own switch: `31_efi_bootnext` exits when it is `true`, and `grub-mkconfig` exports it. "UEFI Firmware Settings" (`30_uefi-firmware`) has no switch and stays. Owner decision 2026-12-09 | grub renames the variable or the script (checked: grub 2:2.16-1) |
| `/usr/lib/udev/rules.d/70-kiri-update-usb.rules`, `/usr/lib/systemd/user/kiri-update-usb.service` (kiri-update, -15) | systemd-udevd, systemd user manager | When a USB drive or SD card with a file system appears, `SYSTEMD_USER_WANTS` starts our user unit in each logged-in user's session; it waits up to 60 s for the desktop to mount the drive and, if it has `kiriOS-updates/manifest.json`, the tray offers "Updates found on this USB stick" (design §7). No `RUN`, nothing as root | udev's `SYSTEMD_USER_WANTS` semantics, or `99-systemd.rules` stops tagging block devices |
| `/etc/xdg/systemsettingsrc`, `/etc/xdg/plasmashellrc`, `/etc/xdg/krunnerrc` (kiri-desktop-defaults, -3) | systemsettings, plasma-workspace (launcher search), krunner, discover (`kcm_updates`) | KDE kiosk `[KDE Control Module Restrictions][$i] kcm_updates=false`: hides Discover's "Software Update" settings page in System Settings and in search, so "Updates" is the one place for updates. `KAuthorized::authorizeControlModule` (called by `systemsettings` and `krunner_systemsettings.so`, checked in systemsettings 6.8.4) reads the program's own config cascaded with kdeglobals; `/etc/xdg/kdeglobals` itself is owned by extra/deepin-kwin, so it is not used. None of the three files is owned by an Arch package (`pacman -F`, 2026-12-09) | the KCM's plugin id changes, or systemsettings stops checking KAuthorized |
| `[Daemon] Theme=kirios` in `/etc/plymouth/plymouthd.conf` (written during installation by kiri-calamares-config's `kiri-plymouth` step with plymouth's own `plymouth-set-default-theme kirios`, before the initramfs is built; 2026-12-09) | plymouth | Makes our splash (`/usr/share/plymouth/themes/kirios/`, kiri-branding) the boot/shutdown splash instead of Arch's default `bgrt`, which shows the Arch logo when the firmware has none. **This is the one Arch-owned file we change**, and only its content, as an administrator would: plymouthd reads its theme only from this file (plymouth's "Administrator customizations go in this file") or `/usr/share/plymouth/plymouthd.defaults` (overwritten on upgrades); there is no drop-in directory (checked: plymouth 26.134.222-3, `strings plymouthd`). It is a `backup=` file, so pacman keeps our value and writes `.pacnew` on an upgrade. Never done by a package scriptlet. Machines installed before kiri-calamares-config -6 keep `bgrt` until an admin runs the same command plus `mkinitcpio -P` | plymouth adds a conf.d directory (then switch to a drop-in), or renames/removes `plymouth-set-default-theme` |

## Phase 7 (Welcome window): files added next to Arch packages

Like Phase 6, this is not about the releng profile: it lists how the Phase 7 packages change the
behaviour of **Arch** packages on installed PCs. No file owned by an Arch package is replaced; every
row is a new file in a place the upstream program reads, or (last three rows) a setting changed only
through the upstream program's own interface. Checked with `pacman -F` on 2026-12-09: none of the
three files is owned by an Arch package. Re-check when the upstream package changes (Phase 8).

| Our file (package) | Upstream program it affects | What it does | Re-check when |
|---|---|---|---|
| `/etc/udisks2/mount_options.conf` (kiri-desktop-defaults, `backup=`) | udisks2 | `[defaults] ntfs_drivers=ntfs,ntfs3`: Windows (NTFS) drives are mounted with ntfs-3g first and the kernel's ntfs3 driver only as the fallback, because ntfs-3g opens a drive that Windows left hibernated ("Fast Startup") read-only by itself, while ntfs3 would mount it read-write (design §8, R1). "ntfs" keeps udisks' own ntfs default options (`uid=`, `gid=`, `windows_names`). udisks2 ships only `mount_options.conf.example`; the syntax and the `ntfs_drivers` key are from that file (udisks2 2.12) | udisks2 changes the config syntax, the key name, or its default driver order |
| `/etc/xdg/plasma-welcomerc` (kiri-desktop-defaults, `backup=`): `LastSeenVersion=6.8.4` added to the Phase 4 file (`ShowUpdatePage=false`) | plasma-welcome (KDE's Welcome Center) | KConfig cascades `/etc/xdg`, so plasma-welcome treats every user as already welcomed and does not open next to "Welcome to kiriOS" at the first sign-in (design §10.2, verified in the VM with Plasma 6.8.4). An older value than the running Plasma is harmless while `ShowUpdatePage=false`. KDE's tour stays one click away (Help, "Plasma basics") | plasma-welcome renames the key or starts its tour by another rule; raise the value only if KDE's tour should come back |
| `/etc/xdg/autostart/org.kirios.Welcome.desktop` (kiri-welcome) | Plasma's autostart (systemd-xdg-autostart-generator, `kde-systemd-start-condition`) | Starts `kiri-welcome --autostart` at sign-in while `X-KDE-autostart-condition=kiri-welcomerc:General:ShowOnStartup:true` holds (missing key = true, so each user sees it once; closing it writes `false` unless the tick box is ticked). On a PC that already has users when kiri-welcome is first installed (an update that pulls in kiri-meta -8), each of them also sees it once: chosen on purpose, see design §10.1 | Plasma changes the `X-KDE-autostart-condition` syntax or stops honouring it |
| Flathub `subset` of the system remote (kiri-desktop-defaults' install script, Phase 3, and the Welcome window's admin switch) | flatpak | Set only with flatpak's own `flatpak remote-modify --system --subset=…` (through flatpak-system-helper and polkit for the switch); no file is written by us | flatpak renames `--subset` |
| `/etc/locale.gen` lines (kiri-pacific-defaults' install script, Phase 3 plus the Phase 7 picker locales `en_AU`, `en_GB`, `fr_FR`, `sm_WS`, `to_TO`, `niu_NU`, `tpi_PG`, `bi_VU`) | glibc (`locale-gen`) | Uncomments (or appends) exact lines of glibc's own list, add-only, then runs `locale-gen`; `/etc/locale.gen` is glibc's `backup=` file meant for the administrator | glibc renames a locale in `SUPPORTED` |
| `LC_*` lines in `/etc/locale.conf` and the system time zone (written only by systemd-localed and systemd-timedated over D-Bus, when a user presses "Use these settings" in the Welcome window's country page and polkit allows it) | systemd (localed, timedated), Plasma (`plasma-localerc`) | The country picker never changes `LANG`: it sets the `LC_*` format variables to the country's locale and leaves out values equal to `LANG`, because localed drops every `LC_*` that equals `LANG` when it writes `/etc/locale.conf`, and Plasma pins each user's own `LANG` at the first sign-in (seen in the VM, `docs/test-results/phase7/logs/localed-simplify.log`). "Use French for everything" adds `LC_MESSAGES=fr_FR.UTF-8`. `/etc/locale.conf` is not owned by any package (the installer writes it); the time zone is the `/etc/localtime` link | localed changes how it simplifies `locale.conf`, or Plasma stops passing the system `LC_*` through to the session |

### Added 2026-12-10: games (native Steam)

`steam`, `lib32-mesa`, `lib32-vulkan-radeon`, `lib32-vulkan-intel`, `gamemode`, `lib32-gamemode`
(all Arch; `steam` and the `lib32-*` from `[multilib]`, verified with `pacman -Si` on the builder
through a staged multilib config: steam 1.0.0.87-3, lib32-mesa 1:26.3.1-3, gamemode 1.8.2-3).

