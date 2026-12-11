# Phase 3 on Arch: test results (2026-12-08)

## What was built

All 17 packages were built in the clean Arch-only chroot (`build-packages.sh --test-key`) and signed with the throwaway test key.

| Package | What it does |
|---|---|
| kiri-meta (pkgrel 4) | Pulls in everything below plus linux-lts, firmware, Mesa/Vulkan, networking and Bluetooth |
| kiri-office | Office, mail, browser, PDF tools and fonts (Phase 2) |
| kiri-printing | CUPS, Avahi, driverless printing (ipp-usb, sane-airscan), all free drivers, print-manager. Enables cups and avahi, and adds mDNS to nsswitch (removed again on uninstall) |
| kiri-pacific-defaults | A4 paper; en_NZ, mi_NZ and en_US locales; timesyncd; paccache keeps 2 versions; static NZ/AU/SG Arch mirrorlist (installed by Phase 4) |
| kiri-desktop-defaults | Plasma without PackageKit or fwupd; automount; polkit rule for internal drives (D9); Flatpak apps can see `/media`, `/run/media` and `/mnt`; Flathub verified-only (D4); Discover never updates unattended; firewalld `kiri` zone (printers, shares and DHCPv6 discovery work; no incoming services) |
| kiri-branding | kiriOS `/etc/os-release` (ID=kirios, ID_LIKE=arch; the stock symlink comes back on removal), vaka icons, About page "Based on Arch Linux", wallpaper, Plymouth theme (selected in Phase 4) |
| kiri-hwdetect | Picks the NVIDIA driver per GPU from NVIDIA's own supported-chips list. Has a GUI entry "Check my graphics driver" (kdialog + pkexec) |
| kiri-keyring, kiri-mirrorlist, kiri-update | Unchanged from Phase 2 |
| splix 2.0.2, brlaser 6.2.8, epson-inkjet-printer-escpr 1.8.10 | Free printer drivers, vendored from the AUR, reviewed and built from upstream source |
| nvidia-580xx-utils, nvidia-580xx-dkms, opencl-nvidia-580xx 580.196.11 | NVIDIA legacy driver for GTX 9xx/10xx (D3). Split package. NVIDIA licence §2.5 change notices are on every patch |

Each kiri-* package and each vendored recipe was written by one agent, then adversarially reviewed by another. A third agent checked and fixed the review findings. The important findings, all fixed:
- kiri-hwdetect: driver swap used `-Rns`, which also removed libraries shared by both NVIDIA driver sets.
- kiri-hwdetect: switcheroo-control was installed but never enabled.
- kiri-hwdetect: unknown NVIDIA IDs were classified wrongly.
- Firewall zone: it opened the wsdd *host* service; it now opens client discovery only.
- nvidia-580xx: the driver-swap sequence needed a fix.

## Results

| Test | Result | Log |
|---|---|---|
| `test-build-guards.sh` | 34/34 | test-build-guards.log |
| `test-repo.sh` (fresh Arch root) | 19/19 | test-repo.log |
| `test-meta.sh` (fresh Arch Plasma root, `pacman -S kiri-meta`) | **58/58** | test-meta.log |
| Build of all packages | OK | build-packages.log |

`test-meta.sh` runs on a root created with `pacstrap base plasma-meta`. It adds `[kiri]` with `add-kiri-repo.sh`, then installs `kiri-meta` and checks:
- no PackageKit or fwupd
- linux-lts
- `pacman -Qkk` and `-Dk` clean
- branding
- A4 paper, locales and mirrorlist
- nsswitch
- 8 services enabled, ipp-usb and cups-browsed left off
- firewalld default zone `kiri`
- automount and the polkit rule
- the Flatpak override
- Flathub verified-only
- Discover updates
- kiri-hwdetect on 5 fake GPU layouts
- removing kiri-printing or kiri-branding undoes its edits, and reinstalling redoes them
- `pacman -Syu` clean
- the NVIDIA 580xx DKMS module builds for linux-lts 6.18.67

Result: 1096 packages, about 15 GB root.

## Problems found while testing (all fixed)

- **Build script.** It now allows split packages in `pkgs/aur/`, where the folder equals pkgbase. The upstream-overlap allowlist is now checked per pkgname.
- **Test script.** Three bugs:
  - The test root was owned by the build user, and systemd-tmpfiles refuses that.
  - `arch-chroot` mounts a fresh `/tmp`, which hid the fake GPU tree.
  - `kiri-hwdetect` exit code 10 ("change recommended") was treated as a failure.
- **Builder cache.** A broken download of nvidia-utils in the builder cache was caught by pacman's signature check and downloaded again.

## Not tested yet (needs a VM or real hardware)

The full list, per package, is in docs/PHASE3-HANDOVER.md. Main items:
- an actual Plasma session: automount, wallpaper and theme for new users, About page, Discover showing verified apps only
- Plymouth rendering
- printers and scanners on a real LAN
- the NVIDIA driver on real GTX and RTX cards
- the kdialog GUI flow of kiri-hwdetect
- the firewall on a real network
