## Phase 0 research: update tooling, mirrors, CPU levels, offline-install prior art (checked 2026-12-08)

All repos are shallow clones in `C:/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/`: `cachyos-live-iso`, `cachyos-calamares`, `cachyos-repo-add-script`, `rate-mirrors` (CachyOS fork), `cachy-update`, `wiki`, `pkgbuilds` (sparse CachyOS-PKGBUILDS), `chwd`, `pacoloco`, `flexo`, `eos-iso`, `discover-src`. Saved data: `cachy-mirrors.json`, `arch-mirrors.json`, `cachy-x86.html`, `v3.html`, `corev3.html`, `extrav3.html` in the same folder.

---

### 1. CachyOS CPU-level repos

**Repos that exist** (directory listings of `https://mirror.cachyos.org/repo/<dir>/`):
- `x86_64/`: `cachyos`, `cachyos-testing`, `cachyos-iso`, `cachyos-testing-gcc-16`, `cachyos-test-postgres-18`
- `x86_64_v3/`: `cachyos-v3`, `cachyos-core-v3`, `cachyos-extra-v3`, `cachyos-community-v3` (new; its DB files exist), `cachyos-testing-v3`, `cachyos-plasma-bleeding-v3`, `cachyos-testing-llvm-v3`, `cachyos-toolchain-v3`
- `x86_64_v4/`: `cachyos-v4`, `cachyos-core-v4`, `cachyos-extra-v4`, `cachyos-znver4`, `cachyos-core-znver4`, `cachyos-extra-znver4`
- No `-v2` repos.
- Package counts: x86_64/cachyos 875, cachyos-v3 308, cachyos-core-v3 192, cachyos-extra-v3 7574.
- v3 files use arch `x86_64_v3` (for example `acl-2.4.0-1.1-x86_64_v3.pkg.tar.zst`).
- The ISO's `archiso/pacman.conf:22` has `Architecture = auto`. CachyOS's patched pacman `pacman-7.1.0.r9.g54d9411-6` is in [cachyos]. The ISO enables only `[cachyos]` (line 76), so **the live system is generic x86-64**.

**How the installer picks repos (online mode):**
- `cachyos-calamares/src/modules/shellprocess/shellprocess-before-online.conf` does two things:
  - `cp /etc/pacman-more.conf ${ROOT}/etc/pacman.conf`
  - then runs `/etc/calamares/scripts/detect-architecture ${ROOT}/etc/pacman.conf`
- Where `/etc/pacman-more.conf` comes from is UNVERIFIED. It is not in the ISO repo or the calamares repo; probably packaging.
- `cachyos-calamares/src/scripts/detect-architecture`:
  - Lines 4-5 parse `/lib/ld-linux-x86-64.so.2 --help`.
  - Lines 7-30, `is_zen45`: needs avx512f and family 0x19 (models 0x10-0x1f or 0x60-0xaf) or 0x1a. It inserts `[cachyos-znver4]`, `[cachyos-core-znver4]`, `[cachyos-extra-znver4]` (v4 mirrorlist).
  - Otherwise v4 inserts `[cachyos-v4]`, `[cachyos-extra-v4]`, `[cachyos-core-v4]` (lines 44-53).
  - Otherwise v3 inserts `[cachyos-v3]`, `[cachyos-extra-v3]`, `[cachyos-core-v3]` with `Include = /etc/pacman.d/cachyos-v3-mirrorlist` (lines 56-65).
  - All of these are inserted before `[cachyos]` with `sed '/^\[cachyos\]$/i'`.
  - A v1/v2 CPU gets `[cachyos]` + Arch `[core]`/`[extra]`/`[multilib]` only.
  - `cachyos-community-v3` is NOT enabled by this script.
- The installer copies the cachyos, cachyos-v3 and cachyos-v4 mirrorlists into the target (`shellprocess_initialize_pacman.conf`), and pacstrap installs all three mirrorlist packages (`src/modules/pacstrap/pacstrap.conf`).
- `cachyos-repo-add-script/cachyos-repo.sh` (for existing Arch installs):
  - `check_supported_isa_level` (lines 106-109) and `check_supported_znver45` via `gcc -march=native` (111-114).
  - `run_install` (153-184) pins `cachyos-*mirrorlist-27-1` and `pacman-7.1.0.r9.g54d9411-6`, then applies the znver4, v4 or v3 awk script.
  - `install-repo.awk` rewrites the `Architecture` line to `auto` and inserts the v3 repos plus `[cachyos]`.
