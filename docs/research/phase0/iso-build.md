# Phase 0: CachyOS-Live-ISO build internals

Clone: `C:/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/cachyos-live-iso`, HEAD `03b8f5e` (2026-12-08). Paths below are relative to that clone unless marked otherwise. Other clones under the same scratchpad: `archiso` (tag v92), `cachyos-welcome` (v0.28.2), `cachyos-kde-settings`, `cachyos-hooks-src`, `quicktest`, `cachyos-pkgbuilds` (sparse). I also used an existing `cachyos-calamares` clone (HEAD 2462d7a, 2026-11-24).

## 1. Build pipeline

**Entry point: `buildiso.sh`**
- `src_dir=$(pwd)` (line 13), so it must be run from the repo root.
- `work_dir=${src_dir}/build` (line 18), `outFolder=${src_dir}/out` (line 19). Default profile is `desktop` (line 21).
- Options are `-p <profile> -c -r -w -v` (line 42).
- `-r` builds in a tmpfs `mktemp -d`, but only if the host has more than 23 GB RAM (lines 62-65).
- `check_root` is commented out (line 60). Instead the scripts call `sudo` internally.
- `check_requirements` (`util.sh:33-62`) checks `pacman -Qi archiso` and tries to install it with yay or trizen if missing.

**`run_build` → `prepare_profile` (`util-iso.sh:127-160`).** It edits the source tree `${src_dir}/archiso` in place before anything is copied:
1. `change_grub_version`: sed sets `CACHYOS_VERSION="YYMMDD"` in `archiso/grub/grub.cfg` (line 91). `loopback.cfg` is not touched and stays `GIT`.
2. `fetch_cachyos_mirrorlist`: curls `https://github.com/CachyOS/CachyOS-PKGBUILDS/raw/master/cachyos-mirrorlist/cachyos-mirrorlist` into `airootfs/etc/pacman.d/cachyos-mirrorlist` (lines 82-87).
3. Masks `cachyos-rate-mirrors.timer` with a symlink to /dev/null (line 139).
4. `generate_motd` writes a CachyOS-branded `airootfs/etc/motd` (lines 58-80).
5. Profile selection is hard-coded:
   ```
   if [ "$profile" == "desktop" ]; then
       cp archiso/packages_desktop.x86_64 archiso/packages.x86_64
       ln -sf /usr/lib/systemd/system/plasmalogin.service airootfs/etc/systemd/system/display-manager.service
   else die "Unknown profile"
   ```
   (lines 144-149). So `-p` only selects between hard-coded branches. Any other value dies. `-p` never selects a different directory: the profile directory is always `archiso/`.
6. Three generators:
   - `generate_environment`: writes `ZPOOL_VDEV_NAME_PATH=1`, desktop only.
   - `generate_version_tag`: writes `/etc/version-tag` = YYMMDD, desktop only.
   - `generate_edition_tag`: writes `/etc/edition-tag` = the profile name.
7. `iso_file=$(gen_iso_fn).iso` → `cachyos-<profile>-linux-YYMMDD.iso` (lines 230-243).

**Then `run_build` (lines 162-228):**
- With `-v` it seds `/usr/bin/mkarchiso` to `quiet="n"` (line 170).
- Unless `-c`, it unmounts and deletes `build/`.
- `cp -r archiso ${work_dir}/archiso` (line 181).
- `modify_mkarchiso` patches the host's `/usr/bin/mkarchiso` with sudo so it deletes `archlinux-keyring-wkd-sync.timer` (lines 116-125).
- Builds: `sudo mkarchiso -v -w ${work_dir} -o out/<profile> ${work_dir}/archiso/` (line 190).
- Copies `build/iso/arch/pkglist.x86_64.txt` to `<iso>.pkgs.txt`.
- **Hard-coded rename:** `mv out/<profile>/cachyos-$(date +%Y.%m.%d)-x86_64.iso → ${iso_file}` (line 194). If `iso_name` in `profiledef.sh` changes, this mv fails and the build aborts (set -e plus ERR trap).
- Writes `.sha1`/`.sha256` (`util.sh:81-85`). GPG-signs only if `GPGKEY` is set in makepkg.conf (`util.sh:87-109`, `util-iso.sh:208-215`).

