# kiriOS: Phase 0 plan

**Status:** draft for approval. **Researched:** 2026-12-08.
**Upstream examined:** `CachyOS/CachyOS-Live-ISO` @ `03b8f5e` (2026-12-08), `CachyOS/cachyos-calamares` @ `2462d7a` (branch `cachyos`), `CachyOS/chwd` @ `90ece32` (packaged chwd is still 1.25.0), CachyOS-PKGBUILDS @ `f881868`.

The evidence behind every claim here (file paths, line numbers, URLs, versions) is in [`docs/research/phase0/`](research/phase0/). `verify.md` there is an independent cross-check that corrected some of the first-pass findings.

---

## 0. Things that change the plan in CLAUDE.md

These are the findings where reality differs from what CLAUDE.md assumed. Decisions I need from you are collected in §10.

1. **There is only one upstream profile.** The ISO repo has a single `archiso/` profile, which is KDE Plasma (with plasma-login-manager). `buildiso.sh -p` only accepts `desktop`; any other value stops the build. "Copy the KDE profile to a new name" therefore means **our build script stages a copy of `archiso/` and overlays our files on it.** Nothing inside `iso/` gets edited (see §2).
2. **Upstream install is online-only, at three separate points.**
   - `cachyos-hello` refuses to launch the installer without internet. It checks cachyos.org and `versions.json`.
   - `calamares-online.sh` runs `pacman -Sy cachyos-calamares` before every launch.
   - Calamares itself treats `internet` as a hard requirement, ranks mirrors, pacstraps from the online mirrors and runs chwd online.

   CachyOS dropped its offline installer in release 24.05 ("to avoid extra maintenance work"). The leftover `settings_offline.conf` is dead code: it has no chwd step, no bootloader choice, and calls `chwd --is_nvidia_card`, a flag that was removed in 2024. **We build offline install ourselves (Phase 5). The design is in §5.**
3. **The installer enables CPU-optimised repos (v3/v4/znver4) by default.** CachyOS's v3 rebuilds carry a `.1` pkgrel, so pacman sees them as newer than the generic builds. If an offline install used generic packages and then enabled v3, **the first online update would re-download almost the whole system, several GB.** This is the most important data-cost finding. Proposal: kiriOS installs **generic x86-64** and leaves the optimised repos off by default, with an opt-in "optimise for this CPU" button that shows the download size.
4. **Package names that changed** (all verified):

   | Name in CLAUDE.md | Current status | Use instead |
   |---|---|---|
   | `p7zip` | gone | `7zip` (extra; provides/replaces p7zip) |
   | `libva-mesa-driver` | merged | provided by `mesa` |
   | `systemd-timesyncd` | not a package | part of `systemd`; just enable the unit |
   | `splix`, `brlaser`, `epson-inkjet-printer-escpr`, `-escpr2` | **AUR only now** | pre-build into `[kiri]` (licences in §7) |
   | `onlyoffice-bin` | **already built in `[cachyos]`** (10.0.0-1) | depend on it; **no** `[kiri]` rebuild needed |
   | `hunspell-en_nz`, Māori dictionary | don't exist anywhere | use `hunspell-en_gb`; see §7 |
   | (missing from list) | upstream's printing group also has these | add `foomatic-db-gutenprint-ppds`, `gsfonts`, `libcupsfilters`, `libppd`, `cups-browsed` |

5. **NVIDIA (the late-2025 restructure is confirmed).** chwd now chooses as follows:
   - **Turing and newer:** open modules, `nvidia-utils` 620.x plus prebuilt `linux-cachyos*-nvidia-open`.
   - **Maxwell, Pascal and Volta (GTX 9xx/10xx):** the 580xx legacy branch, `nvidia-580xx-*`.
   - **Kepler and older:** `nouveau`.

   The 470xx and 390xx profiles are gone. **The packaged chwd (1.25.0) uses DKMS for 580xx; git HEAD uses prebuilt modules.** The offline cache carries both sets until chwd 1.26 ships. Package list in §6.