- **Trap in the dormant offline script:** `cachyos-live-iso/archiso/airootfs/usr/local/bin/removeun-online:29-41`. `_try_v3` tests `$?` after three `local` assignments, so the test is always 0 and it would enable v3 on any CPU. It is only reachable through the unused offline path; `removeun:8` deletes the file. Do not reuse it.

**Version facts that matter for an offline cache:**
- core-v3 and extra-v3 rebuilds carry a `.1` pkgrel suffix: `libreoffice-fresh-26.8.3-1.1-x86_64_v3` and `firefox-161.0.1-1.1` vs Arch `extra` `26.8.3-1` / `161.0.1-1`; `acl-2.4.0-1.1` vs core `2.4.0-1`. So `vercmp` treats the v3 build as newer. **Enabling v3 repos makes the next `pacman -Syu` re-download every installed package that has a core-v3/extra-v3 rebuild** (most of the system, likely several GB; size UNVERIFIED).
- cachyos-v3 vs cachyos often have the same version (`mesa 3:26.3.1-5` in both), so those switch only on the next bump. The two repos are not in lockstep: `linux-cachyos 7.3.7-2` (x86_64) vs `7.3.8-1` (v3). `linux-cachyos-lts 6.18.66-2` vs `6.18.67-1`.
- The official migration (`wiki/src/content/docs/features/optimized_repos.mdx:128`, `:289`) is `pacman -Scc; pacman -Sy; pacman -Qqn | sudo pacman -S -`, which is a full reinstall.

**Recommendation:**
- Build the offline cache from **generic x86_64 only**: `[cachyos]` + Arch core/extra/multilib. It installs on every CPU, because pacman `Architecture = auto` accepts x86_64 on v3/v4.
- Make the post-install target `pacman.conf` **generic by default**. Do not run `detect-architecture` at install.
- Offer v3/znver4 as an opt-in in kiri-welcome: "Optimise for this CPU, downloads about N GB". That button runs `detect-architecture` (or equivalent) plus `pacman -Syu`.

Risks:
1. v1 users get about 5-20% less performance (wiki claim).
2. If we follow upstream and enable v3 at install, the first online update on Pacific links becomes a multi-GB download. This is the main argument for opt-in.
3. A cache that tries to carry both v1 and v3 roughly doubles ISO size and breaks the 6 GB goal.
4. CachyOS could drop generic x86_64 support in future (UNVERIFIED, none observed).
5. `[cachyos]` generic and v3 kernel versions diverge, so LAN caches must carry both if any machine opts in.

### 2. Mirrors and cachyos-rate-mirrors

**Packaging and source:**
- `cachyos-rate-mirrors 27-1` (any) depends on `rate-mirrors`. Source: `pkgbuilds/cachyos-rate-mirrors/`.
- `rate-mirrors`: Arch `extra/rate-mirrors 0.33.0-2`; CachyOS repo `rate-mirrors-0.35.0-1`; upstream `westandskif/rate-mirrors` v0.35.1 (released 2026-12-08). The `CachyOS/rate-mirrors` fork is at 0.31.0, last push 2026-10-24.

**What the script does** (`pkgbuilds/cachyos-rate-mirrors/cachyos-rate-mirrors`):
- Sources `/etc/conf.d/cachyos-rate-mirrors.env` (lines 21-25). **This file is our bias hook.**
- Forces `RATE_MIRRORS_PROTOCOL=https` (line 28).
- If `RATE_MIRRORS_ENTRY_COUNTRY` is unset, it geo-IPs via `https://geoip.kde.org/v1/ubiquity` (lines 141-150).
- It rates `arch` into `/etc/pacman.d/mirrorlist` (161) and `cachyos` into `cachyos-mirrorlist` (173).
- It copies the cachyos list to the v3/v4 lists and rewrites `$arch` to `$arch_v3`/`$arch_v4` (180-188).
- Every run is network-heavy speed testing. Triggers:
  - `cachyos-rate-mirrors.timer` runs `OnCalendar=*-*-01,11,21`, `RandomizedOffsetSec=10d`, `Persistent=true`.
  - The installer runs it through `src/scripts/update-mirrorlist` (`pacman -Sy cachyos-rate-mirrors rate-mirrors; cachyos-rate-mirrors`).
