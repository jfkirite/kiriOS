# kiriOS plan, version 2: based on Arch Linux

**Status:** approved 2026-12-08 (all decisions D1–D10). **Written:** 2026-12-08.
**Replaces:** the CachyOS-based plan, kept in [`research/phase0/PLAN-v1-cachyos.md`](research/phase0/PLAN-v1-cachyos.md).
**Evidence:** [`research/arch-rebase-research.txt`](research/arch-rebase-research.txt) and
[`research/phase3-packaging-research.txt`](research/phase3-packaging-research.txt). Every package
name below was checked in Arch `core`/`extra` on 2026-12-08.

**Cross-project audit (2026-12-13):** kiriOS is part of the kiri consistency audit in `C:/Users/Jay/Documents/Taxi Meter/docs/CONSISTENCY-AUDIT-PLAN.md` (Phase 1 = check and finish the uncommitted wordmark redraw; kiriOS results go in `HANDOFF.md` and the decision log below).

---

## 0. Why the plan changed

1. **CachyOS forbids it.** Its repository policy only lets the CachyOS team ship CachyOS
   packages in an ISO, or enable the CachyOS repo in another distribution
   ([CACHYOS-POLICY.md](CACHYOS-POLICY.md)). The owner chose to **rebase on plain Arch Linux**.
2. **Arch allows derivatives.** Its trademark policy lets us say "based on Arch Linux" in plain
   text. We must not use "Arch" in our name, package names or os-release `NAME`, and must not
   use the Arch logo anywhere in our branding. Arch packages and mirrors are free to use.
3. **New owner requirements (2026-12-08):**
   - **No terminal, ever, for users.** Every daily task has a GUI and works "hassle free like Windows".
   - **Flatpak (Flathub) is how users get extra apps.** The AUR never reaches users: no AUR
     helper, no AUR in any GUI.
   - **Drives just work.** USB sticks, SD cards, phones and second internal drives are detected and
     mounted automatically, and Flatpak apps can see them.
   - **Stable kernel:** `linux-lts`.

What stays the same: KDE Plasma, Rarotonga defaults, offline install, low-data updates,
snapshots against power cuts, the signed `[kiri]` repo listed last, and phase-by-phase work.

---

## 1. Base system

| Part | Choice | Notes |
|---|---|---|
| Repos | Arch `core` + `extra`, then `[kiri]` last | `multilib` (32-bit) off: only needed for Steam/Wine. Decision D5 |
| Kernel | `linux-lts` (6.18.67) only | Snapshots are the fallback. A mainline second entry doubles kernel and NVIDIA size. Decision D2 |
| Desktop | KDE Plasma 6 on Wayland | Familiar to Windows users |
| Login screen | `plasma-login-manager` (D11) | KDE's SDDM successor, in Arch `extra`; Calamares' displaymanager module supports it |
| Filesystem | btrfs with `snapper` + `snap-pac` | A snapshot before and after every update |
| Bootloader | GRUB + `grub-btrfs` | Boots old snapshots from the menu on BIOS and UEFI. The Limine snapshot tool is not in Arch |
| CPU level | Generic x86-64 | Arch only ships generic, so the CachyOS v3 problem disappears |
| Secure Boot | Off in v1 (documented) | Decision D7 |

---

## 2. The ISO (Phase 1 redo, then Phase 4)

- **Base profile:** archiso's own `releng` profile (from `extra/archiso`, version pinned in
  `iso-upstream.conf`). Copied into `iso/kiri-desktop/` and edited there. There's no third-party
  upstream to merge any more: the Phase 8 sync only diffs `releng` when a new archiso ships.
- **Changes to releng:**
  - Rebrand every string: `iso_name`, `iso_label`, `iso_publisher`, `iso_application`, boot menu
    titles and splash images.
  - Bootmodes `bios.syslinux` + `uefi.grub`. GRUB's `loopback.cfg` makes the ISO work from
    multi-ISO USB sticks.
  - Kernel `linux-lts` in all boot entries.
  - Add Plasma, the kiriOS packages, a live user with auto-login and a desktop icon "Install kiriOS".
  - Remove the rescue tools (archinstall, clonezilla, irssi, cloud-init and so on).
  - Keep the speech/braille boot entry only if we want blind users to be able to install (Decision D8).
- **Live session:** Firefox and LibreOffice usable before installing. USB sticks auto-mount on
  plug-in, but internal disks do **not**, so the installer never finds a mounted target disk.

---

## 3. Installer: Calamares (Phase 4)

- **Calamares 3.4.3 isn't in Arch's repos.** We build it from the official release tarball
  (codeberg.org/Calamares, pinned checksum and signature) into `[kiri]`, and the same for its
  small helper `ckbcomp`, which shows keyboard layout previews. It runs on the live ISO only and
  is removed from the installed system.
- **Our own config package `kiri-calamares-config`.** It's written from Calamares' upstream
  example configs, with the structure EndeavourOS uses for offline installs. No other distro's
  branding.
  - Pages: Welcome → Location → Keyboard → Software choices → Disk → User → Summary → Install → Finished.
  - **Offline by default:** `unpackfs` copies the live system to the disk. No internet is needed,
    because the live system already *is* the installed system (§6).
  - The steps after copying are: remove the live user and Calamares; write the online `pacman.conf`
    with `[kiri]` last; run `kiri-hwdetect` to install the right graphics driver from the ISO's
    small driver repo; then the bootloader and snapper setup.