6. **CachyOS rebrands every installed system on each `filesystem` upgrade.** `cachyos-hooks` is part of the installer's base packages, and its `os-release.hook` seds `/etc/os-release` back to `ID=cachyos`. `kiri-branding` will ship a later-sorting hook on the same triggers to put `ID=kirios` back. Two more places in the Calamares scripts hard-code "CachyOS": the Limine snapshot menu name and the "Fresh CachyOS Installation" snapshot description.
7. **Secure Boot is not supported upstream.** There is no shim, and the bootmodes are `bios.syslinux` + `uefi.grub`. The user guide must say "turn off Secure Boot". Adding shim later is possible but means more upstream drift.
8. **This Windows PC cannot build anything yet.** It has no WSL and no Docker/Podman. A Windows checkout of the ISO repo also breaks it: its 28 symlinks become text files. Phase 1 needs a Linux environment (§10, decision 1).
9. **GitHub Releases limits each file to under 2 GiB.** A 4–6 GB ISO cannot be a single release asset. `[kiri]` packages are small, so the package repo is fine on Releases. The ISO needs another host (§10, decision 2).

---

## 1. Base profile and editions

- **Base:** the upstream (and only) profile: KDE Plasma 6, Wayland, plasma-login-manager, Limine as the default bootloader. This is what CLAUDE.md asked for.
- **Edition name:** `kiriOS Desktop`. ISO file `kirios-desktop-YYYY.MM.iso`, label `KIRI_YYYYMM`.
- **Later and optional:** a "kiriOS Lite" XFCE edition for very old PCs. It would use the same overlay mechanism with a second package list (`packages.lite.add`) and LightDM. The Calamares desktop chooser already has an XFCE entry upstream. **Not in v1.0.**

---

## 2. How we customise the ISO without editing upstream files

### Design: overlay plus a staging copy

`scripts/build-iso.sh` works in these steps:

1. Download the CachyOS-Live-ISO commit pinned in `iso-upstream.conf`, check its SHA-256 and unpack it into `~/kirios-work/stage/` (changed from a git subtree on 2026-12-08, see the decision log). Below, "`iso/`" means this unpacked upstream copy.
2. Overlay `profile/archiso/**` onto `staging/archiso/`. This covers replaced and new airootfs files, boot splash images and our scripts.
3. Generate the package list with `packages_desktop.x86_64` + `profile/packages.add` − `profile/packages.remove`.
4. Append `profile/profiledef.append.sh` to the staged `profiledef.sh`. Bash takes the last assignment, so this sets `iso_name=kirios`, the label, the publisher, `file_permissions+=(…)` and `copytoram` handling.
5. Append the `[kiri]` repo stanza (after `[multilib]`) to three files:
   - the staged build `pacman.conf`
   - the live `airootfs/etc/pacman.conf`
   - `airootfs/etc/pacman-more.conf`, which is **the template the installer copies to the installed system**
6. Rebrand the boot menus (`grub.cfg`, `loopback.cfg`, `syslinux/*.cfg`, `efiboot` entries) with a sed that replaces the capitalised word `CachyOS` only. Menu ids and `linux-cachyos` paths stay intact.
7. Reproduce `prepare_profile()` from upstream `util-iso.sh` in about 30 lines:
   - grub version stamp
   - mirrorlist fetch
   - mask `cachyos-rate-mirrors.timer`
   - motd
   - display-manager symlink
   - `version-tag`, and `edition-tag=desktop` (cachyos-hello branches on this)
   - the same mkarchiso keyring-timer patch

   Then call `mkarchiso` directly. This avoids upstream's hard-coded `mv cachyos-….iso`, which breaks as soon as `iso_name` changes.
8. Build the offline repo into `staging/archiso/airootfs/opt/kiri-offline/` before mkarchiso runs (Phase 5).

**Upstream-sync guard:** the weekly sync PR (Phase 8) must flag any upstream change to `util-iso.sh` `prepare_profile` or `run_build`, because we mirror that logic.

### Files we ADD (all outside `iso/`)