- **For metered Pacific links, disable or replace the timer.**

**rate-mirrors ranking algorithm** (`rate-mirrors/README.md:109-126`, `src/config.rs:170-310`):
- Starts at the entry country and hops to neighbours using TeleGeography submarine-cable/IX data (`src/countries.rs` has CK, NZ, AU, WS, TO, FJ entries with submarine links).
- It tests `country_test_mirrors_per_country=2` per country with `country_neighbors_per_country=3`, `max_jumps=7`, then re-tests the top 5.
- Env knobs: `RATE_MIRRORS_ENTRY_COUNTRY`, `RATE_MIRRORS_EXCLUDE_COUNTRIES` (comma list, `ZZ` = unknown), `RATE_MIRRORS_MAX_MIRRORS_TO_OUTPUT`, `RATE_MIRRORS_MAX_DELAY`, `RATE_MIRRORS_PER_MIRROR_TIMEOUT`, and for cachyos `RATE_MIRRORS_MIRROR_LIST_FILE` (default `https://cachyos.org/archlinuxmirrorlist/api/cachyos-mirrors`; it also accepts a local mirrorlist file).
- **Bias:** ship `/etc/conf.d/cachyos-rate-mirrors.env` from `kiri-pacific-defaults` with `RATE_MIRRORS_ENTRY_COUNTRY=NZ` and optionally `RATE_MIRRORS_MAX_MIRRORS_TO_OUTPUT=10`. No upstream patch is needed.

**CachyOS mirrors:**
- There are **none in NZ, AU or SG**. The API JSON has codes GLOBAL×7, US×6, RU×4, KR×3, CH×3, IT×2, CN×2, and one each of VN, SE, NO, NL, HU, GB, FR, FI, DE, CA, BD, AT.
- Nearest useful ones: `https://cdn77.cachyos.org/repo/$arch/$repo` (GLOBAL CDN, tier 1, first in the static `cachyos-mirrorlist` v27), `https://mirror.hjk.gg/cachyos/repo/$arch/$repo` (Las Vegas, US-west), `https://us.cachyos.org/repo/$arch/$repo`, KR mirrors (`mirror.keiminem.com`, `mirror.krfoss.org`), and `mirrors.nguyenhoang.cloud` (VN).
- At query time most mirrors reported `out_of_date:true`; only at, zyner, us-mnz, m1k and us were current. That is probably the same-day push.
- Per-mirror paths checked: `x86_64/cachyos`, `x86_64_v3/cachyos{,-core,-extra}-v3`, `x86_64_v4/*`.

**Arch mirrors** (`https://archlinux.org/mirrors/status/json/`, https, active, `score` = lower is better):

| CC | URL | score | delay (s) |
|---|---|---|---|
| NZ | https://nz.arch.niranjan.co/ | 0.83 | 98 (completion 0.979) |
| NZ | https://mirror.fsmg.org.nz/archlinux/ | 1.65 | 1994 |
| NZ | https://archlinux.ourhome.kiwi/ | 2.25 | 4082 |
| NZ | https://mirror.2degrees.nz/archlinux/ | 2.43 | 5216 |
| AU | https://au.arch.niranjan.co/ | 0.73 | 100 |
| AU | https://gsl-syd.mm.fcix.net/archlinux/ | 1.50 | 2291 |
| AU | https://mirror.aarnet.edu.au/pub/archlinux/ | 1.52 | 2314 |
| AU | https://au.mirrors.cicku.me/archlinux/ | 1.61 | 853 |
| AU | https://syd.mirror.rackspace.com/archlinux/ | 7.26 | 23007 |
| AU | https://archlinux.mirror.digitalpacific.com.au/ | stale (last sync 2026-10-03), exclude | |
| SG | https://singapore.mirror.pkgbuild.com/ | 0.85 | 65 |
| SG | https://sg.arch.niranjan.co/ | 0.61 | 101 |
| SG | https://sg.mirrors.cicku.me/archlinux/ | 0.92 | 765 |
| SG | https://mirror.sg.cdn-perfprod.com/archlinux/ | 1.64 | |
| SG | https://mirror.freedif.org/archlinux/ | 2.10 | |
| SG | https://mirror.sg.gs/archlinux/ | 2.37 | |
| SG | https://mirror.jingk.ai/archlinux/ | 2.68 | |
| NC | https://archlinux.nautile.nc/archlinux/ | 4.5 | (Pacific) |

