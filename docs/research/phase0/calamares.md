# Calamares installer config research (Phase 0)

**Sources cloned** (all under `C:/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/`):
- `cachyos-calamares/`: https://github.com/CachyOS/cachyos-calamares, default branch `cachyos`, HEAD `2462d7a` (2026-11-24, full history fetched). Below, **CAL** means `cachyos-calamares/src/`.
- `cachyos-pkgbuilds/`: https://github.com/CachyOS/CachyOS-PKGBUILDS, HEAD `f881868` (2026-12-07).
- `cachyos-live-iso/` (already present, HEAD 03b8f5e). Below, **ISO** means `cachyos-live-iso/archiso/`.

**No separate config repo.** There is no `cachyos-calamares-config` repo and no `-next`/`cachyos-qt6` branch in use. The config ships inside the `cachyos-calamares` source tree.
- `cachyos-pkgbuilds/cachyos-calamares/PKGBUILD` is `pkgver=3.4.2 pkgrel=10`, built from `source=git+…#branch=cachyos` with `-DWITH_CACHYOS_INSTALLER=ON`. It depends on `cachyos-installer-libs` (gucc).
- What `package()` installs:
  - `settings_offline.conf` and `settings_online.conf` go to `/usr/share/calamares/`, and `settings_online.conf` is also copied to `/usr/share/calamares/settings.conf`.
  - Every `src/modules/*/*.conf` goes to `/etc/calamares/modules/` (owned by the package).
  - `src/scripts` goes to `/etc/calamares/scripts`, and `src/images` to `/etc/calamares/images`.
  - `netinstall.yaml` goes to `/etc/calamares/modules/`.
- Other installer-related branches exist (`cachyos-grub-qt6`, `cachyos-limine-qt6`, `cachyos-refind-qt6`, `cachyos-systemd-qt6`, `*-dev`, `deckify`). They are leftovers from the old per-bootloader packages.
  - Bootloaders are now chosen at runtime by `packagechooser@bootloader`. ISO `airootfs/usr/local/bin/removeun:20-24` still lists the old `cachyos-calamares-grub`, `-systemd`, `-refind` and `-config` packages for removal.
- Verified in https://mirror.cachyos.org/repo/x86_64/cachyos/: `cachyos-calamares-3.4.2-10`, `cachyos-installer-libs-0.13.1-1`, `chwd-1.25.0-1`.

**How the ISO launches the installer** (`ISO/airootfs/usr/local/bin/calamares-online.sh`):
1. Line 10: `pacman -Sy archlinux-keyring cachyos-keyring`.
2. Lines 12-13: `pacman-key --populate archlinux cachyos`.
3. Line 37: `pacman -Sy cachyos-calamares cachyos-installer-libs`. This upgrades the installer from the network at every launch and **rewrites `/etc/calamares/modules/*.conf`**.
4. Line 49: copies `/usr/share/calamares/settings_online.conf` to `/etc/calamares/settings.conf`.
5. Line 50: runs `pkexec-wrapper calamares -D6`.

---

## 1. Module sequences

### `cachyos-calamares/settings_online.conf` (the live one)
- `modules-search: [ local ]` (line 6).
- Instances (lines 8-80):
  - `packages@online` → `packages_online.conf`
  - `welcome@online` → `welcome_online.conf`
  - `shellprocess@before-online` → `shellprocess-before-online.conf`
  - `shellprocess@initialize_pacman` → `shellprocess_initialize_pacman.conf`
  - `packagechooser@bootloader` → `packagechooser_bootloader.conf`
  - `packagechooser@desktop` → `packagechooser_desktop.conf`
  - shellprocess instances: `modify_mk_hook`, `reset_mk_hook`, `enable_ufw`, `greetd`, `btrfs_snapshot`, `cleanup_calamares`
  - gucc instances (C++ module backed by cachyos-installer-libs): `modify_mk_hook`, `reset_mk_hook`, `btrfs_snapshot`, `enable_ufw`, `hwclock`, `zfshostid`