```
profile/
  packages.add  packages.remove         # our live-ISO package delta
  profiledef.append.sh                  # iso_name/label/publisher/permissions
  pacman-kiri.snippet                   # [kiri] stanza
  archiso/
    grub/splash.png  syslinux/splash.png syslinux/splash1.png
    airootfs/etc/{os-release,hostname,locale.conf,localtime→Pacific/Rarotonga,vconsole.conf}
    airootfs/etc/skel/Desktop/install-kirios.desktop      # desktop icon
    airootfs/etc/skel/.config/autostart/cachyos-hello.desktop  # Hidden=true (its installer button is online-only)
    airootfs/usr/local/bin/kiri-installer.sh               # our offline-aware launcher
scripts/{build-iso.sh,build-packages.sh,test-vm.sh,sync-upstream.sh,build-offline-repo.sh}
pkgs/kiri-*/                            # see §4
```

The directory name `profile/` is a small addition to the layout in CLAUDE.md §3. It keeps every ISO-level override in one place.

### Files we MODIFY in `iso/`

**None.** If that ever becomes unavoidable, the change goes into `docs/UPSTREAM-DIFF.md`. `UPSTREAM-DIFF.md` will also list every *overlaid* (replaced) file, so upstream merges can be checked against them.

### Upstream quirks we inherit (record only, don't fix)

- `profiledef.sh` sets permissions on a `nvidia-module-loader` that no longer exists. mkarchiso only warns.
- `ci.build.sh` is stale.
- `removeun` and `removeun-online` are unreachable dead code.
- The syslinux default label does not match the entry names.

---

## 3. Installer (Calamares): where our defaults go

**How it's sourced upstream.** The `cachyos-calamares` package (3.4.2-10) contains all of the Calamares config: `settings_online.conf`, `/etc/calamares/modules/*.conf` (owned by the package), scripts and branding. There is no separate config repo. **We do not fork it, and we do not edit its files**: the package overwrites them, and upstream's launcher even reinstalls it at each run.

**Our hook: a `kiri-calamares-config` package plus our own launcher.**

- Install path: `/usr/share/kiri-calamares/`. It holds our `settings.conf`, *only* the module configs we override, the `kiri` branding (logo, slideshow) and our netinstall yaml.
- `kiri-installer.sh`, a new file:
  - does **not** `pacman -Sy` anything
  - populates keyrings from the local copies with `pacman-key --populate archlinux cachyos kiri`
  - runs Calamares through our own small pkexec wrapper, because upstream's `pkexec-wrapper` drops the `XDG_*` variables

  Calamares then reads our overrides first and falls back to upstream's `/etc/calamares/modules/*.conf` for everything else. That fallback uses `-X` with `XDG_CONFIG_DIRS`, and it is verified in the Calamares source (`Module.cpp:50-87`).
- If passing `XDG_*` through pkexec proves unreliable, the fallback is `calamares -c /usr/share/kiri-calamares`. That one is self-contained but needs a copy of every module config, which means more to re-sync.

### Our overrides (concrete keys)

| File | Change |
|---|---|
| `settings.conf` | Copy of `settings_online.conf` with these changes: `branding: kiri`; `welcome@kiri`; `shellprocess@kiri_pacman` replaces `initialize_pacman` + `before-online`; `packages@kiri`; a `shellprocess@kiri_post` step after the default `shellprocess`. |
| `welcome_kiri.conf` | `required: [storage, ram]`. Internet becomes a *warning* only. Remove geoip. |
| `locale.conf` | `region: "Pacific"`, `zone: "Rarotonga"`. geoip removed, so offline installs keep the default. |
| `users.conf` | `hostname.template: "kirios-${cpu}"`. Keep the upstream `defaultGroups`, which already include `lp`, `sys` and `wheel` for printer admin. |
| `partition.conf` | Keep `defaultFileSystemType: btrfs` (already the upstream default). |
| `packagechooser_bootloader.conf` | Keep `default: limine`: it gives btrfs snapshot boot on both BIOS and UEFI. **Hide systemd-boot**, because it gets no snapshots. |
| `packagechooser_desktop.conf` | Default `KDE-Desktop`, and offer only that choice in v1. |
| `netinstall.conf` | Local file only, using our yaml: a hidden, critical group `kiriOS` (`kiri-keyring kiri-mirrorlist kiri-meta`) plus a few optional extras. Upstream fetches from GitHub first. |
| `pacstrap.conf` | Add `kiri-keyring kiri-mirrorlist` to `basePackages` so `[kiri]` is trusted before the packages step. |
| `packages_kiri.conf` | `update_db: true`, `update_system: false`. No full upgrade at install, to save data. |
| `shellprocess_kiri_pacman.conf` | Copy the mirrorlists and keyring; write the target `pacman.conf` from our template with `[kiri]` last; **no `detect-architecture`** (§0.3); mirror ranking optional with a short timeout. Offline mode bind-mounts the local repo (§5). |
| `shellprocess_kiri_post.conf` | Add `mi_NZ.UTF-8` and `en_US.UTF-8` to `locale.gen` and run `locale-gen`. Set the US + `nz(mao)` keyboard layouts (Calamares has no "second layout" key). Rebrand the Limine snapshot name and the install-snapshot description. Restore the online `pacman.conf` after an offline install. |