**Static fallback suggestion:**
- Arch: fsmg.org.nz, 2degrees.nz, aarnet, gsl-syd, singapore.mirror.pkgbuild.com, then geo.mirror.pkgbuild.com.
- CachyOS: cdn77, mirror.hjk.gg, us.cachyos.org.

### 3. Snapshots on CachyOS today

- `cachyos-calamares/src/modules/pacstrap/main.py:114-150` chooses packages by bootloader:
  - grub: `grub grub-hook cachyos-grub-theme os-prober`
  - limine: `limine limine-entry-tool`
  - refind: `refind`
  - systemd-boot: `systemd-boot-manager`
- When root is on btrfs it adds:
  - limine: `snapper btrfs-assistant limine-snapper-sync`
  - grub: `snapper btrfs-assistant grub-btrfs-support`
  - refind: `snapper btrfs-assistant refind-btrfs`
  - **systemd-boot: nothing** (the wiki says no snapshot booting).
- **Default bootloader is limine**: `src/modules/packagechooser/packagechooser_bootloader.conf:14`.
- `src/scripts/bootloader-post-setup:3-28` (limine path):
  - sets `TARGET_OS_NAME` in `/etc/limine-snapper-sync.conf` (we must change it to kiriOS)
  - `pacman -S cachyos-snapper-support`
  - enables `limine-snapper-sync.service`
  - swaps `limine-entry-tool` for `limine-mkinitcpio-hook`
  - writes `HOOKS+=(sd-btrfs-overlayfs)`
  - runs `limine-update`
- **This step needs the network.** Offline mode must have these packages in the local repo.
- `cachyos-snapper-support 1.0.2-2` depends on `snapper snap-pac`. Its install script enables `snapper-cleanup.timer` and creates the root config from template `cachyos-root`. Template limits: `NUMBER_LIMIT="2-50"`, `NUMBER_LIMIT_IMPORTANT="4-15"`, `TIMELINE_CREATE="no"`, `SPACE_LIMIT=0.5`, `FREE_LIMIT=0.2`.
- `grub-btrfs-support 1.0.0-2` depends on `cachyos-snapper-support grub-btrfs`.
- `src/scripts/btrfs-installation-snapshot` creates an `important=yes` "Fresh CachyOS Installation" snapshot and writes its ID to `/etc/cachyos/installation-snapshot`. The description should be rebranded.
- Versions:
  - CachyOS repo: `limine-snapper-sync-1.33.1-1`, `limine-mkinitcpio-hook-1.41.0-1`, `grub-btrfs-support-1.0.0-2`, `cachyos-snapper-support-1.0.2-2`
  - Arch: `extra/snapper 0.13.2-2`, `extra/snap-pac 3.0.1-3`, `extra/grub-btrfs 4.14-1`
  - `limine-snapper-sync` upstream: https://gitlab.com/Zesko/limine-snapper-sync
- Wiki: `configuration/btrfs_snapshots.mdx:59` says "CachyOS includes `snap-pac` by default" (pre/post snapshots per pacman transaction). `installation/boot_managers.mdx:201` says limine-snapper-sync is "enabled by default on CachyOS with Btrfs". Limine supports BIOS and UEFI (`boot_managers.mdx:217`).
- **Recommendation:** keep the upstream default (Limine + limine-snapper-sync + snap-pac on btrfs). It meets the power-cut goal with no kiriOS code beyond rebranding `TARGET_OS_NAME` and the snapshot description.

### 4. LAN caches