- **Defaults** (all changeable in the installer):

  | Setting | Value |
  |---|---|
  | Timezone | Pacific/Rarotonga |
  | Locale | en_NZ.UTF-8, plus en_US (no mi_NZ since 2026-12-14: Cook Islands Māori, never NZ Māori) |
  | Keyboard | US, plus the Māori keyboard (macrons) (xkb `nz` `mao`) as a second layout, set through systemd-localed so Plasma picks it up |
  | Disk | btrfs with snapshots |

---

## 4. The `[kiri]` repository

> **2026-12-10 (owner):** `[kiri]` is a **build-time repository only**. Installed systems have no
> `[kiri]` section and update only from Arch (`core`, `extra`, `multilib`). kiriOS's own packages
> stay installed as local packages and change only with a newer ISO or a USB package bundle
> (`pacman -U`); the 580xx NVIDIA driver is frozen at the ISO's version. `kiri-mirrorlist` is no
> longer installed (kiri-meta -9).

**Our own packages** (all `kiri-`, all from this project):

| Package | Contents | Phase |
|---|---|---|
| `kiri-keyring`, `kiri-mirrorlist` | Done in Phase 2 | 2 |
| `kiri-meta` | Depends on everything below plus the hardware set (§8) | 3 |
| `kiri-office` | Office, mail, web, PDF, media, fonts (done; small changes in §5) | 3 |
| `kiri-printing` | CUPS, drivers, scanning, auto-discovery | 3 |
| `kiri-pacific-defaults` | Paper size, locales, regional mirrors, NTP | 3 |
| `kiri-desktop-defaults` | **New.** Drives, Flatpak, Discover and "no surprises" settings (§5, §6) | 3 |
| `kiri-branding` | os-release, logo (the kiriOS wordmark and coral app icon since 2026-12-13; first the vaka; `docs/branding/kiri-brand/`), wallpaper, boot splash, About page | 3 |
| `kiri-hwdetect` | **New.** Chooses the graphics driver (§8); used by the installer and by a GUI button | 3–4 |
| `kiri-update` | Ask-first, low-data, power-safe updater with a tray icon (implemented in Phase 6; plus `kiri-update-policy` and `kiri-cache-server`) | 6 |
| `kiri-welcome` | First-boot app with big buttons | 7 |
| `kiri-calamares-config` | Installer settings and slideshow (live ISO only) | 4 |

**Built by us from official upstream sources** (keeping their upstream names). We review each
recipe once, pin checksums, and rebuild in a clean chroot. Users never touch the AUR:

| Package | Why | Source |
|---|---|---|
| `calamares`, `ckbcomp` | The graphical installer | Calamares and Debian release tarballs |
| `splix`, `brlaser`, `epson-inkjet-printer-escpr` | Free printer drivers (Samsung, Brother, Epson) | OpenPrinting/GitHub/Epson, GPL |
| `nvidia-580xx-utils` (+ dkms) | GTX 9xx/10xx graphics cards; Arch dropped this driver branch | NVIDIA's official driver. Licence allows redistribution of the unmodified driver. Decision D3 |
| `lib32-nvidia-580xx-utils` | 32-bit part of the 580xx driver, for Steam (2026-12-10) | The same NVIDIA .run and sha256 as `nvidia-580xx-utils`; AUR recipe `lib32-nvidia-580xx-utils` (commit ba5d41b7a2b1) reviewed, unpacked in `prepare()`, no OpenCL split |

`build-packages.sh` already supports this (`pkgs/aur/<name>`, full dependency handling, name check).

---

## 5. Apps: Arch packages for the core, Flatpak for everything else

- **Preinstalled from Arch** (signed, same-day security updates, smaller than Flatpaks):
  LibreOffice (en-GB), Firefox (with our privacy policy file), Thunderbird, Okular, Gwenview,
  Spectacle, Ark, Kate, KCalc, VLC, pdfarranger and the font set. These are as in Phase 3, minus `onlyoffice-bin`.
- **The app store is Discover, Flatpak-only.**
  - Install `discover` + `flatpak` + `flatpak-kcm`, which adds the per-app "Application Permissions"
    page in Settings.
  - **Never** install `packagekit`/`packagekit-qt6`, so Discover can't touch Arch packages (no
    partial-upgrade breakage). Our `pacman.conf` also uses `NoExtract` for Discover's PackageKit and
    KDE-Store plugins and its stock update notifier. That disables them without changing the
    upstream package. CI fails if PackageKit ever appears.
  - Flathub is preconfigured (flatpak ships it).
  - **OnlyOffice moves to Flathub** (`org.onlyoffice.desktopeditors`, verified publisher), offered
    in the welcome app (Phase 7, "Get more apps"), showing its download size first. Measured on a new PC
    (2026-12-09): about 0.95 GB downloaded and 2.4 GB of disk space (the size check says "up to
    1.4 GB" because it counts every language part).
  - Zoom, Teams and Meet: use them in Firefox. Zoom's Flatpak downloads from Zoom at install and isn't verified,
    so it is hidden by D4. Skype has reached end of life and the official Teams app is no longer on Flathub;
    the welcome app offers the unofficial Portal for Teams and ZapZap (WhatsApp Web), marked as unofficial.
- **No surprise downloads:**
  - Discover's automatic updates are off and locked (`/etc/xdg/PlasmaDiscoverUpdates`).
  - Flatpak has no background updater.
  - App updates are shown together with system updates in `kiri-update`.
- **Decisions:** show only verified Flathub apps by default (D4)? Preinstall the common Flatpak
  runtimes on the ISO to save metered data later (D6)?

---

## 6. Drives that just work

All of this lives in `kiri-desktop-defaults`, and the installed system gets it from the start.

| What | How |
|---|---|
| USB sticks, SD cards, external disks | Plasma's automounter, switched on system-wide (`/etc/xdg/kded_device_automounterrc`, all four settings true; Plasma's defaults are all off). Mounted on plug-in and at login, shown in Dolphin |
| Second internal drive, Windows partition | Same automounter. A polkit rule (`50-kiri-udisks.rules`) lets the logged-in user mount internal drives with **no password prompt**. Decision D9: everyone, or admins only on shared school PCs |
| NTFS / exFAT / FAT | `ntfs-3g`, `exfatprogs`, `dosfstools` installed. Windows "Fast Startup" locks NTFS drives: the guide and welcome app explain it in plain English, and offer "open read-only" |
| Android phones (MTP), iPhones | `kio-extras` + `android-udev` + `usbmuxd`: plug in, pick "File transfer" or tap "Trust", and the phone opens in Dolphin |
| **Flatpak apps see the drives** | A system-wide Flatpak override grants every app `/media`, `/run/media` and `/mnt` (created at boot by a tmpfiles rule, so it never conflicts with the flatpak package and user changes are kept). The KDE file dialog (`xdg-desktop-portal-kde`) covers the rest |

