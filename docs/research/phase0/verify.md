# Verifier report: Phase 0 cross-check (2026-12-08)

I re-fetched every source myself. Clones are under `C:/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/`. Fresh repo listings are in `.../scratchpad/verify/{cy,v3,ev3,cv3}.html`, fetched from mirror.cachyos.org: x86_64/cachyos, x86_64_v3/cachyos-v3, -extra-v3 and -core-v3.

## Corrections (claim -> correct fact + evidence)

1. **"`/etc/pacman-more.conf` origin UNVERIFIED / not in ISO repo"** (updates-mirrors report).
   - **Wrong.** The file is in the ISO repo at `cachyos-live-iso/archiso/airootfs/etc/pacman-more.conf`.
   - Its contents: `Architecture = auto` (line 23), `ParallelDownloads = 10` (line 40), then sections `[cachyos]` (73), `[core]` (83), `[extra]` (89), `[multilib]` (98).

2. **"pacstrap `-c` uses the HOST package cache"** (chwd-nvidia report).
   - **Misleading.** `pacstrap_calamares` only omits `--cachedir` when `-c` is set (lines 331-333). It then runs `pacman --sysroot "$newroot" -Sy` (line 358).
   - `--sysroot` resolves every path inside the target. So the target's `/etc/pacman.conf`, its mirrorlists and its `/var/cache/pacman/pkg` are used either way.
   - For offline install, the local repo must therefore be visible inside `${ROOT}` (bind mount). The calamares report has this right.

3. **"pacman only upgrades when newer, so same-version v3 packages aren't re-downloaded; the machine migrates gradually"** (calamares report).
   - **Wrong for core-v3 and extra-v3.** Their rebuilds carry a `.1` pkgrel, so pacman sees them as newer.
   - Verified pairs:
     - `cachyos-extra-v3/libreoffice-fresh-26.8.3-1.1` vs Arch `26.8.3-1`
     - `firefox-161.0.1-1.1` vs `161.0.1-1`
     - `cachyos-core-v3/acl-2.4.0-1.1` vs `2.4.0-1`
     - `cachyos-extra-v3/ipp-usb-0.9.34-2.1`, `pacoloco-1.9-1.1`
   - Enabling the v3 repos therefore makes the next `-Syu` re-download most of the system. The updates-mirrors report is correct.
   - Only `[cachyos-v3]` vs `[cachyos]` often match exactly (for example `mesa 3:26.3.1-5` in both).

4. **"The 580xx packages exist only in x86_64 [cachyos], not in v3"** (chwd-nvidia and packages reports).
   - **Half true.**
     - The userspace packages (`nvidia-580xx-utils`, `-dkms`, `lib32-*`) are indeed only in `x86_64/cachyos` (580.196.07).
     - The prebuilt kernel modules also exist in `cachyos-v3`: `linux-cachyos-nvidia-580xx-7.3.8-1-x86_64_v3` and `linux-cachyos-lts-nvidia-580xx-6.18.67-1-x86_64_v3`. x86_64 has `7.3.7-2` and `6.18.66-2`.
   - The kernel and its module packages must come from the same CPU-level repo, which means the same version.

5. **"chwd 1.25.0 needs about 210 MiB extra for 580xx (dkms + two headers)"** (chwd-nvidia report).
   - **Overstated.** The pacstrap module always installs both header packages: `base_packages += ["linux-cachyos","linux-cachyos-headers","linux-cachyos-lts","linux-cachyos-lts-headers"]` (`cachyos-calamares/src/modules/pacstrap/main.py:96-98`). The hidden critical netinstall group "CachyOS kernels (hidden)" (`netinstall.yaml:14-24`) does the same.
   - So the headers (about 130 MiB) must be in the offline repo regardless. The only 1.25.0-specific extra is `nvidia-580xx-dkms` (79.8 MiB), plus a DKMS compile at install time (gcc and make come from `base-devel`, which is in `basePackages`).
   - **Re-verified:** `git show 1.25.0:profiles/pci/graphic_drivers/profiles.toml` lists `nvidia-580xx-dkms` in `packages`, and its `conditional_packages` echoes `${kernel}-headers`.
   - At HEAD (`90ece32`, lines 81-93) it is `${kernel}-nvidia-580xx`, with `nvidia-580xx-dkms` as the fallback.
   - The packaged chwd is still `chwd-1.25.0-1`. Its PKGBUILD has `source=git+...#tag=${pkgver}` and copies `profiles/pci` into `/var/lib/chwd/db/` (fetched from GitHub master).