**pacoloco** (`anatol/pacoloco`):
- Activity: last push 2026-12-07, release 1.9 on 2026-08-15, 330 stars, not archived.
- **Packaged in Arch `extra/pacoloco 1.9-1`**, so no AUR build is needed.
- Config is YAML (`pacoloco.yaml.sample`): `repos:` with `url`/`urls`/`mirrorlist` per repo, `purge_files_after`, and an optional `prefetch: cron` that pre-downloads updates of recently used packages.
- It is architecture-agnostic, a pure path proxy (README "Handling multiple architectures", lines 220-262).
- Its mirrorlist parser (`pacoloco.go:29`, regex `Server\s*=\s*([^\s$]+)(\$...)`) takes everything before the first `$` as the base URL. One repo entry `cachyos: mirrorlist: /etc/pacman.d/cachyos-mirrorlist` therefore serves `[cachyos]`, `*-v3` and `*-v4`. Clients use:
  - `Server = http://cache:9129/repo/cachyos/$arch/$repo`
  - `Server = http://cache:9129/repo/cachyos/$arch_v3/$repo`
  - `Server = http://cache:9129/repo/archlinux/$repo/os/$arch`
- Caveat: the server's own mirrorlist must not contain the pacoloco URL (README line 274).

**flexo** (`nroi/flexo`):
- Activity: last push 2026-11-28; latest GitHub release 1.6.10 (2025-04-24); AUR `flexo 1.6.14-1`. **Not in the official repos.**
- Built around Arch mirror auto-selection. Third-party repos go through `[[custom_repo]] name/url`, with a single URL each and no mirrorlist/failover (`flexo/README.md:160-178`, `flexo/conf/flexo.toml:63-68`).
- Has `num_versions_retain=3` and `low_speed_limit`.

**Recommendation: pacoloco.** It is in the official repos, handles CachyOS multi-arch mirrorlists natively with failover, and has prefetch, which can run overnight on the office link.

### 5. Offline install prior art

- **CachyOS itself has a dormant offline path:**
  - `cachyos-calamares/settings_offline.conf` (exec: `unpackfs`, then `shellprocess@before` running `remove-nvidia` + `removeun`, `packages@offline`; **no `chwd` or `pacstrap` in its exec list**)
  - `src/modules/unpackfs/unpackfs.conf` (unpacks `/run/archiso/bootmnt/arch/x86_64/airootfs.sfs` + vmlinuz files)
  - `packages_offline.conf` (`skip_if_no_internet: true`)
- It is unreachable: `calamares-online.sh` hardcodes `mode="online"` ("TODO") and runs `pacman -Sy cachyos-calamares cachyos-installer-libs` plus a keyring refresh before launch.
- `remove-nvidia` now only removes VM guest packages; `removeun` removes live-only packages.
- **EndeavourOS** (`eos-iso/run_before_squashfs.sh:138-141`) does a hybrid. It unpacks the live squashfs, then installs extras from a package cache baked into the ISO: `pacman -Sw --cachedir /usr/share/packages grub eos-dracut kernel-install-for-dracut os-prober nvidia-open nvidia-hook nvidia-utils nvidia-inst broadcom-wl-dkms`. Its CHANGELOG mentions an nvidia.service/script choosing open or closed modules by model range.
- **Arch wiki "Offline installation"**: `pacman -Syw --cachedir . --dbpath /tmp/blankdb <pkgs>`, then `repo-add`, then `Server = file:///mnt/repo/`, then `pacstrap -K`.
- **archinstall** has `--offline` ("Disabled online upstream services such as package search and key-ring auto update", `archinstall/lib/args.py:556-559`) plus `--skip-ntp` and `--skip-wkd`.

**chwd constraint:**
- Calamares runs `arch-chroot <root> chwd --autoconfigure` (`src/modules/chwd/main.py:78`).
- chwd installs with `pacman --noconfirm --cachedir ... -r ... --config /etc/pacman.conf --needed -S[y]` (`chwd/scripts/chwd:136-140,324-327`), using the target's `pacman.conf` and sync DBs.
- The NVIDIA profile installs `nvidia-utils egl-wayland nvidia-settings opencl-nvidia lib32-opencl-nvidia lib32-nvidia-utils libva-nvidia-driver vulkan-icd-loader lib32-vulkan-icd-loader cachyos-drm-awaiter`, plus `${kernel}-nvidia-open` for each installed `linux-cachyos*` kernel, falling back to `nvidia-open-dkms` (`chwd/profiles/pci/graphic_drivers/profiles.toml:19-49`).
- Legacy profiles use `nvidia-580xx-utils`, `lib32-nvidia-580xx-utils`, `opencl-nvidia-580xx`, `nvidia-580xx-settings`. These conflict with the current `nvidia-utils`, so **the live squashfs cannot contain every variant installed at once**. They must come from a repo.