- **show** (lines 84-93): `welcome@online`, `locale`, `keyboard`, `packagechooser@bootloader`, `partition`, `packagechooser@desktop`, `netinstall`, `users`, `summary`
- **exec** (lines 94-128):
  1. `partition`, `zfs`, `mount`, `gucc@modify_mk_hook`
  2. `shellprocess@initialize_pacman`, `shellprocess@before-online`
  3. **`pacstrap`**, `machineid`, `users`, `locale`, `keyboard`, `localecfg`
  4. **`chwd`**, **`packages@online`**
  5. `luksbootkeyfile`, `luksopenswaphookcfg`, `fstab`, `plymouthcfg`, `gucc@zfshostid`, `initcpiocfg`, `initcpio`, `networkcfg`, `displaymanager`, `gucc@hwclock`, `grubcfg`, `bootloader`, `gucc@reset_mk_hook`
  6. `services-systemd`, `shellprocess` (default instance), `gucc@enable_ufw`, `shellprocess@greetd`, `gucc@btrfs_snapshot`, `shellprocess@cleanup_calamares`, `umount`
- **show**: `finished`
- Other keys: `branding: cachyos` (line 132), `prompt-install: true`, `hide-back-and-next-during-exec: true`.

### `cachyos-calamares/settings_offline.conf` (still shipped, dead)
- Last touched in commit `94a77b4` (2026-02-21). Its history begins at `85fb8bf` "Add offline and online settings". Commit dates were rewritten by a rebase to 2025-11-16, so the in-repo dates are unreliable.
- **show**: `welcome`, `locale`, `keyboard`, `partition`, `users`, `summary`
- **exec**: `partition`, `zfs`, `mount`, **`unpackfs`**, `machineid`, `fstab`, `locale`, `keyboard`, `localecfg`, `luksbootkeyfile`, `luksopenswaphookcfg`, `initcpiocfg`, `initcpio`, `zfshostid`, `removeuser`, `users`, `networkcfg`, `displaymanager`, `packages@offline`, `hwclock`, `bootloader`, `shellprocess@before`, `services-systemd`, `shellprocess`, `umount`
- It has **no `chwd`, no `pacstrap` and no bootloader chooser**.
- `packages_offline.conf`: `skip_if_no_internet: true`, `update_db: false`, `update_system: false`.
- `unpackfs.conf:119-126` unpacks `/run/archiso/bootmnt/arch/x86_64/airootfs.sfs` (ISO `profiledef.sh:9` `install_dir="arch"` still matches).
- `shellprocess-before.conf` runs `/usr/local/bin/remove-nvidia` and `/usr/local/bin/removeun`.
- Nothing launches it: `calamares-online.sh:21` hard-codes `mode="online"`.

---

## 2. Which module sets what

**Timezone/region**
- `CAL/modules/locale/locale.conf:20-21` sets `region: "America"` and `zone: "New_York"`.
- Lines 119-122: `geoip: {style: json, url: https://geoip.kde.org/v1/calamares}`. GeoIP overrides region/zone when online.
- `welcome_online.conf:85-88` has its own geoip (`style: xml`, `url: https://geoip.kde.org/v1/ubiquity`, `selector: CountryCode`), which sets the UI language/country.
- Supported keys: `region`, `zone`, `useSystemTimezone`, `adjustLiveTimezone`, `localeGenPath` (`locale/Config.cpp:439`), `geoip`.

**Locale**
- The locale module derives LANG/LC_* from the chosen zone/country and the UI language. There is no fixed-default key besides those above.
- `CAL/modules/localecfg/main.py:65-84` (`rewrite_locale_gen`) enables the selected locales and **always adds `en_US.UTF-8`**.
- `mi_NZ.UTF-8` will **not** be generated automatically. kiriOS needs a shellprocess step or `kiri-pacific-defaults` to add it to `/etc/locale.gen` and run `locale-gen`.
- UNVERIFIED: what LANG Calamares picks for `Pacific/Rarotonga` (country CK has no glibc locale). Test this in a VM.