"At start" means at login, like Windows. A drive that a background service needs before login
gets an installer-written `fstab` entry instead (rare; documented).

---

## 7. Nobody needs the terminal

| Task | GUI |
|---|---|
| Install or remove apps | Discover (Flathub) |
| Updates (system + apps) | `kiri-update` tray icon: size shown first, ask-first, battery check |
| Printers, scanners | Auto-discovery; Settings → Printers (`print-manager`, `system-config-printer`); `skanpage` |
| Wi-Fi, mobile data, hotspot, VPN | `plasma-nm` + ModemManager + `usb_modeswitch` |
| Bluetooth, sound, screens | `bluedevil`, `plasma-pa`, `kscreen` |
| Users, language, time, keyboard | Settings (`kcm_users`, region, `kcm_clock`, keyboard) |
| Firewall | `plasma-firewall` with `firewalld`, on by default |
| Disks, health | `partitionmanager`, `plasma-disks`, `filelight` |
| Undo a bad update | Updates → "Undo an update" (admin password); after a power cut the safety copy starts by itself and "Repair and restart" fixes it (Phase 6, docs/USER-GUIDE.md §3.8–3.9) |
| Backups to USB | `kup` |
| Windows shares | Dolphin (`smb://`); the welcome app's "Open a shared folder" (Phase 7). Sharing a folder *from* a kiriOS PC (right-click "Share") needs an `smb.conf` and a firewall switch, so it is deferred to after v1 (Phase 7 Q9) |
| Remote help from IT staff | `krdp` (Settings page) or `krfb`/`krdc` |
| Graphics driver | Welcome app "Check my graphics driver" runs `kiri-hwdetect` |

**What `kiri-update` does so users never meet Arch's manual steps:**
- Updates the keyrings first, so an offline-installed PC that stays offline for months still updates.
- Pauses and shows the news when Arch flags a "manual intervention" (kiriOS maintainers ship the fix in `[kiri]`).
- Snapshots before every update.
- Refuses to restart if the graphics driver didn't build for the new kernel.
- Only ever does full upgrades.

**Where the terminal still appears:** vendor printer drivers whose licence forbids redistribution
(Epson `escpr2`, HP plugin, Canon, Kyocera). Most of these printers work driverless anyway. For
the rest, `kiri-welcome` explains the steps and links to the vendor's support page ("My printer
isn't found"; Phase 7 Q8). It never installs vendor drivers itself in v1. Building drivers whose
licence allows it into `[kiri]` is decided later, per vendor.

---

## 8. Hardware and graphics

- **In every install:**
  - kernel: `linux-lts`
  - firmware: all `linux-firmware*` split packages, `sof-firmware`, `alsa-firmware`
  - graphics: `mesa`, `vulkan-radeon`, `vulkan-intel`, `intel-media-driver`, `libva-intel-driver`
  - connectivity: `bluez`, `networkmanager`, `modemmanager`, `usb_modeswitch`
  - CPU microcode: `intel-ucode`, `amd-ucode`
- **NVIDIA, chosen by `kiri-hwdetect`.** It reads the PCI IDs and NVIDIA's own supported-chips
  list (shipped in `nvidia-utils`):

  | Cards | Driver |
  |---|---|
  | RTX, GTX 16xx and newer (Turing+) | `nvidia-open-lts` + `nvidia-utils` (Arch, prebuilt) |
  | GTX 9xx/10xx, Titan V | `nvidia-580xx` from `[kiri]` (DKMS: compiles at install, with progress shown) |
  | Older (GTX 7xx and before) | `nouveau` (open driver, no install needed) |

  All three sets sit in a small driver repo on the ISO for offline installs. The real NVIDIA
  cards must be tested on real hardware (Phase 9).
- **Hybrid laptops:** add `nvidia-prime`/`switcheroo-control` so "Run on discrete GPU" appears in the menu.

---

## 9. Updates, snapshots, mirrors (Phase 6)

- Snapshots and rollback: §1 and §7.
- **Mirrors:** Arch has NZ, AU and SG mirrors, a big improvement over CachyOS. Ship a static,
  Pacific-biased mirrorlist. A "Find faster mirror" button runs `reflector` on demand, with no timer.