**Comparison:**
- **unpackfs + cleanup:**
  - Fast, and the squashfs doubles as the live system, so no package data is duplicated (smallest ISO).
  - Live-only leftovers need `removeun` maintenance.
  - The exec chain diverges from upstream online mode, so upstream merges get harder.
  - chwd and the bootloader/snapper steps still need a repo.
- **Local repo + pacstrap --config:**
  - Reuses the upstream online exec chain (pacstrap, chwd, packages, bootloader-post-setup) almost unchanged. The only changes are pointing `pacman.conf` at `file:///opt/kiri-offline` and skipping `update-mirrorlist` (timeout 3600, would fail offline) and the `pacman -Sy calamares` in `calamares-online.sh`.
  - Package data is stored twice (squashfs for the live session + repo). Estimate about +2-3 GB, UNVERIFIED.

**Recommendation:**
- Use the **local-repo approach as the primary design** (it keeps the upstream flow and makes chwd and NVIDIA work naturally).
- In Phase 5, measure the ISO size. If it is over 6 GB, fall back to the EndeavourOS hybrid: unpackfs for base, desktop and office, plus a small `/opt/kiri-offline` repo with all chwd GPU packages, both kernels' `-nvidia-open` modules, the 580xx set, limine/grub/snapper/cachyos-snapper-support/limine-mkinitcpio-hook, and microcode.
- Either way:
  1. Bind-mount the repo into the target during install and copy its sync DB.
  2. Use a temporary target `pacman.conf` with `[kiri-offline] Server=file://`.
  3. Swap in the online `pacman.conf` + mirrorlists as the last step.

### 6. Metered detection, update notifiers, Flatpak

**NetworkManager:**
- D-Bus property `org.freedesktop.NetworkManager.Metered` (type `u`, global, "equivalent to the metered property of the device associated with the primary connection"). A per-device `org.freedesktop.NetworkManager.Device.Metered` also exists. Source: networkmanager.dev API docs.
- `NMMetered` values: 0 UNKNOWN, 1 YES (explicit). The rest, from memory and consistent with the docs: 2 NO, 3 GUESS_YES, 4 GUESS_NO.
- The docs say: "treat NM_METERED_GUESS_YES like NM_METERED_YES". Guesses come from device type (for example modems) or DHCP `ANDROID_METERED`.
- Query: `busctl get-property org.freedesktop.NetworkManager /org/freedesktop/NetworkManager org.freedesktop.NetworkManager Metered` returns `u N`.
- `nmcli -t -g GENERAL.METERED device show <dev>` is UNVERIFIED. Profile setting: `nmcli con mod <c> connection.metered yes`.
- Prepaid Wi-Fi routers will usually report GUESS_NO, so kiri-welcome or the updater should offer "this connection is metered".

**cachy-update:**
- `cachy-update 4.5.1-1` is a fork of `Antiz96/arch-update` v4.5.1 (AUR `arch-update 4.5.1-1`). It is installed by the netinstall KDE and GNOME groups (`netinstall.yaml:218,282`).
- No metered, battery or AC awareness (grep of `cachy-update/` source found none).
- Timer `res/systemd/arch-update.timer`: `OnStartupSec=2min`, `RandomizedDelaySec=1h`, `OnUnitActiveSec=1d`.
- `src/lib/check_updates.sh:11-13` runs `checkupdates` with a **fresh `mktemp` DB dir each time**, so every check downloads all sync DBs in full. Measured `Content-Length`:

| DB | size |
|---|---|
| core.db | 131 KB |
| extra.db | 9.11 MB |
| multilib.db | 85 KB |
| cachyos.db | 550 KB |
| cachyos-v3.db | 178 KB |
| cachyos-core-v3.db | 118 KB |
| cachyos-extra-v3.db | 4.68 MB |

  That is **about 9.9 MB per check generic, about 14.8 MB with v3; daily checks come to about 300-450 MB a month.**