**mkarchiso**
- Comes from the Arch package `archiso` **92-1 (extra)**. mkinitcpio hooks come from `mkinitcpio-archiso` **73-1 (extra)**. Both verified via the archlinux.org JSON search.
- Package list: mkarchiso reads `${profile}/packages.${arch}` (archiso `mkarchiso:1634-1638`), hence the generated `packages.x86_64`.
- `bootstrap_packages.x86_64` (`arch-install-scripts`, `base`) is only used for bootstrap buildmode. Commit 89a854d removed buildmodes from profiledef, so the default is `iso`.
- Build order (`mkarchiso:1861-1884`): `_make_custom_airootfs` (copies airootfs, applies file_permissions) → `_make_packages` (`pacstrap -C <work>/iso.pacman.conf -c -G -M`; `-c` uses the **host** package cache) → `_make_version` (appends `IMAGE_ID=${iso_name}` and `IMAGE_VERSION` to os-release, lines 1782-1792) → `_make_customize_airootfs` (copies /etc/skel into the home of every passwd user, lines 399-413) → `_make_pkglist` → `_cleanup_pacstrap_dir`.
- `_cleanup_pacstrap_dir` **deletes `/var/cache/pacman/pkg/*` and the sync DBs inside the airootfs** (`mkarchiso:168-172`).
- archiso 92 can run rootless: it uses `unshare --map-auto --map-root-user` and `pacstrap -N` when EUID≠0 (`mkarchiso:352-354, 1967-1977`) and warns when run via sudo. CachyOS still calls `sudo mkarchiso`.

**Host requirements**
- `README.md`: `archiso mkinitcpio-archiso git squashfs-tools grub`.
- CI installs `archiso cachyos-keyring mkinitcpio-archiso squashfs-tools grub` (`build.yml:52`). grub is 2.16-1 (core).
- The host must have the CachyOS key: `pacman-key --recv-keys F3B607488DB35A47 --keyserver keyserver.ubuntu.com && pacman-key --lsign-key F3B607488DB35A47`, plus a `[cachyos]` repo inserted before `[core]` (`build.yml:43-47`). pacstrap verifies against the host keyring.
- curl is needed for the mirrorlist fetch. sudo is needed throughout.
- **Root:** effectively yes (sudo mkarchiso, sudo rm, sudo sed on /usr/bin/mkarchiso). CI runs it as non-root user `builder` with NOPASSWD sudo (`build.yml:54-64`).
- `ci.build.sh` is **dead/stale**: it references `./fix_permissions.sh` and `./mkarchiso`, neither of which exists in the repo.

**CI host (`.github/workflows/build.yml`)**
- Container `archlinux:base-devel`, `--privileged`.
- Runner: `ubuntu-latest` for PRs; for pushes, `vars.CI_RUNNER` (self-hosted `cachyos-actionserver`) or `ubuntu-latest` (lines 12-22).
- The self-hosted runner shares the ISO through `/srv/gha/liveiso/<run_id>`. The comment there says a **"3 GB artifact"** (line 15), which is evidence the stock ISO is about 3 GB.

**Disk and RAM**
- No stated disk requirement.
- RAM: more than 23 GB is needed only for the `-r` in-RAM build.
- The stock build does fit on GitHub-hosted `ubuntu-latest`, because PRs build there.
- Size of the work dir: UNVERIFIED (likely about 10–15 GB). The airootfs uses squashfs `xz -Xbcj x86 -b 1M` (`profiledef.sh:16-17`).
- This Windows host cannot build. Phase 1 needs an Arch container (privileged, because pacstrap does mounts) or a VM.

## 2. Adding a "kiri" profile with minimal upstream diffs