**Keyboard**
- `CAL/modules/keyboard/keyboard.conf`: `xOrgConfFileName`, `convertedKeymapPath`, `useLocale1: true`, `configure: {kwin: false, gnome: false}`.
- Keys read (`keyboard/Config.cpp:940-955`): `xOrgConfFileName`, `convertedKeymapPath`, `writeEtcDefaultKeyboard`, `useLocale1`, `configure.kwin`, `configure.gnome`, `guessLayout` (default true).
- **There is no "default layout" or "second layout" key.** The layout is guessed from the locale.
- The US + `nz(mao)` second layout must be set after install by our defaults package (e.g. `/etc/X11/xorg.conf.d/00-keyboard.conf` or a KDE `kxkbrc` in `/etc/xdg`) or by a post-install shellprocess.

**Filesystem and subvolumes**
- `CAL/modules/partition/partition.conf`:
  - `defaultFileSystemType: "btrfs"` (line 56)
  - `availableFileSystemTypes: ["btrfs","xfs","ext4","f2fs","zfs"]` (line 60)
  - `defaultPartitionTableType: gpt`, `efiSystemPartition: "/boot"`, `efiSystemPartitionSize: 2048M`
  - `userSwapChoices: [none]`, `initialPartitioningChoice: none`
  - `bootloaderOverrides` (lines 65-83): grub uses ESP `/boot/efi` 512M; limine uses ESP `/boot` 4096M.
- `CAL/modules/mount/mount.conf:31-45`: `btrfsSubvolumes` are `/@`, `/@home`, `/@root`, `/@srv`, `/@cache` (`/var/cache`), `/@tmp` (`/var/tmp`), `/@log` (`/var/log`).
- Btrfs mount options: `compress=zstd` (`compress=zstd:1` on NVMe) and `noatime` (lines 52-56).

**User groups**
- `CAL/modules/users/users.conf:17-34`: `defaultGroups` are `wheel`, `rfkill`, `sys`, `users`, `lp`, `video`, `network`, `storage`, `audio`, `nopasswdlogin`.
- Other settings: `sudoersGroup: wheel`, `doAutologin: false`, `setRootPassword: true`, `doReusePassword: true`, `passwordRequirements.minLength: 4`.
- Hostname: `hostname.template: "cachyos-${cpu}"` (line 130). Change this for kiriOS.

**Bootloader choice**
- `CAL/modules/packagechooser/packagechooser_bootloader.conf` uses `mode: required`, `method: legacy` and **`default: limine`**.
- Items: `grub`; `refind` (efiOnly); `systemd-boot` (efiOnly); `limine`.
- The choice is stored in globalstorage as `packagechooser_bootloader` and read by `pacstrap/main.py:101`.
- Bootloader packages added in `pacstrap/main.py:115-122`:

  | Choice | Packages added |
  |---|---|
  | grub | `grub grub-hook cachyos-grub-theme os-prober` |
  | limine | `limine limine-entry-tool` |
  | refind | `refind` |
  | systemd-boot | `systemd-boot-manager` |

- `CAL/scripts/bootloader-post-setup` (run by the default `shellprocess.conf:106`) swaps `limine-entry-tool` for `limine-mkinitcpio-hook` and runs `limine-update`. For systemd-boot it runs `sdboot-manage gen`.

**Package selection**
- `CAL/modules/packagechooser/packagechooser_desktop.conf`: `method: netinstall-select`, **`default: KDE-Desktop`**.
- `CAL/modules/netinstall/netinstall.conf` `groupsUrl`:
  1. `https://raw.githubusercontent.com/CachyOS/cachyos-calamares/cachyos/src/modules/netinstall/netinstall.yaml` (online first)
  2. `file:///etc/calamares/modules/netinstall.yaml` (fallback)