- `ParallelDownloads = 3`, `paccache` keeps 2 versions, and keyring syncs are automatic.
- **LAN cache:** `pacoloco` for offices and schools. **Update from USB:** as before.
- **Implemented in Phase 6** as `kiri-update`, `kiri-update-policy` and `kiri-cache-server`
  (docs/PHASE6-DESIGN.md; user guide docs/USER-GUIDE.md §3; maintainers
  docs/UPDATES-MAINTAINERS.md). "Find a faster download server" ranks NZ/AU/SG/US-west mirrors
  on demand; system updates are held until the kiriOS team has reviewed the Arch news.

---

## 10. Build environment

WSL2 distro `kirios-build` as now, but **Arch only**: remove `[cachyos]` from the builder and the
build chroot, so nothing CachyOS can leak into kiriOS packages or the ISO. The rest is unchanged
(`docs/BUILD.md`).

---

## 11. Rework of finished phases

| Phase | Rework | Status |
|---|---|---|
| 1 | Replace the CachyOS-Live-ISO download with archiso `releng`; rebuild the stock ISO and boot-test UEFI + BIOS | **Done 2026-12-08**: builder made Arch-only; releng ISO built and booted UEFI + BIOS (docs/test-results/phase1-arch/) |
| 2 | Builder and chroot to Arch-only; tests use an Arch root (`pacstrap base`) instead of CachyOS. The `[kiri]` design, keys and scripts stay | **Done 2026-12-08**: new chroot, all packages rebuilt, 19/19 repo checks and 34/34 guard checks (docs/test-results/phase2-arch/). A reviewed hardening pass added the downgrade, source-pinning, replaces/provides and Arch-only checks |
| 3 | `chwd`, `linux-cachyos-lts` and `onlyoffice-bin` out; `kiri-hwdetect`, `linux-lts` and `kiri-desktop-defaults` in; the branding package gets simpler (no CachyOS hooks to fight) | **Done 2026-12-08, approved by owner**: kiri-printing, kiri-pacific-defaults, kiri-desktop-defaults, kiri-branding, kiri-hwdetect written, each adversarially reviewed and fixed; splix, brlaser, epson-inkjet-printer-escpr and the nvidia-580xx-utils split package vendored and reviewed. All 17 packages built in the clean chroot; `test-meta.sh` 58/58 on a fresh Arch Plasma root, guards 34/34, repo 19/19 (docs/test-results/phase3-arch/). Phase 4 inputs: docs/PHASE3-HANDOVER.md |
| 4 | ISO + installer (new phase on Arch) | **Done 2026-12-08, approved by owner**: `iso/kiri-desktop` (releng 92-1 + Plasma + kiri-meta; diff in docs/UPSTREAM-DIFF.md), Calamares 3.4.3 built into `[kiri]` with a small locale patch, `kiri-calamares-config`, `kiri-live-overrides`, `ckbcomp`. ISO 3.3 GiB (zstd test build). Offline installs in QEMU on UEFI and BIOS with Rarotonga / en_NZ / us+nz(mao) / btrfs+snapper preselected, and both installed systems boot to the desktop (docs/test-results/phase4/). Three bugs found by the first install were fixed (locale, keyboard, sparse kernel that GRUB could not read) |
| 5 | Offline installation | **Done 2026-12-08, approved by owner**: offline NVIDIA driver repo on the ISO (`kirios/repo`, 17 packages, 855 MB; filled from `kiri-hwdetect --package-sets`, guarded and self-tested by build-iso.sh; design in docs/PHASE5-DESIGN.md). ISO 4.43 GB (zstd test build). `test-offline-repo.sh` 29/29 with no network (GTX 1080 with DKMS build, RTX 2060, Intel + GTX 1050). Full installs in QEMU with no network card on UEFI and BIOS boot to the desktop with CUPS/Avahi/NetworkManager active and LibreOffice working (docs/test-results/phase5/). NVIDIA must still be checked on real hardware. Also: five more kiriOS wallpapers in kiri-branding |
| 6 | Updates (`kiri-update`) | **Implemented 2026-12-09; approved by the owner 2026-12-09** (Q3–Q14 as proposed, Discover action kept, UEFI firmware entries hidden). Full design (docs/PHASE6-DESIGN.md); owner choices: System / Apps tick boxes + "Download only" instead of "Only security & drivers", wheel users install without a password, Finding A documented only; Q3–Q14 use the proposed answers until the owner reviews them (design §14). Packages (test key, repo/test): kiri-update 2026.12.09-15, kiri-update-policy -2, kiri-cache-server -2, kiri-meta 2026.12.08-7, kiri-calamares-config -6, kiri-desktop-defaults -3, kiri-hwdetect -3. Completeness-review fixes are in -15/-6 (review-15.md): the kiriOS Plymouth theme through the installer step and the live `plymouth.splash=kirios`, and the same-day news gap closed with UTC timestamps. **Phase 6 ISO** (iso.md): `out/kiri/kirios-2026.12.09-x86_64.iso`, an xz build of 4,282,449,920 bytes, SHA-256 `4a355288fe69206db0bf07ddcfb82bac4a15443cc12d216609968b1724d42add`. It carries these versions. test-offline-repo.sh 29/29 PASS, and the UEFI boot reaches the live desktop. **Tested:** 317 kiri-update unit tests in check() (incl. offscreen GUI tests; 102 page PNGs in English and a fake locale) and 31 kiri-cache-server tests; the §13 facts on the builder and throwaway UEFI/BIOS VMs; power-cut K-tests K0–K12 on UEFI and K3/K5/K8/K10/K11 on BIOS (on -7 to -9), a regression on -11 (UEFI K0, K1, K2b, K3, K6, K9c, K10, K12, K11 ×5; BIOS K3, K10, K11 ×2) and K0/K3 on -12, all PASS (K12 met only with Finding A: during a kernel update the normal GRUB entry shows "file not found", a key press returns to the menu and the safety copy boots); 14 other §12 VM tests PASS (vm-tests.md: metered, security boundary, pkexec fuzzing, size, disk, stop/resume, connection change, news, remedy, DKMS failure, USB on FAT32 offline, LAN cache stop/rogue, cache-server firewall); the window and tray in a real Plasma 6 session on -14 (gui-plasma.md). 12 bugs found by these tests were fixed (4 in -12, 8 GUI in -13/-14). **Not tested:** keyring-first with a new key, a forged policy in `extra.db`, Flatpak size accuracy and Flatpak updates end to end, Avahi discovery between two VMs (vm-tests.md 15–18); the battery rule outside unit tests; an offline install from the Phase 6 ISO (the GRUB submenu name and the splash on the installed system) and its BIOS boot; real power cuts and NVIDIA on real hardware (Phase 9). Docs: USER-GUIDE §3 (Updates), UPDATES-MAINTAINERS, BUILD |
| 7 | Welcome app (`kiri-welcome`) | **Approved by the owner 2026-12-09.** Implemented and tested in VMs 2026-12-09; awaiting the owner's OK.** Design docs/PHASE7-DESIGN.md (owner answers to §17 on 2026-12-09: the recommended answers, the app list as designed, vendor printer drivers as explanation + links only, the window opens at the first sign-in only with an opt-in tick box). Packages (test key, repo/test): kiri-welcome 2026.12.09-5 (new; -5: plain graphics names, depends on hwdata), kiri-update 2026.12.09-18 (`bring_forward`, private socket; -18: USB pages and `usb-import` accept removable drives only), kiri-hwdetect 2026.12.08-4 (metered guard, exit 11, `--allow-metered`; the GUI forwards to the welcome app), kiri-desktop-defaults -4 (`LastSeenVersion`, `ntfs_drivers=ntfs,ntfs3`), kiri-pacific-defaults -2 (picker locales), kiri-branding -4 (offline HTML user guide), kiri-meta -8 (depends on kiri-welcome); live `kiri-welcomerc` in the ISO profile. **Phase 7 ISO** (docs/test-results/phase7/iso.md): `out/kiri/kirios-2026.12.09-x86_64.iso`, xz, final build with the walkthrough fixes, SHA-256 `1ec5a07e…1ce51d`; the earlier Phase 7 build is in `out/phase7-first/`, the Phase 6 ISO in `out/phase6/`. **Tested:** kiri-welcome 131 unit tests in check() (cost matrix, share-address fuzzing, country data against tzdata/glibc, apps.json, NTFS classifier, hwdetect states, Flathub filter, autostart, root refusal, allow-list, kiri-update contract, .pot current; 103 offscreen page PNGs incl. 1024×600, 200 % and a fake locale), kiri-update 351; the verification run (simulated Fast Startup NTFS, T-SEC-4 polkit, OnlyOffice measured, power cut during a Flatpak install, KDE tour suppressed, `rar` via `LANGUAGE`); a real Plasma 6.8.4 walkthrough, 23/23 PASS (gui-plasma.md: first sign-in once, steps, Samoa, metered wait = 0 bytes, two real installs below the size shown, NTFS read-only offer, verified switch, a standard user refused without the password, live ISO); test-offline-repo.sh 29/29; UEFI live boot without the window; legacy BIOS live boot of the final build (live banner, greyed installs); **an offline UEFI install of the final ISO with `-nic none` throughout, 19/19 PASS** (install-offline.md: the window opens once at the installer user's first sign-in, steps work, country change with the password, step 3 skipped, every page within 1.5 s with offline texts, Help opens the offline guide, app installs say they need the internet, no kiri-welcome errors, no window at the second sign-in). 4 GUI bugs found and fixed (A–D); the two walkthrough observations fixed (kiri-update -18, kiri-welcome -5; the graphics fix confirmed in Plasma). **Not tested:** a real Windows Fast Startup disk; Orca and a keyboard-only pass in a real session; a connection turning metered during an app download in the VM (unit tests only); the graphics install path with a real NVIDIA card (Phase 9); a Samba server (Dolphin opened `smb://` but no share existed); Kiribati and New Caledonia picker paths and "Use French for everything" in the GUI (unit tests and a localed check only); the removable-drives-only rule against an internal automounted NTFS disk in Plasma (unit tests only). Owner items: the Flatpak download counter can run ahead of the network (the real downloads stayed below the size shown); kiri-update's mirror page shows the cost note, not "not connected", when there is no network. Docs: USER-GUIDE §2 (Welcome window chapter), BUILD, UPSTREAM-DIFF |
| 8 | CI/CD and staying in sync with Arch | **Approved by the owner 2026-12-09.** Written, not yet run on GitHub (needs the owner: GitHub repo, push, real signing subkey as an Actions secret). `.github/workflows/` packages.yml (changed packages, weekly upstream report), iso.yml (monthly draft release, smoke boot with a live-desktop check, signed checksum), upstream-sync.yml (weekly archiso releng diff as a pull request); `scripts/ci/in-container.sh`, `scripts/sync-upstream.sh`, `scripts/check-upstream.sh`. Checked locally: shell syntax, YAML, both scripts on the builder (upstream report found ckbcomp 1.250; archiso still 92-1). Free runners may lack disk for the ISO: fall back to the builder (docs/RELEASE.md) or a self-hosted runner |
| 9 | Testing and release | **Approved by the owner 2026-12-09.** Docs written: docs/RELEASE.md (versions, first-release owner steps, each release, how users check a download), docs/HARDWARE-TESTED.md (real power pull, battery, NVIDIA, Fast Startup checks added), USER-GUIDE chapters 1, 2.2, 2.4 and 4 (kiri-branding -5 carries the guide). **Real-hardware testing is for the owner and local IT staff.** |
| Docs | CLAUDE.md, BUILD.md, REPO.md, AI_README and HANDOFF updated | Done |