Facts:
- There is a single profile directory, `archiso/`.
- `-p` is a hard-coded if-branch that dies on unknown values (`util-iso.sh:144-149`).
- `version-tag` and `environment` are only written when the profile is `desktop` (lines 96, 106).
- The ISO name and the `mv` are hard-coded to `cachyos` (`util-iso.sh:194, 232`).
- `prepare_profile` mutates the source tree, and `cp -r archiso` uses a path relative to cwd.
- `edition-tag` equals the profile name. cachyos-hello's checks branch on `desktop`/`handheld` (`cachyos-welcome/src/installer.rs:44-101`).

**Recommended design: zero edits to files under `iso/`.** Our `scripts/build-iso.sh` does the following:
1. Copy `iso/` to a staging dir (excluding `.git`, `build`, `out`).
2. Overlay `profiles/kiri/archiso/**` onto `staging/archiso/`: replacement airootfs files, splash images, extra airootfs files.
3. Build the package list: `packages_desktop.x86_64` + `profiles/kiri/packages.add` − `packages.remove`, written to `staging/archiso/packages_desktop.x86_64`.
4. **Append** overrides to the staged `profiledef.sh`. It is bash, so the last assignment wins:
   - `iso_name=kirios`
   - `iso_label=KIRI_YYYYMM`
   - `iso_publisher`, `iso_application`
   - `file_permissions+=(...)` for our scripts
5. Append `[kiri]` **after `[multilib]`** to three files:
   - staged `archiso/pacman.conf` (build time)
   - `airootfs/etc/pacman.conf` (live)
   - `airootfs/etc/pacman-more.conf` (the **target system template**; see §5)
6. sed `CachyOS` → `kiriOS` (capitalised token only, so `linux-cachyos` kernel paths and the `cachyos` menu ids stay intact) in `grub/grub.cfg`, `grub/loopback.cfg`, `syslinux/*.cfg` and `efiboot/loader/entries/*.conf`.
7. Then either:
   - **(a) preferred:** call `mkarchiso` directly and reimplement `prepare_profile`'s steps (version sed, mirrorlist fetch, rate-mirrors mask, our motd, display-manager symlink, packages copy, environment, version-tag, `edition-tag=desktop`, mkarchiso keyring-timer patch). This is about 30 lines and removes the hard-coded name problem. The weekly upstream-sync PR must flag diffs in `util-iso.sh` `prepare_profile`/`run_build`.
   - **(b)** run the staged `./buildiso.sh -p desktop` and fix the rename, either by keeping `iso_name=cachyos` and renaming afterwards (but `IMAGE_ID=cachyos` then ends up in os-release) or by sed-patching staged `util-iso.sh:194,232`.

Using `-p desktop` keeps `edition-tag=desktop`, so cachyos-hello's checks behave normally.

**ADD (our repo, outside `iso/`):**
- `scripts/build-iso.sh`
- `profiles/kiri/packages.add`, `packages.remove`
- `profiles/kiri/profiledef.append.sh`
- `profiles/kiri/pacman-kiri.conf` (snippet)
- `profiles/kiri/archiso/airootfs/etc/{os-release,hostname,motd,kirios-release?}`
- an installer launcher (`airootfs/etc/skel/Desktop/…` or `/usr/share/applications`) plus `usr/local/bin/kiri-installer.sh` (offline-aware)
- `airootfs/opt/kiri-offline/` (generated at build)
- `syslinux/splash.png`, `syslinux/splash1.png`, `grub/splash.png`

**MODIFY upstream:** none with option (a). One or two lines in `util-iso.sh` with option (b) unpatched; record it in `docs/UPSTREAM-DIFF.md`.

## 3. Where branding lives