- `netinstall.yaml` (898 lines) has hidden critical groups "CachyOS required" (cachyos-hooks, keyrings, mirrorlists, rate-mirrors, chwd) and "CachyOS kernels" (linux-cachyos and linux-cachyos-lts plus headers).
- It also has a visible "Printing-Support" group at line 848 (`selected: false`): cups, cups-filters, cups-pdf, foomatic-db*, `foomatic-db-gutenprint-ppds`, ghostscript, gsfonts, gutenprint, system-config-printer. HP printers/scanners are a separate group at line 868.
- These selections reach the `packages@online` module through globalstorage `packageOperations`.

**How packages reach the target** (two stages, both pacman, no custom C++)
- Stage 1, **`pacstrap` Python module** (`CAL/modules/pacstrap/main.py`):
  - Reads `basePackages` from `pacstrap.conf:13-54` (base, base-devel, btrfs-progs, cachyos-hooks, cachyos-keyring, cachyos-mirrorlist, cachyos-v3-mirrorlist, cachyos-v4-mirrorlist, cachyos-rate-mirrors, cachyos-settings, linux-firmware, chwd, mkinitcpio, …).
  - Adds kernels (lines 97-98), the bootloader packages, microcode by CPU vendor (lines 125-135) and filesystem extras.
  - Line 169 calls `/etc/calamares/scripts/pacstrap_calamares -c $ROOT pkgs…`. Line 358 of that script runs **`pacman --sysroot "$newroot" -Sy --noconfirm --needed`**.
  - `--sysroot` chroots, so the **target's** `/etc/pacman.conf`, mirrorlists and cache are used. The script's own header (lines 7-10) states "Network is functional" and "A valid mirror appears in /etc/pacman.d/mirrorlist".
  - `pacstrap.conf:62-67` `postInstallFiles` copies `/etc/mkinitcpio.conf`, `dmcheck`, `remove-nvidia`, `bootloader-post-setup` and `shell-setup` into the target.
- Stage 2, **`packages@online`** (`packages_online.conf`):
  - Settings: `backend: pacman`, `update_db: true`, `update_system: true`, `pacman.num_retries: 6`, `disable_download_timeout: true`, `needed_only: true`.
  - It runs inside the target chroot and installs the netinstall/packagechooser selections.
  - The `packages` module also accepts an `operations:` list (`install` / `try_install` / `remove`) in its config.

**chwd**
- `CAL/modules/chwd/main.py:78` runs `["arch-chroot", root_mount_point, "chwd", "--autoconfigure"]`. It runs on the host and chroots into the target.
- It runs **after pacstrap and before `packages@online`** (sequence line 107).
- It uses the target's `/etc/pacman.conf` (chwd defaults `--pmconfig /etc/pacman.conf` and `--pmcachedir /var/cache/pacman/pkg` in `chwd/src/args.rs:65-68`), so it downloads driver packages from whatever repos the target config lists.

**Target pacman.conf and mirrorlist**
- `shellprocess_initialize_pacman.conf` (`dontChroot: true`):
  1. `bash /etc/calamares/scripts/update-mirrorlist`, timeout 3600. The script runs `pacman -Sy cachyos-rate-mirrors rate-mirrors; cachyos-rate-mirrors`.
  2. `create-pacman-keyring` (`pacman-key --init`, then `pacman -Sy cachyos-keyring` and `archlinux-keyring`, 5 retries each, then `--populate`).
  3. Copies the live `/etc/pacman.d/{mirrorlist,cachyos-mirrorlist,cachyos-v3-mirrorlist,cachyos-v4-mirrorlist}`, `gnupg` and `/etc/resolv.conf` into `${ROOT}`.