### Defaults (all still changeable in the installer)

| Setting | Value |
|---|---|
| Timezone | Pacific/Rarotonga |
| Locale | en_NZ.UTF-8, plus mi_NZ and en_US generated |
| Keyboard | US, plus NZ Māori as a second layout |
| Filesystem | btrfs, with Limine + snapper snapshots |
| Install mode | "Offline install (recommended)" by default |

Open item: Calamares derives LANG from the chosen language and zone, and the Cook Islands have no glibc locale. We must confirm in a VM that Rarotonga ends up as `en_NZ.UTF-8`. If it doesn't, `kiri_post` sets it explicitly when the user left the default.

**chwd** runs exactly as upstream does: the Calamares `chwd` module runs `chwd --autoconfigure` in the target. In offline mode it resolves against the local repo (§5).

**Live session.**
- Upstream already has `liveuser` auto-login.
- We add a desktop icon "Install kiriOS" that runs `kiri-installer.sh`. Upstream has none: its installer is only reachable through the online-gated Hello button.
- We put Firefox and LibreOffice on the live ISO so people can try them.
- We disable the Hello autostart in the live session.

---

## 4. The `[kiri]` overlay repo and packages

| Package | Contents |
|---|---|
| `kiri-keyring` | Our public key, plus `kiri-trusted`. `pacman-key --populate` (with no args) picks it up automatically, on the live ISO too. |
| `kiri-mirrorlist` | `/etc/pacman.d/kiri-mirrorlist` with the GitHub Releases URL (rolling tag `repo`). |
| `kiri-meta` | Depends on `kiri-office kiri-printing kiri-pacific-defaults kiri-branding kiri-update chwd`. |
| `kiri-office` | The office set in §6. `onlyoffice-bin` comes from `[cachyos]`. |
| `kiri-printing` | The printing set in §6. Enables `cups.socket`, `avahi-daemon`, `ipp-usb`. Adds `mdns_minimal [NOTFOUND=return]` to `hosts:` in `nsswitch.conf` with an idempotent install script, so it never ships the file. |
| `kiri-pacific-defaults` | Contents below. |
| `kiri-branding` | Contents below. |
| `kiri-calamares-config` | §3. ISO only, not installed on targets. |
| `kiri-update` | Phase 6 (§8). |
| `kiri-welcome` | Phase 7. |
| AUR pre-builds | `splix`, `brlaser`, `epson-inkjet-printer-escpr` (GPL). `epson-inkjet-printer-escpr2` only after its EULA is reviewed. No `kiri-` prefix: the AUR names are kept. |

**`kiri-pacific-defaults`:**
- `/etc/papersize` = a4, plus the CUPS default A4 and the LibreOffice A4 and en-GB defaults
- locale.gen additions and keyboard layouts
- `/etc/conf.d/cachyos-rate-mirrors.env` with `RATE_MIRRORS_ENTRY_COUNTRY=NZ`. This is upstream's own hook, so no patch is needed.
- static fallback mirrors
- `ParallelDownloads = 3` via a drop-in or the installer template
- `paccache.timer` enabled (keep 2 versions). It is not enabled upstream.
- timesyncd enabled
- `/etc/xdg/PlasmaDiscoverUpdates` with no unattended or background update checks

**`kiri-branding`:**
- os-release (`ID=kirios`, `ID_LIKE="cachyos arch"`), with a `zz-kiri-os-release.hook` to win against `cachyos-hooks`
- wallpapers, the Plymouth theme, and an About/"Based on CachyOS" entry
- the Limine splash, which upstream's `bootloader.conf` points at a CachyOS image; we override that path in our config