6. **"`removeun` (run by Calamares `shellprocess-before.conf`) removes the NVIDIA packages"** (iso-build report).
   - **Only true for the dead offline path.** `shellprocess-before.conf:43-46` is referenced only by `settings_offline.conf`.
   - The online flow uses `shellprocess-before-online.conf`, which does only the `cp pacman-more.conf` and `detect-architecture` steps (`timeout: 10`). It installs with pacstrap into an empty root, so no live-ISO packages leak into the target and nothing needs removing.
   - grep result: `removeun` and `remove-nvidia` appear only in `shellprocess-before.conf` and in `pacstrap.conf:65` (postInstallFiles).

7. **"linux-firmware meta pulls in all GPU firmware"** (chwd-nvidia report). True, but incomplete for kiri's "ship all firmware" rule.
   - Arch `core/linux-firmware 20261124-1` depends on 12 packages: amd, amdgpu, atheros, broadcom, cirrus, intel, mediatek, nvidia, other, radeon, realtek, ti.
   - It does **not** pull in `linux-firmware-{liquidio,marvell,mellanox,nfp,qcom,qlogic}` or `-whence`.
   - Upstream adds only `-marvell` (`packages_desktop.x86_64:94-95`). kiri must list the rest explicitly.
   - All 19 split packages exist in `[cachyos]` as `1:20261019-1`. The epoch-1 override of Arch's newer 20261124 is confirmed.

8. **"Which NVIDIA packages chwd picks is UNVERIFIED"** (packages report). Resolved by reading `profiles.toml` at HEAD:

   | Profile | Priority | Packages |
   |---|---|---|
   | `nvidia-open-dkms` | 10 | `nvidia-utils egl-wayland nvidia-settings opencl-nvidia lib32-opencl-nvidia lib32-nvidia-utils libva-nvidia-driver vulkan-icd-loader lib32-vulkan-icd-loader cachyos-drm-awaiter`, plus `${kernel}-nvidia-open` |
   | `nvidia-dkms-580xx` | 12 | `nvidia-580xx-utils nvidia-580xx-settings opencl-nvidia-580xx lib32-opencl-nvidia-580xx lib32-nvidia-580xx-utils` + the same shared packages |
   | `nouveau` | 18 | `mesa lib32-mesa nouveau-fw opencl-mesa lib32-opencl-mesa cachyos-drm-awaiter` |
   | `intel` / `amd` | 4 | as in the chwd-nvidia report |
   | `fallback` | 3 | as in the chwd-nvidia report |

   The chwd-nvidia report's table is accurate.

9. **Printing list completeness** (packages report).
   - Upstream's own "Printing-Support" netinstall group (`netinstall.yaml:848-867`) also contains `foomatic-db-gutenprint-ppds` (extra 5.3.5-1, from the gutenprint pkgbase) and `gsfonts` (extra 20200910-6).
   - Both are missing from CLAUDE.md's list. Add them to `kiri-printing`.

10. **"cups.socket / ipp-usb not enabled"** (calamares report). Confirmed, with a nuance.
    - `src/modules/services-systemd/services-systemd.conf` enables `cups` (the service), `avahi-daemon`, `systemd-timesyncd`, `bluetooth`, `fstrim.timer` and `arch-update.timer`, all with `mandatory: false`.
    - Nothing in calamares, the ISO airootfs or `cachyos-settings` touches `nsswitch` or `mdns`. kiri must add `mdns_minimal` itself.
    - `/etc/nsswitch.conf` is owned by another package (UNVERIFIED which one, probably `glibc`). Edit it from an install script or alpm hook, not by shipping the file.