---

## 12. Decisions

| # | Question | Decision (all approved 2026-12-08) |
|---|---|---|
| D1 | Rebase on Arch | **Approved 2026-12-08** |
| D2 | Kernels | `linux-lts` only (simpler, smaller); add mainline later only if new laptops need it |
| D3 | GTX 9xx/10xx support | Build NVIDIA's 580xx driver into `[kiri]` (licence allows; needs a change notice for small patches). Otherwise these cards fall back to slow `nouveau` |
| D4 | Flathub: verified apps only? | Yes by default (hides unverified apps like Zoom); admins can switch it off in the welcome app |
| D5 | 32-bit (`multilib`) | **Changed 2026-12-10 (owner): on**, for native Steam. Arch's official `[multilib]` after `[extra]` in the build and installed `pacman.conf` |
| D6 | Preinstall Flatpak runtimes on the ISO | Only the one OnlyOffice needs, if OnlyOffice is chosen at install. **Dropped for v1** (Phase 7 Q14, 2026-12-09): it would add about 1 GB to the ISO; the welcome app's sized install is used instead |
| D7 | Secure Boot | v1: "turn it off" in the guide |
| D8 | Speech/braille installer entry | Keep (small, helps blind users) |
| D9 | Internal drives without password | All logged-in users on home/office PCs; admins only in a school edition later |
| D10 | Admin rights for Flatpak installs | First user is an admin (can install apps without a password, like Windows home); extra users created as standard users (need the admin password) |
| D11 | Login manager | **Approved 2026-12-08:** `plasma-login-manager` (KDE's new SDDM successor, in Arch `extra`; Calamares' displaymanager module supports it) instead of `sddm` (§1). Built and tested in Phase 4. Its login screen still shows Plasma's default wallpaper; branding it is a follow-up |
| — | Older decisions still open | ISO hosting (GitHub limit 2 GiB per file), GitHub name; the VLC and skanpage choices stand |