**Repo rules:**
- `[kiri]` is always listed **last**, after `[multilib]`.
- Our own package names start with `kiri-`.
- **No epochs** in `[kiri]` versions, because GitHub renames `:` in asset names.
- Upload real copies of `kiri.db` and `kiri.files` (not symlinks), each with a `.sig`.

**Build:** `devtools` `makechrootpkg` (Arch extra 1.5.3) with a CachyOS-enabled `pacman.conf`. There is no CachyOS-specific devtools package.

**Signing:** a throwaway key for local tests. Generating the real key waits for your OK (CLAUDE.md rule 5).

---

## 5. Offline install: our design (Phase 5)

**Approach: a local repo on the ISO, using the normal upstream install flow.** Calamares still runs pacstrap → chwd → packages → bootloader → snapper setup as upstream does. Only the source of the packages changes.

1. **Build time.** `scripts/build-offline-repo.sh` resolves the full target package set against a **blank DB** with the repo order of the final system (`[cachyos]` → core → extra → multilib → `[kiri]`). The order matters: CachyOS overrides several Arch packages with a higher epoch, including linux-firmware, mesa and plymouth. The script then runs `pacman -Syw --cachedir` with `--dbpath /tmp/blank` and `repo-add --sign`, writing into `airootfs/opt/kiri-offline/`. The target package set is:
   - the pacstrap base + both kernels **and their headers** (upstream always installs the headers)
   - every bootloader option (limine, grub, refind) with their snapshot packages: `cachyos-snapper-support snap-pac snapper btrfs-assistant limine-snapper-sync limine-mkinitcpio-hook limine-entry-tool grub-btrfs-support`
   - both CPU microcodes
   - `kiri-meta` and its dependencies
   - **the union of every package any chwd profile could pick** (§6)
2. **CPU level.** The cache is **generic x86-64 only.** It installs on every CPU, old and new, and stays inside the size budget. The target stays generic afterwards (§0.3).
3. **Install time.** `kiri_pacman` asks for (or detects) "offline" mode, then:
   - writes a temporary target `pacman.conf` that lists only `[kiri-offline] Server = file:///opt/kiri-offline`
   - bind-mounts the repo into `${ROOT}/opt/kiri-offline`. pacstrap uses `--sysroot`, and chwd and packages run chrooted, so all three see the target's view of the filesystem.
   - skips mirror ranking

   chwd's forced `pacman -Sy` succeeds against a `file://` repo.
4. **End of install.** `kiri_post` swaps in the real online `pacman.conf`: CachyOS + Arch + `[kiri]` with the static Pacific-biased mirrorlists. It then unmounts the repo and removes it from the target.
5. **Squashfs and copytoram.**
   - The repo must be **inside the squashfs**. If it sat on the ISO filesystem, upstream's `copytoram=auto` unmounts that once the image is copied to RAM.
   - Any squashfs over 4 GiB disables copytoram automatically. We set `copytoram=n` explicitly in our boot entries.
6. **Size budget** (to be measured in Phase 5):
   - stock ISO: about 3 GB
   - GPU-driver union beyond the live set: about 0.65–0.9 GB
   - office, printing, fonts and kernel headers: more on top

   Duplication between the live squashfs and the repo is the main cost. **If the ISO goes over 6 GB,** the fallback is the EndeavourOS-style hybrid: unpack the live squashfs for the base, desktop and office, and keep a small local repo only for chwd drivers, bootloaders and snapshots. Dropping `lib32-*` from the offline set saves about 245 MB, but only matters for Steam and Wine. I'll ask you before trimming.
7. **Test.** QEMU with `-nic none` for Intel-like and AMD-like configs, BIOS and UEFI. Upstream's quicktest/quickemu OCR harness supports `--offline`, so we can reuse it for automated installs. NVIDIA offline install must be tested on real hardware.

---

## 6. Verified package names (2026-12-08)

Format: package (repo, version). All exist unless noted.

### Office (`kiri-office`)