11. **"Upstream Calamares can be pointed at kiri configs with XDG vars through `pkexec-wrapper`"** (calamares report, marked UNVERIFIED there).
    - **Resolved: it cannot as-is.** `airootfs/usr/local/bin/pkexec-wrapper` runs `pkexec env DISPLAY HOME KDE_SESSION_VERSION WAYLAND_DISPLAY XAUTHORITY XDG_CURRENT_DESKTOP XDG_SESSION_TYPE dbus-launch "$@"`. It does **not** pass `XDG_CONFIG_DIRS` or `XDG_DATA_DIRS`.
    - kiri needs its own wrapper (a new file) or `calamares -c <dir>`.
    - The module lookup order is confirmed in `libcalamares/modulesystem/Module.cpp:50-87`:
      - with `-c` (appDataDir overridden): only `<dir>/modules/X`;
      - otherwise: extraConfigDirs (`-X`), then `/etc/calamares/modules/X`, then appDataDir.

12. **The Calamares bootloader config has extra CachyOS branding nobody listed.**
    - `src/modules/bootloader/bootloader.conf:89` has `limineSplashLogo: "/usr/share/wallpapers/cachyos-wallpapers/limine-splash.png"`.
    - `bootloader-post-setup:7` hard-codes `TARGET_OS_NAME="CachyOS"`.
    - Both need kiri overrides.

## Confirmed (re-checked myself)

**Upstream installer is online-only**
- `calamares-online.sh:11` runs `pacman -Sy archlinux-keyring cachyos-keyring`, `:22` sets `local mode="online"  # TODO`, `:37` runs `pacman -Sy cachyos-calamares cachyos-installer-libs`, and `:49` copies `settings_${mode}.conf`.
- `welcome_online.conf:58-62` lists `internet` under `required`.
- cachyos-hello blocks the launch on any failed check:
  - `run_checks` stops on any `Fail` (`installer.rs:147-165`);
  - `connectivity_check` returns `Fail(Error)` (line 144);
  - `outdated_version_check` returns `Fail(Warning)` on an unreachable `versions.json` (line 60), which also blocks (`proceed: false`).
- Offline, `update-mirrorlist` runs `pacman -Sy cachyos-rate-mirrors rate-mirrors; cachyos-rate-mirrors`. Its exit status is rate-mirrors', which will fail.
- `create-pacman-keyring` loops `pacman -Sy` and then runs `pacman-key --populate` with no arguments. That populates every keyring under `/usr/share/pacman/keyrings`, so a `kiri-keyring` present on the live ISO is picked up automatically.
- The live ISO runs `pacman-init.service` (`pacman-key --init` + `--populate`) on a tmpfs `/etc/pacman.d/gnupg`.

**Exec order and chwd invocation**
- Exec order in `settings_online.conf` (lines 99-107): `shellprocess@initialize_pacman`, `shellprocess@before-online`, `pacstrap`, …, `chwd`.
- `chwd/main.py:78` runs `["arch-chroot", root, "chwd", "--autoconfigure"]`.

**Snapshots and bootloader**
- `bootloader-post-setup` runs `pacman -S --noconfirm --needed cachyos-snapper-support` (line 11) and `pacman -R limine-entry-tool; pacman -S limine-mkinitcpio-hook` (lines 17-18).
- These have no `-y`, so offline they work if the packages are in the already-synced local repo DB. The offline repo must contain `cachyos-snapper-support`, `snap-pac`, `limine-mkinitcpio-hook`, `limine-entry-tool`, `limine-snapper-sync`, `snapper` and `btrfs-assistant`.
- Bootloader chooser: `default: limine`. grub and limine are offered on BIOS; refind and systemd-boot are `efiOnly`. The limine description states BIOS + UEFI support.
- pacstrap adds `intel-ucode` or `amd-ucode` depending on CPU vendor (`main.py:123-133`). Both must be in the offline repo.

**CPU-level detection and repos**
- `detect-architecture` matches the report exactly: znver4 needs avx512f and family 0x19 (models 0x10-0x1f or 0x60-0xaf) or family 0x1a; then v4; then v3. Each inserts its 3 repos before `[cachyos]`.
- It does not touch the `Architecture` line. CachyOS ships its patched pacman `pacman-7.1.0.r9.g54d9411-6` in `[cachyos]`.

**Package existence (archlinux.org JSON, AUR RPC v5, CachyOS listing)**