| Item | Location |
|---|---|
| iso_name / label / publisher / application / version | `archiso/profiledef.sh:4-8`: `cachyos`, `COS_YYYYMM`, `CachyOS <https://cachyos.org>`, `CachyOS Live/Rescue DVD`, `YYYY.MM.DD` |
| ISO file name | `util-iso.sh:230-243` (`cachyos-desktop-linux-YYMMDD.iso`), plus the mv at line 194 |
| GRUB text | `grub/grub.cfg`: lines 3 and 71 ("Welcome to CachyOS $CACHYOS_VERSION Live ISO"), entries at 80/86/92/98, `default=cachyos` at line 66 |
| GRUB loopback | `grub/loopback.cfg:3,47,56,62` |
| GRUB splash | `grub/splash.png` (320K) is copied to the ISO (`mkarchiso:783-784`) but **not referenced** in grub.cfg, so it is unused |
| syslinux | `archiso_head.cfg:3` (`MENU TITLE CachyOS`), `:4` (`MENU BACKGROUND splash.png`); `archiso_sys-linux.cfg:3-17`; `archiso_pxe-linux.cfg`; `splash.png` (320K) and `splash1.png` |
| syslinux quirk | `archiso_sys.cfg:3` says `DEFAULT arch64`, but the labels are `cos64`/`cos64fb` (upstream mismatch) |
| systemd-boot entries | `efiboot/loader/entries/*.conf` titles "CachyOS %ARCH% UEFI Default". Only used if bootmode `uefi.systemd-boot`; the current bootmodes are `bios.syslinux uefi.grub` (`profiledef.sh:11`) |
| Live os-release | `airootfs/etc/os-release` (NAME/PRETTY_NAME CachyOS, `ID=arch`, LOGO=cachyos); mkarchiso appends IMAGE_ID/IMAGE_VERSION |
| Installed os-release | **`cachyos-hooks`** (2026.10.23-1, in the Calamares `basePackages`, `cachyos-calamares/src/modules/pacstrap/pacstrap.conf`) ships `os-release.hook` (Target=filesystem), `lsb-release.hook` and `cachyos-branding.hook`. These run `/usr/share/libalpm/scripts/cachyos-branding`, which seds `/etc/os-release` to `ID=cachyos`, `ID_LIKE=arch`, `NAME="CachyOS Linux"`, and `/etc/issue` (`cachyos-hooks-src/cachyos-branding:34-62`). This happens **on every `filesystem` upgrade**, so kiri-branding needs its own later-sorting hook (e.g. `zz-kiri-branding.hook`) on the same triggers plus kiri-branding |
| cachyos-release | `airootfs/etc/cachyos-release` (LSB-style, DISTRIB_ID=CachyOS) |
| version-tag / edition-tag | generated into `airootfs/etc/` (`util-iso.sh:103-114`); read by `calamares-online.sh:32` and by cachyos-hello |
| hostname | `airootfs/etc/hostname` = `CachyOS` |
| motd | generated by `util-iso.sh:58-80` |
| Live user | `airootfs/etc/passwd:2` `liveuser` uid 1000; `shadow` has an empty password for root and liveuser |
| Display-manager autologin | `airootfs/etc/plasmalogin.conf` and `plasmalogin.conf.d/autologin.conf` (User=liveuser, Session=plasma.desktop). DM symlink created at build time (`util-iso.sh:146`). `plasma-login-manager` 6.8.4-1 is in Arch extra |
| Wallpaper | `cachyos-kde-settings` (4.9-8 in the [cachyos] repo) `etc/skel/.config/plasma-org.kde.plasma.desktop-appletsrc:135` points to `/usr/share/wallpapers/cachyos-wallpapers/north.png`. `cachyos-wallpapers` (r23.964263e-1) is **not** in `packages_desktop.x86_64` and is not a dependency of cachyos-kde-settings (PKGBUILD depends: ttf-fantasque-nerd, noto-fonts, ttf-fira-sans, capitaine-cursors, cachyos-alacritty-config). The live wallpaper actually shown is UNVERIFIED (probably the Plasma default) |
| Plymouth / GRUB theme packages | `cachyos-plymouth-theme`, `cachyos-plymouth-bootanimation`, `cachyos-grub-theme` exist in [cachyos] but are not on the ISO list; the installer adds them |
| Calamares branding / slideshow | inside the `cachyos-calamares` package (3.4.2-10); not in this repo |