- **LibreOffice:** `libreoffice-fresh` (extra 26.8.3), `libreoffice-fresh-en-gb`, `hunspell-en_gb`, `hunspell-en_us`, `hyphen-en`
- **OnlyOffice:** `onlyoffice-bin` ([cachyos] 10.0.0)
- **Mail and web:** `thunderbird` (161.0), `firefox` (161.0.1), `firefox-ublock-origin`
- **KDE apps:** `okular`, `pdfarranger`, `gwenview`, `spectacle`, `ark`, `kcalc`, `kate`
- **Archives:** `unzip`, `7zip`, `unrar`
- **Media:** `gimp` (3.2.8), `vlc` + `vlc-plugins-all` *or* `mpv` (pick one; see §10), `ffmpeg`, `gst-plugins-{base,good,bad,ugly}`, `gst-libav`
- **Fonts:** `noto-fonts`, `noto-fonts-extra`, `noto-fonts-emoji`, `noto-fonts-cjk`, `ttf-liberation`, `ttf-carlito`, `ttf-caladea`
- **Optional, Phase 7:** `flatpak`

### Printing (`kiri-printing`)

- **CUPS:** `cups` (2.4.20), `cups-pdf`, `cups-filters`, `libcupsfilters`, `libppd`, `cups-browsed`, `ghostscript`, `gsfonts`
- **Discovery:** `ipp-usb`, `avahi`, `nss-mdns`
- **Drivers:** `gutenprint`, `foomatic-db`, `foomatic-db-engine`, `foomatic-db-nonfree`, `foomatic-db-ppds`, `foomatic-db-nonfree-ppds`, `foomatic-db-gutenprint-ppds`, `hplip` (3.26.6)
- **Pre-built into `[kiri]`:** `splix`, `brlaser`, `epson-inkjet-printer-escpr`
- **Scanning:** `sane`, `sane-airscan`, `skanpage` (KDE-native) *or* `simple-scan`
- **Admin GUIs:** `print-manager`, `system-config-printer`

### Hardware (base, on the ISO and on the target)

- **Kernels:** `linux-cachyos` (7.3.7), `linux-cachyos-lts` (6.18.66), both with `-headers`
- **Firmware:** `linux-firmware`. This is a meta package covering 12 split packages. We add `-liquidio -marvell -mellanox -nfp -qcom -qlogic` explicitly to get "all firmware". `[cachyos]` firmware outranks Arch through an epoch.
- **Audio firmware:** `sof-firmware`, `alsa-firmware`
- **Graphics:** `mesa` ([cachyos] 26.3.1), `vulkan-radeon`, `vulkan-intel`, `intel-media-driver`, `libva-intel-driver`
- **Connectivity:** `bluez`, `bluez-utils`, `networkmanager`, `modemmanager`, `usb_modeswitch`
- **Hardware detection:** `chwd` (1.25.0)

### Every package chwd may install (all go into the offline repo)

**Open NVIDIA stack (Turing and newer):**
- `nvidia-utils`, `lib32-nvidia-utils`, `opencl-nvidia`, `lib32-opencl-nvidia`, `nvidia-settings` (620.85.02)
- `egl-wayland`, `libva-nvidia-driver`, `vulkan-icd-loader`, `lib32-vulkan-icd-loader`, `cachyos-drm-awaiter`
- `linux-cachyos-nvidia-open`, `linux-cachyos-lts-nvidia-open`, `nvidia-open-dkms` (fallback)
- Laptops: `nvidia-prime`, `switcheroo-control`

**580xx stack (GTX 9xx/10xx, Titan V):**
- `nvidia-580xx-utils`, `lib32-nvidia-580xx-utils`, `opencl-nvidia-580xx`, `lib32-opencl-nvidia-580xx`, `nvidia-580xx-settings` (580.196.07)
- `nvidia-580xx-dkms` (chwd 1.25.0)
- `linux-cachyos-nvidia-580xx`, `linux-cachyos-lts-nvidia-580xx` (chwd HEAD)

**Nouveau (Kepler and older):** `nouveau-fw`, `vulkan-nouveau`, `lib32-mesa`, `opencl-mesa`, `lib32-opencl-mesa`

**Intel:** `lib32-vulkan-intel`, `gst-plugin-va`, `libva-intel-driver-irql` ([cachyos]), `intel-media-sdk`, `vpl-gpu-rt`