### Decision log

| Date | Decision | Status |
|---|---|---|
| 2026-12-08 | Original CachyOS plan approved | Superseded |
| 2026-12-08 | Build machine: WSL2 distro `kirios-build` | Approved |
| 2026-12-08 | No git for now; revisit at Phase 8 | Approved |
| 2026-12-08 | **Rebase on plain Arch**; no-terminal UX; Flatpak not AUR for users; auto-mounted drives visible to Flatpaks; `linux-lts` | **Approved by owner** |
| 2026-12-08 | Logo: the vaka (concept 2), files in `docs/branding/` | Approved by owner |
| 2026-12-08 | D2–D10 as recommended in §12 (linux-lts only; build NVIDIA 580xx; verified-only Flathub; no multilib; OnlyOffice runtime only if chosen; Secure Boot off; keep speech entry; internal drives without password; first user admin) | **Approved by owner** |
| 2026-12-08 | Phase 3 and Phase 4 approved; D11 `plasma-login-manager` approved; placeholder login/welcome screens are fine for now; make more kiriOS wallpapers | **Approved by owner** |

#### Decisions of 2026-12-10 (owner, after testing the ISO on a real PC)

| Date | Decision | Status |
|---|---|---|
| 2026-12-10 | Games: **native Steam preinstalled** (Arch `steam` from `[multilib]`, `lib32-mesa`, `lib32-vulkan-radeon`, `lib32-vulkan-intel`, `gamemode`, `lib32-gamemode`); kiri-hwdetect adds `lib32-nvidia-utils` / `lib32-nvidia-580xx-utils` when `[multilib]` is on. The Flathub "Games" page in kiri-welcome was dropped before it was built | **Owner decision** |
| 2026-12-10 | **Arch-only updates, no `[kiri]` repo on installed systems**; kiriOS's own packages update only via a newer ISO or a USB package bundle; the older-NVIDIA 580xx driver is frozen at the ISO version. `[kiri]` stays a local build-time repo for the ISO | **Owner decision** |
| 2026-12-10 | Arch news no longer holds updates (no maintainer reviews it); the Updates page shows "Arch Linux news: <latest headline>" with a link to archlinux.org/news (kiri-update -19) | **Owner decision** |
| 2026-12-10 | Real-PC fixes (Intel H610): kiri-update -20 refuses a clock only when it is **more than 2 days** before the newest installed BuildDate (the builder's Windows clock runs 10 h ahead of real UTC, so fresh installs saw "The date and time are wrong"); every button/check box/radio/menu label in kiri-update and kiri-welcome goes through `uitext.mn()` (`&` → `&&`) | Done |
| 2026-12-10 | Weather: no Plasma 6.8 weather provider's **search** finds any Cook Islands place (BBC lists only the country and the widget hides it; DWD skips station 91843 Rarotonga; NOAA/EnvCan are national). The BBC forecast for its place "Cook Islands" (id 1899402) works, so the kiriOS look-and-feel's own default layout adds a weather widget for Rarotonga next to the clock (kiri-branding -7). Re-applying the kiriOS global theme with "Desktop and window layout" restores it | Done |
| 2026-12-10 | Boot splash animated: two-step throbber = the vaka rocking on two drifting waves (48 frames rendered from SVG at build time, 2 s loop). The installed kernel line already had `splash` (Calamares adds it when plymouth is installed); the live boot stays a text boot | Done |
| 2026-12-10 | Graphics settings apps through kiri-hwdetect -6 (optional, offline repo): `nvidia-settings` with nvidia-open (same version as nvidia-utils), `lact` + `lactd.service` for AMD; none for Intel (Info Center) or 580xx (no matching Arch package; AUR nvidia-580xx-settings not built). kiri-welcome -6 shows "Open NVIDIA Settings / LACT" | Done |
| 2026-12-10 | Steam store video stutter: no supported system-wide default for Steam's per-user "GPU accelerated web views"/"hardware video decoding" → USER-GUIDE §2.10 tip. VA-API: intel-media-driver is installed (kiri-meta); Firefox 161 and VLC 3 (vlc-plugin-ffmpeg VA-API modules) use it by default, nothing changed | Done |
| 2026-12-10 | Installer slideshow redone (owner, after seeing it on a real PC): 10 colourful pages (own dark Pacific gradient each, own QML-drawn picture, the logo vaka sailing on moving waves, fade/slide-in; one 20 fps timer, stopped when hidden; white text ≥ 5:1 contrast, long text shrinks to fit). New pages: office documents (save as .docx/.xlsx/.pptx), PDFs and printing, two Steam pages (300 MB first start, data use, GPU web views + hardware video decoding, GameMode). **"AltGr" is never shown to users:** "hold the right Alt key (next to the space bar)". USER-GUIDE §2.12 (macrons) and a GameMode line in §2.10. kiri-calamares-config 2026.12.08-8, kiri-branding 2026.12.08-8. Renders: docs/test-results/slides/ | Done |
| 2026-12-10 | **kiri shared brand 2026-12-10** (owner): one vaka mark shared with Kiri Taxi (docs/branding/kiri-brand/), kiriOS sail coral `#F2784B`, hull/wordmark sand `#F6EFE3` on night `#0A0C12`; small mark < 48 px, standard 48-127 px, detailed vaka 128 px+ (all icons on a night tile so they read on light panels). Applied: icons (`kirios`, `org.kirios.Welcome`, new `org.kirios.Update` with a lagoon update badge), About logo, six wallpapers regenerated (gradients end in night; detailed vaka), login screen (Plasma Login Manager drop-in `/usr/lib/plasmalogin/plasmalogin.conf.d/50-kiri-branding.conf`) and lock screen (`/etc/xdg/kscreenlockerrc`) use the kiriOS wallpaper, Plymouth (night + ocean-glow `background.png`, detailed vaka rocking, teal dots instead of the progress bar, night/coral password field), Calamares (night sidebar, sand text, coral current page; detailed vaka; welcome banner with the wordmark; slideshow gradients end in night, sand text, coral/lagoon accents, standard mark sailing), kiri-welcome/kiri-update (night header with the lockup, coral primary buttons with night text, lagoon progress bars and live banner; UI stays Noto Sans; version on About in JetBrains Mono, `ttf-jetbrains-mono` added to the ISO list), boot menus (syslinux sand/coral on a night splash; GRUB live + installed `white/black`, highlight `black/light-red`, the nearest of GRUB's 16 colours). Plus Jakarta Sans only as outlines in artwork (no font package). Generator: `docs/branding/kiri-brand/tools/kirios-art.py`. kiri-branding 2026.12.08-9, kiri-calamares-config 2026.12.08-9, kiri-welcome 2026.12.09-7, kiri-update 2026.12.09-21. Previews: docs/test-results/rebrand/. ISO not rebuilt | Done (ISO rebuild pending) |
| 2026-12-13 | **kiri brand "Sail on the line" 2026-12-13** (owner adopted it from the ideas canvas): kiri is the master brand (kiri, kiri taxi, kiri driver, kiri admin, kiri errands, kiriOS); the mark is the round paddle k sailing on a wave line, which runs on under the name and shows status (grey off, product wave available, teal glow live, teal fill = progress with the k riding the front). kiriOS = coral sail, coral line, coral app tile with a night k, "OS" in coral. New kit files `k-*.svg` from `docs/branding/kiri-brand/tools/gen-k.py`; the vaka files are legacy. kiriOS artwork (kirios-art.py: icons, wallpapers, Plymouth, Calamares, welcome/update) not yet redrawn | Kit done; kiriOS artwork pending |
| 2026-12-13 | **kiri brand "Wordmark only" 2026-12-13** (owner, replaces "Sail on the line" the same day: "remove the k logo and the squiggly line. Just use kiri, but make the sub brand in its own color"; "kiri passenger app should just be black"): no k mark and no wave line. The logo is the word "kiri" (Plus Jakarta Sans 800, -0.045em, lowercase; sand on dark, night on light/colour) + the product word (700) in the product colour: kiri (passenger) black, plain "kiri"; taxi yellow `#F5C400`; driver orange `#FF8A3D`; admin mute `#9AA3B2`; errands green `#6FCF8E`; **kiriOS: "OS" in coral `#F2784B`**, coral app tile with "kiri" in night. Status line becomes a straight rounded bar (grey off, product colour available, teal glow live, teal fill progress). Kit files `wordmark-*`, `icon-*`, `icon-small-*`, `wordmark-white.svg`, `wordmark-paths.json` from `docs/branding/kiri-brand/tools/gen-wordmark.py`; `k-*` and the vaka are legacy. **One word, no gap** (owner, same day: "for kiri taxi - it's kiritaxi"): every product logo joins like kiriOS (0.01em, no word space) as kiritaxi, kiridriver, kiriadmin, kirierrands; only the colour change separates the parts (logos only; written names unchanged for now). **kiriOS artwork redrawn 2026-12-13** (`kirios-art.py` builds from the kit's `wordmark-paths.json` and `icon-*kirios.svg`): coral app icons (`kirios`, `org.kirios.Welcome`, `org.kirios.Update` with the lagoon badge), About logo = the coral tile, header wordmark for kiri-welcome/kiri-update, wordmark on the default wallpaper (= login + lock screen) only, other five wallpapers scenes only ("Sunset Vaka" renamed "Sunset"), Plymouth = wordmark + straight rounded bar filling teal (72 frames, two-step bar off in all modes), Calamares sidebar wordmark + banner + slideshow wordmark top right (sailing vaka removed, sea kept), syslinux splash with the wordmark. kiri-branding 2026.12.08-10, kiri-calamares-config 2026.12.08-12, kiri-welcome 2026.12.09-8, kiri-update 2026.12.09-22 (test key). Previews docs/test-results/rebrand-wordmark/. ISO not rebuilt | Kit done; kiriOS artwork redrawn (ISO rebuild pending) |
| 2026-12-13 | **Product names are one word everywhere, not only in logos** (owner 2026-12-13; supersedes "logos only; written names unchanged for now" in the row above): kiritaxi, kiridriver, kiriadmin, kirierrands, kiriOS in app labels, screen texts, notifications, alt/aria, titles, translations and docs; the passenger app is "kiri"; the trading name "Kiri Services" stays on receipts and legal text; "taxi" / "driver" / "errands" as ordinary words don't change. Kit README updated. (Row added 2026-12-13 during the consistency audit Phase 0; the artwork redraw above is committed as `c1e8d61`.) | **Approved by owner** |
| 2026-12-13 | **kiriOS artwork for "Wordmark only" approved** (owner, "Approve, commit it"; committed `c1e8d61`): coral tile icons, six wallpapers (only the default carries "kiriOS"), Plymouth wordmark + straight teal bar, Calamares sidebar/banner/slideshow wordmark. Open owner questions from audit Phase 1 (sea waves, coral "OS" contrast on three slides, thin coral lines, "Wayfinding Night", Welcome icon = kiriOS icon) are in Taxi Meter `docs/audit/2026-12-13/decisions.md`. |
| 2026-12-13 | **Audit decision sitting 1, kiriOS answers** (owner): sea in the installer slideshow and the wallpaper swell are allowed scenery (only the logo wave is banned), add a calm / no-motion path; darken the page just behind the coral "OS" on the three red slides; the thin coral header lines and the syslinux bar become grey (lines mean status); keep "Wayfinding Night"; the Welcome icon stays the kiriOS tile; the Update tray icon stays as it is; move `CORAL_SHADE` to the kit colour `#B4441E` (show before/after of Sunset first); old k/vaka kit files move to an archive folder. All fixes wait for audit Phase 9 (package rebuild with owner OK). |
| 2026-12-10 (recorded 2026-12-14) | GRUB menu highlight is **white/red** (`menu_color_highlight=white/red` in `grub.cfg` and `grubcfg.conf`): light-red as a background was unreadable, so the 2026-12-10 "black/light-red" above changed the same day (audit K-022). syslinux stays night text on coral. |
| 2026-12-14 | **Audit Phase 9, kiriOS fixes** (owner answers of sittings 1 and 2; nothing built, committed or pushed): `CORAL_SHADE` = the kit's on-light coral `#B4441E` in both `brand.py` and `kirios-art.py` (Sunset wallpaper changes very slightly; before/after in `docs/test-results/audit-phase9/`); the coral header line (Welcome, Update) and the BIOS boot-menu bar are grey `#262B38`; header PNG renamed `kirios-wordmark-96.png`; calm option: GRUB entry "kiriOS live / install, calm (no motion)" (`kiri.calm=1`; `accessibility=on` is calm too) makes `kiri-calm.service` write `/run/kiri/calm.qml`, the slideshow then stands still (no tick, 150 ms fade) and `kiri-plymouth` installs the still splash `kirios-calm`; darker page colour behind the wordmark on slides 02, 08, 10 ("OS" 4.6-5.2:1); kit: legacy files to `archive/`, legacy `sail` tokens removed, `kirios-ui` and `wallpaper` palette sections, `--kiri-accent`, taxi/driver on-light one step darker (`#866700`, `#B04F0E`), one-word titles; CI: brand gate job, no `iso.yml` schedule, no `packages.yml` push trigger. |
| 2026-12-14 | **No mi_NZ locale; "Māori keyboard (macrons)"** (owner, audit K-030 a): kiri-pacific-defaults -3 no longer generates `mi_NZ.UTF-8` (PCs that have it keep it); the `nz(mao)` keyboard stays (the only xkb layout that types ā ē ī ō ū) and users see it called "Māori keyboard (macrons)" (slide 8, user guide §2.12). |
| 2026-12-14 | **USB update bundle for installed PCs** (owner, sitting 2): `scripts/make-usb-bundle.sh --out DIR` copies the newest signed kiri-* packages (not the live-only ones) from `repo/release` with `install-kiri-update.sh` (SHA256SUMS, signatures checked against the PC's own kiri-keyring, only installed and newer packages, snapper safety copy, `pacman -U` with `LocalFileSigLevel = Required`). Test: `scripts/test-usb-bundle.sh`. Wallpaper dir `kiriOS-SunsetVaka` became `kiriOS-Sunset` (2026-12-13, K-020): no compat link (Plasma would list it twice); a PC that used it falls back to the kiriOS wallpaper, and the bundle README says to pick "kiriOS Sunset" again. |