Arch:
- `7zip 26.06-1`; `p7zip` is gone.
- `libva-mesa-driver` is gone (merged into mesa).
- `libcupsfilters 2.2.1.r108.g3bf18925-1`
- `ttf-carlito 20230509-2`, `ttf-caladea 20200113-4`
- `pacoloco` extra 1.9-1
- `snap-pac 3.0.1-3`, `grub-btrfs 4.14-1`, `limine 12.11.3-1`
- `hunspell-en_gb 2026.02.25-1`, `libreoffice-fresh-en-gb 26.8.3-1`
- `ipp-usb 0.9.34-2`, `cups-pdf 3.0.3-1`, `skanpage 26.08.3-1`, `nss-mdns 0.15.1-3`

AUR only (none of these is in Arch or the CachyOS repos):

| Package | Version | Licence |
|---|---|---|
| `splix` | 2.0.2-4 | GPL-2.0-only |
| `brlaser` | 6.2.8-1 | GPL-2.0-or-later |
| `epson-inkjet-printer-escpr` | 1.8.10-1 | GPL-2.0-or-later |
| `epson-inkjet-printer-escpr2` | 1.2.44-1 | LGPL-2.1-only + LicenseRef-EPSON-EULA |
| `flexo` | 1.6.14-1 | MIT |
| `hplip-plugin` | 3.26.6-1 | LicenseRef-HPLIP-LICENSE |
| `cnijfilter2` | 6.81-1 | custom:canon + GPL |

`[cachyos]` x86_64 versions:

| Package | Version |
|---|---|
| `onlyoffice-bin` | 10.0.0-1 (do not rebuild into [kiri]) |
| `chwd` | 1.25.0-1 |
| `limine-snapper-sync` | 1.33.1-1 |
| `cachyos-snapper-support` | 1.0.2-2 |
| `limine-mkinitcpio-hook` | 1.41.0-1 |
| `linux-cachyos` | 7.3.7-2 |
| `linux-cachyos-lts` | 6.18.66-2 |
| `linux-cachyos-nvidia-open` | 7.3.7-2 |
| `linux-cachyos-nvidia-580xx` | 7.3.7-2 |
| `linux-cachyos-lts-nvidia-580xx` | 6.18.66-2 |
| `nvidia-utils` | 620.85.02-1 |
| `nvidia-open-dkms` | 620.85.02-1 |
| `nvidia-580xx-utils` | 580.196.07-2 |
| `nvidia-580xx-dkms` | 580.196.07-2 |
| `lib32-nvidia-580xx-utils` | 580.196.07-1 |
| `libva-intel-driver-irql` | 2.4.5-2 |
| `nouveau-fw` | 340.108-2 |
| `cachyos-drm-awaiter` | 16-1 |
| `cachyos-hooks` | 2026.10.23-1 |
| `cachyos-calamares` | 3.4.2-10 |
| `cachy-update` | 4.5.1-1 |
| `octopi` | 0.19.0-2 |

`cachyos-v3`:
- `linux-cachyos 7.3.8-1`, `linux-cachyos-lts 6.18.67-1`, plus `-nvidia-open` and `-nvidia-580xx` module packages for both
- `nvidia-utils 620.85.02-1`, `mesa 3:26.3.1-5`

**cachyos-hooks rebrands on every upgrade**
- `os-release.hook` triggers on Install/Upgrade of `filesystem` and runs `cachyos-branding os-release`, which seds `NAME="CachyOS Linux"`, `ID=cachyos` and `ID_LIKE=arch`.
- `cachyos-branding.hook` triggers on `cachyos-hooks`; `lsb-release.hook` on `lsb-release`.
- `cachyos-hooks` is in pacstrap `basePackages`.
- kiri needs a later-sorting hook on the same triggers, or must drop `cachyos-hooks` from our pacstrap.conf override. Dropping it also loses the reboot-required and plymouth hooks.

**Live ISO**
- `packages_desktop.x86_64` (202 lines) contains `cachyos-calamares`, `chwd`, both kernels with `-nvidia-open` and `-zfs`, `nvidia-utils`, `linux-firmware`, `linux-firmware-marvell` and `sof-firmware`.
- `profiledef.sh`: `iso_name="cachyos"`, `install_dir="arch"`, `bootmodes=('bios.syslinux' 'uefi.grub')`.