**AMD:** `lib32-vulkan-radeon`, `xf86-video-amdgpu`

**Fallback and VMs:** `vulkan-swrast`, `lib32-vulkan-swrast`, `xf86-video-vesa`, `virtualbox-guest-utils`, `open-vm-tools`, `xf86-input-vmmouse`, `spice-vdagent`, `qemu-guest-agent`, `vulkan-virtio`, `lib32-vulkan-virtio`, `gtkmm3`

**Not cached:** 470xx and 390xx. chwd HEAD removed 470xx, and nouveau outranks it in 1.25.0 anyway.

**Build-time rule:** the offline repo is generated by asking chwd's own `profiles.toml`, from the chwd version actually on the ISO, for its package union. We don't keep a hand-maintained list, so future renames get picked up automatically.

---

## 7. Gaps and decisions on content

- **Spelling.** There is no en_NZ hunspell dictionary and no Māori dictionary in Arch, CachyOS or the AUR, so `en_GB` is the default. A Cook Islands Māori or te reo dictionary would be a new `kiri-` package. It needs a source with a clear licence (to research later, not v1.0).
- **Vendor printer drivers.** The verdicts below come from PKGBUILD licence fields. **The EULAs themselves are unread, so assume "no redistribution" until checked.**

  | Brand | What we do |
  |---|---|
  | Brother (mono laser) | Pre-build `brlaser` (GPL). Per-model `brother-*` binaries are under the Brother EULA: document as a manual step. |
  | Epson | Pre-build `escpr` (GPL). `escpr2` and `epsonscan2` wait for an EULA review. |
  | Canon | `cnijfilter2`, `cnrdrvcups-lb`, `capt-src`: custom licence, document as a manual step. Many current Canon models print driverless (IPP Everywhere) through `ipp-usb`/CUPS. |
  | HP | `hplip` covers most models. `hplip-plugin` needs an EULA, so `hp-plugin` runs on demand. |
  | Kyocera | `kyocera-cups`: custom licence, document as a manual step. Most models accept PostScript or IPP. |
  | Ricoh | No vendor package; covered by foomatic PostScript PPDs and IPP Everywhere. |
  | Samsung | `splix` (GPL). The Samsung unified driver is under an EULA, so it is not shipped. |

  All of this goes into `docs/HARDWARE-TESTED.md` in Phase 3.
- **Video calls.** Use Zoom, Teams and Meet in Firefox. Proprietary clients are only offered as Flatpaks from the welcome app (Phase 7).

---

## 8. Updates, snapshots and mirrors (Phases 6–7, summary)

**Power-cut safety.** We keep upstream's default: btrfs + Limine + `limine-snapper-sync` + `snap-pac` + `cachyos-snapper-support`. That gives a pre/post snapshot on every pacman transaction and lets you boot any snapshot from the Limine menu. Our only change is rebranding the menu name and the install snapshot. Rollback instructions go in `USER-GUIDE.md`.

**`kiri-update`.** Upstream's `cachy-update` downloads the **full sync DBs on every daily check**: about 10 MB per check, which is 300+ MB a month. It also has no metered or battery checks. kiri-update will instead:
- skip checks when NetworkManager reports `Metered` YES (1) or GUESS_YES (3), read over D-Bus
- check weekly by default, with a persistent DB dir so unchanged DBs aren't re-downloaded
- show the download size (`pacman -Sup --print-format %s`) before asking "Install now / Later / Only security & drivers"
- check that the PC is on AC power or above 50% battery
- offer a manual "this connection is metered" toggle, because prepaid Wi-Fi routers usually look unmetered

The upstream `cachy-update` timer is disabled in our defaults.

**Mirrors.**
- `cachyos-rate-mirrors` reads `/etc/conf.d/cachyos-rate-mirrors.env`. Setting `RATE_MIRRORS_ENTRY_COUNTRY=NZ` starts its cable-aware search from NZ.
- **Its timer is disabled.** It speed-tests mirrors three times a month, which wastes data. Mirror ranking becomes a manual button.
- CachyOS has **no** NZ, AU or SG mirrors. The nearest are the cdn77 global CDN and US-west.
- Arch has good NZ, AU and SG mirrors; these go into the static fallback list.