- `kiri-update` should:
  1. Skip checks when Metered is 1 or 3.
  2. Check far less often, for example weekly.
  3. Reuse a persistent DB dir with `pacman -Sy --dbpath`, so If-Modified-Since applies.
  4. Show the size with `pacman -Sup --print-format '%s'` or `-Si` sums before downloading.
- octopi is not in the KDE install set (it only appears in the legacy `removeun-online` list). `pacman-contrib` is in netinstall (`netinstall.yaml:95`). Whether `paccache.timer` is enabled by default is UNVERIFIED.
- Upstream ISO `pacman.conf:40` has `ParallelDownloads = 10`; we want 3.

**KDE Discover / Flatpak:**
- Discover and Flatpak are not in the CachyOS KDE netinstall set.
- If Phase 7 adds Flatpak + Discover:
  - `kcm/updatessettings.kcfg` (file `PlasmaDiscoverUpdates`, group `Global`) defaults to `UseUnattendedUpdates=false` and `RequiredNotificationInterval=86400`.
  - Setting `RequiredNotificationInterval=-1` stops the notifier from triggering checks (`notifier/DiscoverNotifier.cpp:153`).
  - Unattended updates are already refused on metered connections through `QNetworkInformation::isMetered()` (`DiscoverNotifier.cpp:255-267`).
  - `discoverrc [Software] UseOfflineUpdates=false` by default.
  - Ship these as `/etc/xdg/PlasmaDiscoverUpdates` with `[Global] UseUnattendedUpdates=false` and `RequiredNotificationInterval=-1`.
- The flatpak CLI has no background updater of its own.

### 7. GitHub Releases as a pacman repo, and CI disk

**Releases:**
- Verified limits (github/docs `about-releases.md:49` + `data/variables`): **at most 1000 assets per release, each file under 2 GiB**, no limit on total size or bandwidth.
- **Consequence: a 6 GB ISO cannot be a single release asset.** Options:
  - split parts (bad for users)
  - SourceForge or Internet Archive
  - own mirror
  - torrent
  - keep the ISO under 2 GiB (not realistic for offline)
  This needs your decision.
- Repo hosting caveats (community-reported; UNVERIFIED by test upload):
  1. `repo-add` makes `kiri.db` / `kiri.files` symlinks. Assets cannot be symlinks, so upload real copies of `kiri.db`, `kiri.db.sig`, `kiri.files`, `kiri.files.sig`.
  2. GitHub rewrites special characters in asset names; `:` (pacman epochs) is reportedly replaced, which would cause a 404. So **never use epochs in `[kiri]` packages**. `onlyoffice-bin` AUR is `10.0.0-1`, no epoch.
  3. The download URL redirects to a signed `githubusercontent` URL; pacman/libcurl follows redirects.
  4. Assets cannot be overwritten atomically (`gh release upload --clobber` deletes and re-uploads), so clients can briefly see a DB/package mismatch.
  5. Use a fixed rolling tag (for example `Server = https://github.com/<owner>/<repo>/releases/download/repo/`), or `/releases/latest/download/`.

**Runners:**
- Docs (`supported-github-runners.md`): Linux x64 standard runner is 4 vCPU, 16 GB RAM, **14 GB SSD** (listed). Real free space is commonly reported as larger, with a big `/mnt`; that is UNVERIFIED.
- Upstream builds its about-3 GB ISO for PRs on `ubuntu-latest` in `archlinux:base-devel` with `--privileged` (`cachyos-live-iso/.github/workflows/build.yml:16-21`), with no disk-freeing step. Pushes may use a self-hosted runner through `vars.CI_RUNNER` (lines 10-13).
- A kiriOS build with a 6 GB ISO + offline repo will need about 25-30 GB of work space (estimate, UNVERIFIED). Expect to need a free-disk-space step or `/mnt` as the work dir, or a self-hosted runner.

### Open items

- Where `/etc/pacman-more.conf` comes from.
- Whether `paccache.timer` is enabled by default on CachyOS.
- The exact nmcli field name for metered state.
- The `:` asset renaming on GitHub (test with a dummy release).
- How large the first `-Syu` is after enabling v3 on a full kiri-meta install.