## 4. Live session

**User setup**
- liveuser is defined statically in `airootfs/etc/{passwd,shadow,group,gshadow}`.
- Groups (`group:2-16`): sys, network, power, adm, wheel, uucp, optical, rfkill, video, storage, audio, users, nopasswdlogin, autologin.
- `sudoers.d/g_wheel` is `%wheel ALL=(ALL) NOPASSWD: ALL`.
- `polkit-1/rules.d/49-nopasswd_global.rules` returns YES for wheel.
- Home is populated from /etc/skel by mkarchiso (`mkarchiso:399-413`).

**Autologin**
- Graphical: plasmalogin as above. Live skel also has a kwin override with `--no-lockscreen` (`etc/skel/.config/systemd/user/plasma-login-kwin_wayland.service.d/override.conf`), plus kscreenlocker/powerdevil configs, and `plasma-welcomerc` set to `LiveEnvironment=true`.
- Console: `getty@tty1.service.d/autologin.conf` autologs in liveuser.

**Installer launcher**
- **There is no desktop icon upstream.** `prepare-live-desktop.sh:10-13` has the calamares.desktop copy commented out, and the script is never invoked.
- The installer is started from the **cachyos-hello** "Launch installer" button (`cachyos-welcome/i18n/en/cachyos_hello.ftl:94`). The button is shown when `/run/archiso` exists and `/usr/bin/calamares` is a file (`installer.rs:230-233`).
- Hello autostarts because the `cachyos-hello` PKGBUILD installs `/etc/skel/.config/autostart/cachyos-hello.desktop` (end of `package()` in `cachyos-pkgbuilds/cachyos-hello/PKGBUILD`).
- Before launching, hello runs `connectivity_check` (**Fail** if https://cachyos.org and pings are unreachable), `edition_compat_check`, and `outdated_version_check` (**Fail** if `https://cachyos.org/versions.json` is unreachable) (`installer.rs:44-160`).
- It then execs `/usr/local/bin/calamares-online.sh` (`installer.rs:168`).
- `calamares-online.sh` does:
  - `rm -rf /etc/pacman.d/gnupg`
  - `pacman -Sy archlinux-keyring cachyos-keyring`
  - `pacman -Sy cachyos-calamares cachyos-installer-libs`
  - copies `/usr/share/calamares/settings_online.conf` → `/etc/calamares/settings.conf`
  - runs `pkexec-wrapper calamares -D6`

  All of these steps need the network (lines 5-50).
- **Conclusion: the upstream installer path is online-only twice over** (hello checks plus the script). kiriOS needs its own launcher and script.

## 5. Offline cache / local repo; CPU-level repos

**Offline support**
- There is **no** offline support today. A grep for offline, `/opt`, repo-add, localrepo and CacheDir finds only commented defaults.
- CHANGELOG 24.05: "ISO: Drop Offline Installer" (line 739). 24.06: copytoram enabled "because we don't provide the offline installation anymore" (line 700).
- Current boot entries use `copytoram=auto cow_spacesize=10G` (`grub.cfg:82`). A larger squashfs that includes an offline repo may need `copytoram=n`; the threshold of archiso's `copytoram=auto` is UNVERIFIED.
- mkarchiso wipes `/var/cache/pacman/pkg` in the airootfs (`mkarchiso:172`), so an offline repo must live elsewhere, e.g. `airootfs/opt/kiri-offline` plus `repo-add`.
- The host cache (`pacstrap -c`) will contain every ISO package after a build. That is a convenient source, but those are **generic x86_64** packages; see below.

**CPU-level repos**
- At build time the ISO uses only `[cachyos] Server = https://mirror.cachyos.org/repo/$arch/$repo` plus Arch core/extra/multilib (`archiso/pacman.conf:76-98`). So **all live-ISO packages are x86-64 baseline**.
- The live `/etc/pacman.conf` has `[cachyos]` (SigLevel Optional TrustAll, Include cachyos-mirrorlist) + core/extra/multilib.
- The target template is `/etc/pacman-more.conf`, the same without TrustAll.
- Calamares `shellprocess-before-online.conf:43-44` runs `cp /etc/pacman-more.conf ${ROOT}/etc/pacman.conf` and then `/etc/calamares/scripts/detect-architecture ${ROOT}/etc/pacman.conf`.
- `detect-architecture` (`cachyos-calamares/src/scripts/detect-architecture:4-68`) decides using `ld-linux-x86-64.so.2 --help` and /proc/cpuinfo:
  - Zen4/Zen5 with avx512f → inserts `[cachyos-znver4]`, `[cachyos-core-znver4]`, `[cachyos-extra-znver4]`
  - else v4 → `[cachyos-v4]`, `[cachyos-extra-v4]`, `[cachyos-core-v4]`
  - else v3 → `[cachyos-v3]`, `[cachyos-extra-v3]`, `[cachyos-core-v3]`

  Each block is inserted **before `[cachyos]`**, using the v3/v4 mirrorlists.
- Mirrorlists come from `cachyos-mirrorlist`, `cachyos-v3-mirrorlist` and `cachyos-v4-mirrorlist`, all 27-1 and all on the ISO list. `shellprocess_initialize_pacman.conf:16-21` copies them to the target.
- The mirror dirs `x86_64_v3/cachyos-{,core-,extra-}v3`, `x86_64_v4/cachyos-{,core-}v4` and `znver4/cachyos-{,core-}znver4` return HTTP 200.
- Legacy `removeun-online` `_try_v3` is effectively dead: `pacman-more.conf` has no `#<disabled_v3>` markers, and `$?` is read after `local` assignments.
- **Implications for kiri:**
  - Add `[kiri]` to the end of `pacman-more.conf`. `detect-architecture` inserts above `[cachyos]`, so `[kiri]` stays last.
  - An offline repo built from the ISO cache gives baseline packages that work on all CPUs. After install, `-Syu` online would then switch packages to v3/v4 builds, which costs data (planning note). A v3 offline set would double the size.

## 6. Test harnesses

**`testiso.sh`** (VirtualBox only, local, not used by CI)
- Creates `~/VirtualBox VMs/CachyOS` with a 10 GB fixed VDI, 7168 MB RAM, 4 CPUs, EFI firmware, NAT.
- Attaches the newest `out/<profile>/*.iso` and starts the VM (lines 26-126).

**CI `quicktest` job** (`build.yml:99-189`)
- Matrix: bootloader [grub, systemd-boot, refind, limine] × filesystem [btrfs, xfs, ext4, f2fs, zfs], max-parallel 4, in a privileged `archlinux:base-devel` container.
- Installs `git ffmpeg imagemagick tesseract-data-eng qemu-desktop`.
- Builds `quickemu` from AUR (4.9.9-2) and checks out `quickemu-project/quicktest` (HEAD 5eaf1c4).
- Runs `./quicktest/quicktest test_install_calamares cachyos dailylive` with env `QUICKEMU_DISPLAY=none`, `QUICKEMU_VM_DIR=./machines`, `QT_TESTCASES_DIR=./testcases`, `QT_SCALE_COMMAND=magick`, `QT_QUICKGET_SKIP=true`, `TEST_BOOTLOADER`, `TEST_FILESYSTEM`.
- VM config is `machines/cachyos-dailylive.conf`: `guest_os="linux"`, `disk_img=cachyos-dailylive/disk.qcow2`, `iso=<first *.iso found>`. RAM, CPU and disk use quickemu defaults (UNVERIFIED values).

**How quicktest works**
- Launches `quickemu --display none --viewer none --width 1408 --height 792 --vm <conf>`. Setting `QUICKEMU_NETWORK=false` adds `--offline`, which is **directly usable for our no-network install test** (`quicktest:660-681`).
- Drives QEMU through the monitor socket `<vm>-monitor.socket` via `socat`: `sendkey <combo>` for input and `screendump x.ppm` for screenshots (`quicktest:422-462, 700-712`).
- OCR: optional `magick` scaling, then `tesseract` (eng), then a text search; inverted-image fallback (`quicktest:469-560`).
- Test script `testcases/cachyos/dailylive/test_install_calamares`:
  1. waits for "LTS Kernel" in GRUB and presses Return
  2. waits for "Launch installer" (the hello window)
  3. Alt+F2 → `CALAMARES_SKIP_GEOIP=1 sudo -E systemd-inhibit dbus-launch calamares -D6` (this **bypasses hello and calamares-online.sh**)
  4. tabs through each page, matching OCR strings from `testcases/cachyos/dailylive/i18n/en_US` ("Welcome to the CachyOS installer", "Keyboard model", "Manual partitioning", "Plasma Desktop", "Additional packages", "All done", …)
  5. test credentials come from the test file; filesystem and bootloader are chosen by down-arrow indices (lines 194-231)
  6. powers off
- Results are uploaded from `results/*`.
- **For kiri:** reuse quicktest with our own `testcases/kirios/...` (new OCR strings) plus `QUICKEMU_NETWORK=false` for Phase 5.

**For a simple boot smoke test / `scripts/test-vm.sh`**
- archiso ships `/usr/bin/run_archiso` (`archiso/scripts/run_archiso.sh`). Flags: `-i <iso>`, `-u` UEFI (default) / `-b` BIOS, `-s` secure boot, `-v` VNC, `-d` as HDD.
- Its QEMU flags: `-machine q35,smm=on -cpu max -smp 4 -m 3072 -enable-kvm`, virtio-scsi cdrom, `-netdev user,hostfwd=tcp::60022-:22`, `-serial stdio -no-reboot`, OVMF `/usr/share/edk2/x64/OVMF_CODE.secboot.4m.fd` + `OVMF_VARS.4m.fd` (package `edk2-ovmf` 202611-1). Replace the netdev with `-nic none` for offline runs.
- The upstream GRUB config enables a serial console at 115200 (`grub.cfg:31-39`) and syslinux has `SERIAL 0 115200`, so a serial-marker smoke test (Phase 8) is feasible. The kernel cmdline has no `console=ttyS0`; we would need to add it in our staged cfgs.

## Other upstream quirks worth knowing
- `profiledef.sh:34` sets permissions on `/usr/local/bin/nvidia-module-loader`, which no longer exists (replaced by cachyos-drm-awaiter, commit 3215497). mkarchiso only warns.
- `livecd-talk.service` and `livecd-alsa-unmuter.service` call `/usr/local/bin/livecd-sound`, which is not in airootfs. Only `usr/local/share/livecd-sound/asound.conf.in` exists, so these work only if a package provides the script (UNVERIFIED).
- `removeun` (run by Calamares `shellprocess-before.conf:43-46`) removes installer and live tooling from the target and removes `linux-cachyos-lts-nvidia-open nvidia-utils egl-wayland` when `chwd --is_nvidia_card` finds no NVIDIA card.
- The ISO ships `linux-cachyos{,-lts}{,-nvidia-open,-zfs}`, `nvidia-utils`, `chwd`, `linux-firmware` + `linux-firmware-marvell`, `sof-firmware` and `mesa` (`packages_desktop.x86_64`). Most of our Phase 3 package set is absent: there is no LibreOffice, CUPS, or `linux-firmware-*` beyond marvell.
- `airootfs/etc/localtime` → `/usr/share/zoneinfo/UTC` and `locale.conf` is `LANG=C.UTF-8`: these are the live defaults to override for Rarotonga / en_NZ.
- On Windows checkouts the 28 git symlinks under `archiso/airootfs` (mode 120000) become plain text files. **Build only from a Linux checkout or container.**