**LAN cache.** `pacoloco` (Arch extra 1.9, actively maintained). A single mirrorlist entry serves `[cachyos]` and its v3/v4 variants, and its optional nightly prefetch suits offices. flexo is AUR-only and handles third-party repos poorly. Package name: `kiri-cache-server`. Clients opt in from the welcome app.

**Update from USB.** `pacman -Syw` into a USB repo on an up-to-date machine, then use the USB stick as `Server = file://…` on the others, wrapped in a script. This is Phase 6 work.

---

## 9. Build environment (Phase 1 preview)

- **Builder:** a privileged `archlinux:latest` container with the CachyOS key + `[cachyos]` repo (as upstream CI does), plus `archiso mkinitcpio-archiso squashfs-tools grub devtools`. Same command locally and in CI.
- **Location:** upstream is unpacked only on the Linux filesystem (`~/kirios-work`), never on Windows NTFS, because its 29 symlinks would break. Our own files can stay in the Windows folder.
- **Testing:** `scripts/test-vm.sh` wraps QEMU with UEFI (OVMF from `edk2-ovmf`) and BIOS. Use `-nic none` for offline tests, and `console=ttyS0` in our staged boot entries for the CI serial smoke test.
- **CI:** upstream builds its ISO of about 3 GB on the free `ubuntu-latest` runner. Ours will be about 2× the work space, so expect to need a "free disk space" step or `/mnt`, or a self-hosted runner. That decision is in Phase 8.

---

## 10. Decisions I need from you

1. **Build machine.** This PC has no WSL or Docker.
   - (a) **Recommended:** install WSL2 and run an Arch-based container or distro inside it. That is free and works with the scripts above.
   - (b) A CachyOS VM, for example in Hyper-V or VirtualBox.
   - (c) Another Linux machine.

   ISO builds need about 30 GB free disk space and ideally 16 GB RAM.
2. **ISO hosting.** GitHub Releases caps files at 2 GiB. Options:
   - SourceForge (free, has mirrors in the region)
   - Internet Archive
   - your own mirror
   - split files (not recommended)

   The `[kiri]` package repo stays on GitHub Releases.
3. **CPU-optimised repos.** **Recommended:** generic x86-64 by default, with an opt-in "optimise" button (§0.3). The alternative is upstream behaviour: v3 at install, which costs several GB on the first update after an offline install.
4. **Media player.** VLC (familiar, larger) or mpv (smaller). I suggest VLC for familiarity.
5. **Scanning app.** `skanpage` (KDE-native, recommended) or `simple-scan`, or both.
6. **Bootloader choices in the installer.** Keep Limine as the default and hide systemd-boot (no snapshots). Keep or hide GRUB and rEFInd? I suggest keeping GRUB as a fallback for odd firmware.
7. **Secure Boot.** v1 documents "turn off Secure Boot". Adding shim later is a separate project. OK?
8. **Git/GitHub.** The project folder is not a git repo yet. Phase 1 will `git init` and add the upstream subtree. Do you have a GitHub account or org name to use for the repo and the `[kiri]` release URL? Nothing gets pushed without your OK.

### Decision log

| Date | Decision | Status |
|---|---|---|
| 2026-12-08 | Plan approved by the user | **Approved** |
| 2026-12-08 | 1. Build machine: **WSL2**, using a dedicated Arch distro named `kirios-build` (see `docs/BUILD.md`) | **Approved** |
| 2026-12-08 | **No git for now.** The upstream ISO source is downloaded at build time from a commit pinned in `iso-upstream.conf` (with SHA-256) instead of a git subtree in `iso/`. Updating upstream means changing the pin; with zero upstream edits there is nothing to merge. Git/GitHub is reconsidered at Phase 8 (CI, upstream-sync PRs, `[kiri]` on GitHub Releases all need it). | **Approved** (overrides CLAUDE.md Phase 1 step 2 and the `iso/` subtree in §2) |
| | 2–8 (ISO hosting, CPU repos, media player, scan app, bootloaders, Secure Boot, GitHub name) | Open. Phase 1 needs none of them; the recommended defaults above apply until answered. |