## Contradictions resolved
- **pacman-more.conf origin:** it is in the ISO repo (iso-build and calamares reports right; updates-mirrors wrong).
- **Host vs target cache:** target (calamares report right).
- **v3 migration cost:** a full re-download (updates-mirrors right; calamares wrong). For kiri, keep the target generic x86-64 by default, and make v3 an opt-in from the welcome app that states the download size.
- **580xx v3 availability:** userspace is x86_64-only; modules are in both.
- **removeun relevance:** offline path only, so it has no bearing on the online flow.

## Questions no report answered, answered here

1. **Does a bigger squashfs break copytoram?**
   - mkinitcpio-archiso `hooks/archiso:340-351`: `copytoram=auto` copies the image to RAM only if it is not on an optical drive, the image is under 4 GiB, and MemAvailable is greater than image + 2 GiB.
   - After copying it runs `umount -d /run/archiso/bootmnt` (lines 377-379).
   - Consequences:
     - An offline repo placed on the ISO filesystem **outside** the squashfs disappears whenever copytoram triggers.
     - An offline repo placed **inside** airootfs (`/opt/kiri-offline`) counts toward the 4 GiB limit, so once the squashfs reaches 4 GiB copytoram turns itself off.
   - Recommendation: put the repo inside the squashfs, or set `copytoram=n` in our boot entries. Upstream passes `copytoram=auto` explicitly (`grub.cfg:82,88`).

2. **Secure Boot?**
   - Upstream bootmodes are `bios.syslinux uefi.grub`. There is no shim, sbctl or mokutil in the package list (grep found nothing).
   - The ISO will not boot with Secure Boot enabled (inferred; not tested). This needs a line in USER-GUIDE ("disable Secure Boot") and a plan decision.

3. **Is paccache.timer enabled by default?**
   - There is no reference in `cachyos-settings`, the calamares scripts or modules, or services-systemd. Treat it as not enabled; kiri must enable it.

4. **Does anything set the `hosts: mdns_minimal` line upstream?** No (grep of calamares, airootfs and cachyos-settings).

5. **Is the kiri key trusted offline in the live session?**
   - Yes, if `kiri-keyring` is on the ISO package list: `pacman-init.service` runs `pacman-key --populate` with no arguments.

## Still open
- **Locale for Rarotonga:** which LANG Calamares derives for `Pacific/Rarotonga`. Country CK has no glibc locale; there is no default-locale key in `locale.conf`, only `region`/`zone` (lines 20-21). Needs a VM test.
- **Signatures for the offline repo:** whether the host/pacstrap cache keeps detached `.sig` files. The repo needs per-package signatures, or a kiri-signed DB with a deliberate `SigLevel` decision. Test with `pacman -Syw --cachedir` + `repo-add`.
- **cachyos-snapper-support at pacstrap time:** whether it works there (upstream's comment says it does not). Also whether the C++ `gucc@btrfs_snapshot` hard-codes "CachyOS" in the snapshot description; `cachyos-installer-libs` is not cloned.
- **pkexec and XDG variables:** whether pkexec's environment sanitising allows `pkexec env XDG_CONFIG_DIRS=...` through our own wrapper (likely yes, since `env` runs after pkexec). This decides `-X` vs `-c <dir>`.
- **v3 re-download size:** the actual size of the first `-Syu` after enabling v3 on a full kiri-meta install.
- **Measured sizes:** the ISO and work dir. Over 4 GiB of squashfs disables copytoram; over 6 GB misses the USB target.
- **Hosting:** GitHub Releases has a 2 GiB per-asset limit (docs). The ISO hosting decision (split / SourceForge / Internet Archive / own mirror) is the user's.
- **Asset-name test:** whether `:` (epoch) characters in GitHub asset names break downloads.
- **Printer and scanner licences:** the EULAs of `epson-inkjet-printer-escpr2`, `cnijfilter2`, `cnrdrvcups-lb`, `kyocera-cups` and the Brother binaries are unread, so redistribution is UNVERIFIED. Whether current `sane` needs a `scanner` group or relies only on uaccess is also UNVERIFIED.
- **Live NVIDIA fallback:** whether pre-Turing NVIDIA cards fall back to nouveau in the live session (nvidia-open will not bind) is UNVERIFIED, and can only be tested on real hardware.