- `shellprocess-before-online.conf:43-44`:
  - `cp /etc/pacman-more.conf ${ROOT}/etc/pacman.conf`. The source is ISO `airootfs/etc/pacman-more.conf`: `[cachyos]`, `[core]`, `[extra]`, `[multilib]`, ParallelDownloads=10, `SigLevel Required DatabaseOptional`.
  - Then `/etc/calamares/scripts/detect-architecture ${ROOT}/etc/pacman.conf`.

**CPU level**
- `CAL/scripts/detect-architecture` inserts repos **above `[cachyos]`** with `sed -i '/^\[cachyos\]$/i …'`:
  - Zen4/Zen5 with avx512f (lines 7-43): `[cachyos-znver4]`, `[cachyos-core-znver4]`, `[cachyos-extra-znver4]` using `cachyos-v4-mirrorlist`.
  - Otherwise, if `ld-linux --help` reports x86-64-v4: `[cachyos-v4]`, `[cachyos-extra-v4]`, `[cachyos-core-v4]`.
  - Otherwise, if it reports v3: `[cachyos-v3]`, `[cachyos-extra-v3]`, `[cachyos-core-v3]`.
  - Otherwise, plain x86-64: `[cachyos]` plus Arch only.
- This runs before pacstrap, so the first install already pulls optimized packages from the network.

---

## 3. Does the installer need network? Yes, at every stage today
- `welcome_online.conf:58-62` lists `internet` under `required:`. The installer will not proceed offline.
  - `internetCheckUrl: https://wiki.cachyos.org` (line 39).
- `calamares-online.sh:10,37` runs `pacman -Sy` for the keyrings and for calamares itself. The script has no `set -e`, so failures there are ignored, but nothing works afterwards.
- Other network steps:
  - `initialize_pacman`: rate-mirrors.
  - `pacstrap` and `chwd`: download everything from the online mirrors.
  - `packages@online`: `-Sy` and `-Su`.
  - `netinstall`: fetches its yaml from GitHub first.
- **Historically:** an offline installer (unpackfs of airootfs.sfs plus `packages@offline`) existed.
  - ISO `CHANGELOG.md:739` (release **24.05**): "ISO: Drop Offline Installer".
  - Line 749: "shellprocess: Cleanup leftovers from the offline installation".
  - Line 700 (24.06): copytoram re-enabled "because we don't provide the offline installation anymore".
  - Line 1011: copytoram had been disabled because it broke offline install.
  - **Reason** (CachyOS blog https://cachyos.org/blog/2405-may-release/): they dropped it "to avoid extra maintenance work" because they could not provide feature parity.
- `settings_offline.conf` and `packages_offline.conf` are still shipped but unused and unmaintained. They have no chwd, no bootloader chooser and no pacstrap, so they are not a usable base for kiriOS.

---

## 4. Recommended hook points for kiriOS (no fork of cachyos-calamares)

**Do not edit `/etc/calamares/modules/*.conf` in airootfs.** The package owns those files (`cp` in `package()`, no `backup=`). The launcher's `pacman -Sy cachyos-calamares` at `calamares-online.sh:37` overwrites them on every run, and the same happens on any ISO rebuild.

**Config search order** (verified in source):
- settings.conf (`CAL/libcalamares/Settings.cpp:395-412`):
  1. `./settings.conf` (debug mode only)
  2. **`$XDG_CONFIG_DIRS/calamares/settings.conf`** (only with the `-X` flag)
  3. `/etc/calamares/settings.conf`
  4. `/usr/share/calamares/settings.conf`
- Module configs (`CAL/libcalamares/modulesystem/Module.cpp:50-87`):
  - If `-c <dir>` is given, **only** `<dir>/modules/X`.
  - Otherwise: XDG extra dirs (`-X`), then `/etc/calamares/modules/X`, then `/usr/share/calamares/modules/X`.
- Branding (`CAL/calamares/CalamaresApplication.cpp:180-205`): `$XDG_DATA_DIRS/calamares/branding/<name>/` (with `-X`), then `/etc/calamares/branding/`, then `/usr/share/calamares/branding/`.
- XDG munging is in `CAL/libcalamares/utils/Dirs.cpp:85-115`. Each XDG dir `d` contributes `d/calamares/` and `d/`.
- Python modules load from `modules-search` entries. `local` means `/usr/lib/calamares/modules` (`Settings.cpp:117-140`), and absolute dirs can be added.

**Recommended mechanism:** a `kiri-calamares-config` package (in `[kiri]`, also baked into the ISO) plus our own launcher.
1. Install the files to non-conflicting paths:
   - `/usr/share/kiri-calamares/calamares/settings.conf`
   - `/usr/share/kiri-calamares/calamares/modules/*.conf`
   - `/usr/share/kiri-calamares-data/calamares/branding/kiri/` (branding.desc, show.qml slideshow, logos)
2. Ship `/usr/local/bin/kiri-calamares.sh` (new airootfs file, so `calamares-online.sh` stays unmodified upstream) that:
   - does **not** `pacman -Sy` calamares;
   - populates keyrings from the local copies with `pacman-key --populate archlinux cachyos kiri`;
   - runs `XDG_CONFIG_DIRS=/usr/share/kiri-calamares XDG_DATA_DIRS=/usr/share/kiri-calamares-data:/usr/share pkexec-wrapper calamares -X -D6`.
   - Anything we don't override still falls back to `/etc/calamares/modules/*.conf` from upstream. Note: `pkexec` sanitizes the environment, so the env vars may need passing via `pkexec env …` or a wrapper (UNVERIFIED; check `pkexec-wrapper`).
   - The alternative `calamares -c /usr/share/kiri-calamares` is self-contained but needs **every** module config copied into it, which is a bigger diff against upstream.
3. Point the desktop "Install kiriOS" launcher at `kiri-calamares.sh` instead of `calamares-online.sh`.

**What our override files should contain** (concrete keys):
- `settings.conf`: a copy of `settings_online.conf` with these changes:
  - `branding: kiri`
  - `welcome@kiri` (config `welcome_kiri.conf`)
  - replace `shellprocess@initialize_pacman` and `shellprocess@before-online` with `shellprocess@kiri_pacman`
  - `packages@kiri`
  - optionally `modules-search: [ local, /usr/lib/kiri-calamares/modules ]` for a custom Python job
- `welcome_kiri.conf`: `requirements.required: [ ram ]` (drop `internet`), keep `check: [storage, ram, power, internet, root, screen]` as warnings only, `geoip` removed, URLs pointing at kiri.
- `locale.conf`: `region: "Pacific"`, `zone: "Rarotonga"`, `geoip` removed or kept (an offline GeoIP lookup simply fails and the default stays).
- `partition.conf`: keep `defaultFileSystemType: "btrfs"`. Consider `initialPartitioningChoice: erase` for non-technical users.
- `users.conf`:
  - `hostname.template: "kirios-${cpu}"`
  - `defaultGroups` same as upstream (`lp` and `sys` already included; `sys` is CUPS admin on Arch, `wheel` too).
  - Optionally `scanner` with `must_exist: false` (UNVERIFIED whether current sane needs it; Arch uses uaccess).
- `packagechooser_bootloader.conf`: keep `default: limine`. It is the only path with full snapper and boot-to-snapshot (see §5). Consider hiding `systemd-boot`, which gets no snapshots.
- `packagechooser_desktop.conf`: `default: KDE-Desktop`. Ideally restrict `items` to KDE plus "No desktop".
- `netinstall.conf`: `groupsUrl: [ file:///usr/share/kiri-calamares/calamares/modules/netinstall.yaml ]`. The upstream first URL hits GitHub.
  - Our yaml adds a hidden, critical, selected group `"kiriOS (hidden)"` with `kiri-keyring`, `kiri-mirrorlist`, `kiri-meta`, and sets the Printing group `selected: true`.
- `packages_kiri.conf`: `backend: pacman`, `update_db: true`, `update_system: false` (to save data; `true` needs network), `pacman: {num_retries: 6, disable_download_timeout: true, needed_only: true}`.
  - Also `operations: [ { install: [ kiri-meta ] } ]` as a belt-and-braces alternative to the netinstall group.
- `pacstrap.conf`:
  - Add `kiri-keyring` and `kiri-mirrorlist` to `basePackages` so `[kiri]` is trusted before `packages` runs.
  - `postInstallFiles` can carry extra files, e.g. `/etc/kiri/...`.
- `shellprocess_kiri_pacman.conf` (`dontChroot: true`):
  1. Same copies as upstream (mirrorlists, gnupg, resolv.conf).
  2. Copy our own `pacman-kiri.conf` to `${ROOT}/etc/pacman.conf`.
  3. Run `/etc/calamares/scripts/detect-architecture ${ROOT}/etc/pacman.conf`.
  4. Append `[kiri]` with `Include = /etc/pacman.d/kiri-mirrorlist` **after** `[multilib]`.
  5. Copy `kiri-mirrorlist` to `${ROOT}/etc/pacman.d/`.
  6. Make rate-mirrors optional: `- "-bash /etc/calamares/scripts/update-mirrorlist"` with a short timeout. The `-` prefix makes it non-fatal.
- Post-install shellprocess (chrooted): run after the default `shellprocess` step to:
  - `sed -i 's/TARGET_OS_NAME=.*/TARGET_OS_NAME="kiriOS"/' /etc/limine-snapper-sync.conf`, because upstream `bootloader-post-setup:7` hard-codes "CachyOS";
  - add `mi_NZ.UTF-8` and run `locale-gen`, unless `kiri-pacific-defaults` does that in its own install script.

**Offline install (Phase 5) hook**
- During install, the target `pacman.conf` should list only `[kiri-offline]` with `Server = file:///opt/kiri-offline`.
- `pacstrap` uses `--sysroot` (chroot) and `chwd` and `packages` run chrooted, so the offline repo must be visible inside `${ROOT}`: bind-mount it, e.g. `mount --bind /run/archiso/…/kiri-offline ${ROOT}/opt/kiri-offline`. Mount it in `kiri_pacman` and unmount and remove it before `umount`.
- A final shellprocess then writes the online `pacman.conf`: `pacman-kiri.conf`, then detect-architecture, then `[kiri]`.
- Upstream `detect-architecture` adds v3/v4/znver4 repos before pacstrap. Offline we can install generic x86-64 packages and switch the config afterwards.
  - pacman only upgrades when the version is newer, so same-version v3 packages are not re-downloaded at once. The machine migrates as packages update. This is a data-saving trade-off to document; real-world behaviour is UNVERIFIED.
- `chwd --autoconfigure` needs every NVIDIA variant present in the offline repo.

---

## 5. Snapshot integration (btrfs)

**Packages pacstrap adds for btrfs root** (`CAL/modules/pacstrap/main.py:143-150`):

| Bootloader | Packages added |
|---|---|
| limine | `snapper btrfs-assistant limine-snapper-sync` |
| grub | `snapper btrfs-assistant grub-btrfs-support` |
| refind | `snapper btrfs-assistant refind-btrfs` |
| systemd-boot | **nothing** (no snapshots) |

**Limine only** (`CAL/scripts/bootloader-post-setup:3-28`):
- If `/etc/limine-snapper-sync.conf` exists, it sets `TARGET_OS_NAME="CachyOS"` and runs `pacman -S cachyos-snapper-support` (comment: "the snapper setup doesn't work correctly at pacstrap step").
- It enables `limine-snapper-sync.service`.
- It writes `/etc/mkinitcpio.conf.d/10-limine-snapper-sync.conf` with `HOOKS+=(sd-btrfs-overlayfs)`, then runs `limine-update`.
- For grub and refind, `cachyos-snapper-support` is **not** explicitly installed. Whether `grub-btrfs-support` pulls it in is UNVERIFIED (its PKGBUILD is not in the CachyOS-PKGBUILDS repo).

**`cachyos-snapper-support` 1.0.2-2** (`cachyos-pkgbuilds/cachyos-snapper-support/PKGBUILD`):
- `depends=(snapper snap-pac)`, `conflicts=(timeshift)`.
- Installs `/etc/snapper/config-templates/cachyos-root`.
- Its `.install` (read via `git show HEAD:…`) enables `snapper-cleanup.timer` and runs `snapper -c root create-config --template cachyos-root /`.
- Template settings: `NUMBER_LIMIT="2-50"`, `NUMBER_LIMIT_IMPORTANT="4-15"`, `TIMELINE_CREATE="no"`, `SPACE_LIMIT="0.5"`, `FREE_LIMIT="0.2"`.
- `snap-pac` provides the automatic pre/post snapshots on every pacman transaction.

**Installation snapshot**
- `gucc@btrfs_snapshot` (C++, `CAL/modules/gucc/GuccJob.cpp:57-58` calls `gucc::fs::create_btrfs_installation_snapshot`) and the equivalent `CAL/scripts/btrfs-installation-snapshot` create an "important" snapper snapshot.
- The script names it "Fresh CachyOS Installation" and records its ID in `/etc/cachyos/installation-snapshot`.
- It only does this if `cachyos-snapper-support` is installed. That the C++ version has the same behaviour is UNVERIFIED (it lives in the cachyos-installer-libs source, not cloned).

**Existence verified:**
- In https://mirror.cachyos.org/repo/x86_64/cachyos/: `cachyos-snapper-support-1.0.2-2-any`, `limine-snapper-sync-1.33.1-1`, `grub-btrfs-support-1.0.0-2-any`, `refind-btrfs-0.6.5-2-any`, `limine-mkinitcpio-hook-1.41.0-1`, `limine-entry-tool-1.41.0-1`, `systemd-boot-manager-24-1`, `grub-hook-2.1-2`, `cachyos-grub-theme-1.0.0-1`, `cachyos-rate-mirrors-27-1`.
- Arch `[extra]` (archlinux.org JSON): `snapper 0.13.2-2`, `snap-pac 3.0.1-3`, `btrfs-assistant 3.1.0-1`, `grub-btrfs 4.14-1`, `refind 0.14.2-3`.

**Recommendation for kiriOS**
- Keep btrfs + **Limine** (the upstream default) for power-cut protection.
- Add `cachyos-snapper-support` directly to the pacstrap `basePackages` override, or to `kiri-meta` depends. This guarantees snap-pac pre/post snapshots no matter which bootloader is chosen. UNVERIFIED: whether pacstrap-time install works; upstream's comment says it did not, which is why they install it in post-setup.

---

## Other observations
- `services-systemd.conf` already enables `cups`, `avahi-daemon`, `systemd-timesyncd`, `bluetooth`, `fstrim.timer` and user `arch-update.timer`.
  - It does **not** enable `cups.socket` or `ipp-usb`. Add them in our override or a `kiri-printing` install hook.
  - Its `firewalld` entry is `mandatory: false`.
- The live ISO `airootfs/etc/pacman.conf:73-75` sets `[cachyos] SigLevel = Optional TrustAll`. `pacman-more.conf` (target) does not. Only `removeun-online` (`removeun-online:33`) references it.
- `ISO/packages_desktop.x86_64:18` includes `cachyos-calamares`. `profiledef.sh:4,9,11`: `iso_name="cachyos"`, `install_dir="arch"`, `bootmodes=('bios.syslinux' 'uefi.grub')`.