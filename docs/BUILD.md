# Building kiriOS

ISO builds need Arch Linux with root (through sudo). On this project's Windows 11 PC we use
**WSL2** with a dedicated Arch distro called `kirios-build`. A future CI would use an
`archlinux:base-devel` container. Both are prepared by the same script,
`scripts/setup-builder.sh`.

**Arch repos only (2026-12-08).** The builder, the package chroot and the ISO use only
Arch Linux's own repositories. kiriOS never uses CachyOS packages or repos
(docs/CACHYOS-POLICY.md). The build scripts stop if `/etc/pacman.conf` lists
`[cachyos]` or `[kiri]`.

**Git is in use since 2026-12-10** (local commits with the owner's OK; never push unless
the owner says so). The 2026-12-08 "no git" choice is history. The ISO starts from
archiso's `releng` profile, which ships inside the Arch package `archiso`; the version
we build against is pinned in `iso-upstream.conf` (not a git subtree). GitHub is needed
for Phase 8 automation (CI, upstream-sync PRs, `[kiri]` hosted on GitHub Releases).

## 1. One-time setup on Windows (WSL2)

1. **Virtualization must be on in the PC firmware.** On this PC (i5-12400,
   Gigabyte H610M) it already is. Checked 2026-12-08: Windows' virtualization-based
   security is running, which needs VT-x. Task Manager and `Win32_Processor`
   report "Virtualization: disabled" whenever Windows' own hypervisor is running,
   so don't trust that field. On another PC, enable *Intel Virtualization
   Technology* (VT-x) or *SVM Mode* in the BIOS. VT-d is a different setting
   and isn't needed.
2. Open **PowerShell as Administrator** in the project folder and run:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\windows\setup-wsl.ps1
   ```

   The first run installs WSL and asks for a reboot. Run it again after the
   reboot. It then:
   - installs Arch Linux as the WSL distro `kirios-build`
   - runs `scripts/setup-builder.sh`, which initialises the Arch keyring, installs
     archiso, QEMU, OVMF and devtools, and creates the `builder` user with
     passwordless sudo

Needs: about 20 GB free disk and 8 GB+ RAM. WSL gives Linux half the PC's RAM by default.

### Other hosts
- **Arch PC or VM:** `sudo ./scripts/setup-builder.sh $USER`.
- **Container:** `docker run --privileged -it archlinux:base-devel`, then the same script.

## 2. Where things live

| What | Where | Why |
|---|---|---|
| Our files (scripts, docs, `iso/`, `pkgs/`) | this Windows folder; Linux sees it as `/mnt/c/Users/Jay/Documents/KiriOS` | edit with normal Windows tools; no copying |
| Staging, mkarchiso work dir, package chroot | `~/kirios-work` inside WSL | profiles use symlinks (break on NTFS), and builds are much faster on Linux's own disk |
| Finished ISOs (+ `.sha256`) | `out\` in this Windows folder | easy to find, copy to USB, etc. |
| Test VM disks and UEFI settings | `~/kirios-vm` inside WSL | VM disks on a Windows drive are very slow |

Open a build shell in the project folder:

```powershell
wsl -d kirios-build --cd "C:\Users\Jay\Documents\KiriOS"
```

If you edit `.sh` files on Windows, keep Unix (LF) line endings. Most editors
(VS Code, Notepad) keep whatever the file already has.

## 3. Build the ISO

```bash
./scripts/build-iso.sh --stock   # Phase 1: unmodified archiso releng ISO -> out/stock/
./scripts/build-iso.sh           # Phase 4+: the kiriOS ISO from iso/kiri-desktop/ -> out/kiri/
```

Options: `--work DIR`, `--out DIR`, `--keep` (keep the staging and work dirs for inspection).
A stock build takes about 5 minutes on this PC and gives a 1.3 GB ISO (text console,
no desktop: that's what releng is). The script refuses to run if the installed
`archiso` version differs from `iso-upstream.conf`.

### The kiriOS ISO

The ISO installs our own packages (kiri-meta, the installer, branding) from the
`[kiri]` repo, so build the packages **first**:

```bash
./scripts/build-packages.sh --test-key        # 1. packages -> repo/test/ (see section 5)
KIRI_ISO_FAST=1 ./scripts/build-iso.sh        # 2. quick test ISO from repo/test
./scripts/build-iso.sh --repo repo/release    #    release ISO (xz, smallest) from the release repo
```

- `--repo DIR` is the signed repo to install from. Default: `repo/test`. It must hold
  `kiri.db` + `kiri.db.sig`, `kiri.asc` and `kiri.fpr`, as `build-packages.sh` writes
  them. The script refuses to build if `kiri.asc` does not contain the key in `kiri.fpr`,
  or if `kiri.db` is not validly signed by that key. In that case, rebuild the repo.
  During a key rotation (docs/SIGNING-KEY.md) `kiri.asc` also holds the older key that
  still signs existing packages; every key in `kiri.asc` is trusted for the build, because
  `build-packages.sh` only exports keys it already trusts.
- **The builder's pacman keyring is never changed.** The script copies it to a temporary,
  root-only folder under `/var/tmp/kiri-iso-build.*` and adds and locally signs the
  `[kiri]` key(s) there. The folder is deleted when the script ends, even after an error.
- pacman copies `[kiri]` packages into the builder's shared cache `/var/cache/pacman/pkg`,
  and mkarchiso always uses that cache. `repo/test` and `repo/release` have packages with
  the same file names but different signatures, so before each kiriOS build the script
  deletes cached copies whose bytes differ from the chosen repo (and says so). Arch
  packages in the cache are never touched.
- The profile's `pacman.conf` names the repo as `@KIRI_REPO@`. Only the staged copy is
  changed: it gets `Server = file://<repo dir>`, `GPGDir` (the temporary keyring) and
  `CacheDir`. Before mkarchiso runs, `check_iso_build_conf` (in `scripts/lib/arch-only.sh`)
  checks that copy. It must have the Arch repos plus exactly one more, `[kiri]`. `[kiri]`
  must be **last**, with `SigLevel = Required DatabaseRequired` and `file://` servers only.
  The builder's own `/etc/pacman.conf` must still list Arch repos only.
- pacman reads the repo straight from the Windows folder (`/mnt/c/...`). This was tested
  on 2026-12-08, also with `DownloadUser = alpm`, so the repo is not copied.
- The live system's own `/etc/pacman.conf` comes from the profile's airootfs (online Arch
  plus `[kiri]` through `kiri-mirrorlist`). The build-time file is never copied into the ISO.
- Windows folders can't hold symlinks. The profile lists the symlinks it needs in a file
  called `iso/kiri-desktop/SYMLINKS`, one per line: `<path inside the profile> <target>`.
  `build-iso.sh` creates them in the staged copy.
- `KIRI_ISO_FAST=1` packs the live system with zstd level 19 instead of xz. It builds much
  faster and makes a somewhat bigger ISO. Use it for test builds only, never for releases.
  The profile's `profiledef.sh` makes the choice itself (`if KIRI_ISO_FAST == 1`), and
  `build-iso.sh` passes the variable through sudo to mkarchiso
  (`sudo --preserve-env=SOURCE_DATE_EPOCH,KIRI_ISO_FAST`). A profiledef without that
  switch gets its one-line `airootfs_image_tool_options=(...)` replaced in the staged copy.
- **Offline driver repo (Phase 5).** After the first mkarchiso run, `make_offline_repo`
  adds `kirios/repo` to the ISO: every package `kiri-hwdetect --package-sets` can install
  that the live system lacks, with their `.sig` files, plus an unsigned `kiri-offline`
  database. The build stops if a set would upgrade a package on the live system (the
  Arch repos changed during the build: just run it again), if a kernel module does not
  match the ISO kernel, or if the repo fails its offline-only self-test. mkarchiso is
  then run a second time, which only rewrites the ISO image. Details: docs/PHASE5-DESIGN.md.
- Output: `out/kiri/kirios-<date>-x86_64.iso` and a `.sha256` file. At the end the script
  prints the size and warns if the ISO is over **6 GB**, the target that fits an 8 GB USB
  stick (CLAUDE.md Phase 5). If a release ISO is too big, list what to trim and ask before cutting
  anything.

## 4. Test in a VM

```bash
./scripts/test-vm.sh out/stock/<file>.iso --uefi
./scripts/test-vm.sh out/stock/<file>.iso --bios
./scripts/test-vm.sh <iso> --uefi --disk 40G             # try an install
./scripts/test-vm.sh <iso> --uefi --disk 40G --offline   # Phase 5 offline install
./scripts/test-offline-repo.sh <iso> [--keep]           # Phase 5: NVIDIA driver sets offline (fake PCI IDs, DKMS)
```

Without a window (what Claude and a future CI use): boot, take timed screenshots
through the QEMU monitor, then stop:

```bash
./scripts/smoke-vm.sh out/stock/<file>.iso --uefi --at "15 75"   # PNGs in ~/kirios-vm/shots
```

The window opens through WSLg. KVM needs VT-x enabled (step 1); without it QEMU
falls back to very slow emulation. `--headless` puts the serial console on
the terminal.

### Phase 6: update and power-cut tests

Two scripts test the updater (`kiri-update`) on installed kiriOS disks. They run on the
builder as `builder`; files live in `~/kirios-vm/p6/`. The Phase 5 disks
`~/kirios-vm/disk-*.qcow2` are only copied, never changed. Full details:
docs/test-results/phase6/ENVIRONMENT.md; the test list and results:
docs/test-results/phase6/k-tests.md; the maintainer routine: docs/UPDATES-MAINTAINERS.md §5.

`scripts/test-update-vm.sh` is the VM harness:

```bash
./scripts/test-update-vm.sh prepare [uefi|bios|all]        # base images from the Phase 5 disks (done once)
./scripts/test-update-vm.sh serve start|stop|status         # update sources on the builder's loopback:
                                                            #   pacoloco :9129 (Arch Linux Archive D0/D1),
                                                            #   darkhttpd :8090 serving repo/test as [kiri]
./scripts/test-update-vm.sh prepare-aged [uefi|bios|all] [--force]   # aged bases: Arch at D0 + test [kiri]
./scripts/test-update-vm.sh prepare-aged all --update-kiri  # after rebuilding kiri-update (no VMs running)
./scripts/test-update-vm.sh boot NAME [--offline] [--keep]  # fresh overlay of the base named by NAME's prefix
./scripts/test-update-vm.sh boot NAME --tablet             # + USB tablet and a QMP socket (run/NAME/qmp.sock) for
                                                            #   absolute clicks (QMP input-send-event) in GUI tests
./scripts/test-update-vm.sh wait-boot NAME 300              # waits for KIRI-BOOT-OK on the serial log
./scripts/test-update-vm.sh exec NAME [--timeout S] -- CMD  # runs CMD as root in the guest (guest agent)
./scripts/test-update-vm.sh kill NAME                       # kill -9 = a power cut
./scripts/test-update-vm.sh mon NAME 'screendump /tmp/a.ppm'
./scripts/test-update-vm.sh status | clean NAME
```

- VM names start with the base: `aged-uefi-*`, `aged-bios-*`, `uefi-*`, `bios-*`. `--keep`
  boots the same overlay again after a kill. `--offline` boots with no network card.
- The archive dates are `KIRI_P6_D0` (default `2026/11/14`) and `KIRI_P6_D1` (default
  `2026/12/08`). After changing them: `serve stop`, `serve start`, `prepare-aged --force`.
- Guest commands that contain `$` go in a file, passed as `exec NAME -- "$(cat file)"` from a
  script on the builder. Never type them inline through `wsl.exe`: the builder's shell
  expands them.

`scripts/test-update-k.sh` runs the power-cut K-tests (one function per test):

```bash
./scripts/test-update-k.sh list
./scripts/test-update-k.sh --fw uefi K0          # alone: baseline install, measures T for K11
./scripts/test-update-k.sh --fw uefi K1          # alone: checks bytes in the shared server logs
./scripts/test-update-k.sh --fw uefi K3 K6 K10 K12
./scripts/test-update-k.sh --fw bios K3 K5 K8 K10
KIRI_K_SLOT=1 KIRI_K11_FULL=1 ./scripts/test-update-k.sh --fw uefi K11
```

At most two VMs at once (11 GB RAM). Evidence goes to `docs/test-results/phase6/logs/k/`
(`KIRI_K_OUT` changes it). Leave no VM running at the end (`test-update-vm.sh status`).

### Phase 7: the Welcome window in a real Plasma session

The same harness (`test-update-vm.sh`) runs the Welcome window tests. Boot a fresh overlay of an
aged base with `--tablet`, click through the window with QMP absolute clicks, take screendumps
with `mon NAME 'screendump …'`, and check the results as root with `exec`. How the Phase 7
walkthrough was driven and what it checked: docs/test-results/phase7/gui-plasma.md; the evidence
index is docs/test-results/phase7/README.md.

The live ISO check (the Welcome window must not open by itself in the live session):

```bash
KIRI_VM_DIR=~/kirios-vm/p7-iso ./scripts/smoke-vm.sh out/kiri/<file>.iso --uefi     --shots ~/kirios-vm/p7-iso/shots --at "6 35 90 150 240 330"
```

Use a separate `KIRI_VM_DIR` so the Phase 5 disks and UEFI variables are not touched.

## 5. Build the `[kiri]` packages

```bash
./scripts/build-packages.sh --test-key   # throwaway key -> repo/test/
./scripts/test-repo.sh                   # end-to-end test on a fresh Arch root
./scripts/test-build-guards.sh           # checks that the build refuses mistakes
./scripts/test-meta.sh [--keep] [--no-nvidia]  # Phase 3: pacman -S kiri-meta on a fresh Arch
                                         # Plasma root (pacstrap base plasma-meta), 61 checks:
                                         # no PackageKit, branding, defaults, printing, drives,
                                         # Flatpak, firewall, services, hwdetect, removal undoes
                                         # edits, NVIDIA 580xx DKMS builds for linux-lts.
                                         # First run downloads several GB; root ~15 GB.
```

One package at a time (it needs an existing repo): `./scripts/build-packages.sh --test-key
--only kiri-update`.

### Phase 6 packages

| Package | What it is | Tests |
|---|---|---|
| `kiri-update` | The updater: PyQt6 window and tray, root helper, systemd units, polkit rules, GRUB recovery snippet (`/etc/grub.d/09_kiri_recovery`) | `check()` runs `tests/run-tests.sh` (unit tests plus the offscreen GUI tests; needs `python-pyqt6`, which is in `checkdepends`). By hand: `bash pkgs/kiri-update/tests/run-tests.sh` (the builder has no PyQt6, so the GUI tests are skipped there; set `KIRI_REQUIRE_GUI_TESTS=1` to make that an error). PNGs of every page: set `KIRI_GUI_PNG_DIR` |
| `kiri-update-policy` | The maintainers' Arch news decisions: `kiri-news-reviewed=`, holds, `remedies.json`. Bump it at least weekly: docs/UPDATES-MAINTAINERS.md | none (the rules are tested in kiri-update) |
| `kiri-cache-server` | The optional office update cache (pacoloco config, firewalld zone, Avahi service), preinstalled and switched off | `check()` runs `tests/run-tests.sh` |

`kiri-meta` depends on all three. The gettext template is `pkgs/kiri-update/po/kiri-update.pot`;
regenerate it with `pkgs/kiri-update/po/update-pot.sh` after changing GUI texts.

See `docs/REPO.md` and `docs/SIGNING-KEY.md`.

### Phase 7 packages

| Package | What it is | Tests |
|---|---|---|
| `kiri-welcome` | The "Welcome to kiriOS" window (PyQt6): first sign-in steps, printers, apps from Flathub with sizes, video calls, shared folders, Windows drives, graphics driver, country picker, update tools, admin buttons. No root code of its own | `check()` runs `tests/run-tests.sh` with `KIRI_REQUIRE_GUI_TESTS=1` and `KIRI_WELCOME_REQUIRE_SYSTEM=1` (125 tests: pure, static allow-list and kiri-update contract, offscreen GUI). By hand: `bash pkgs/kiri-welcome/tests/run-tests.sh`; PNGs of every page: set `KIRI_WELCOME_SHOTS=DIR` |
| `kiri-hwdetect` (-4) | Adds the metered guard (`--install` exits 11 on a metered or unknown connection unless `--install --allow-metered`); `kiri-hwdetect-gui` forwards to `kiri-welcome --page=graphics` | `tests/run-tests.sh` in `check()` |
| `kiri-desktop-defaults` (-4), `kiri-pacific-defaults` (-2), `kiri-branding` (-4) | `LastSeenVersion` and `ntfs_drivers`; the picker locales; the offline HTML user guide | no `check()`; kiri-branding's `build()` checks the guide anchors, and kiri-welcome's tests check the picker locales |

- kiri-welcome has `kiri-pacific-defaults` as a checkdepend: `build-packages.sh` installs it into
  the build chroot, and a test checks that its install script generates every picker locale.
- The gettext template is `pkgs/kiri-welcome/po/kiri-welcome.pot`. Regenerate it with
  `bash pkgs/kiri-welcome/po/update-pot.sh` after changing any text; a test fails if it is stale.
  Translations: native speakers only (`po/README`), Cook Islands Māori is `rar`.
- **The user guide is packaged twice.** `pkgs/kiri-branding/user-guide.md` is a copy of
  `docs/USER-GUIDE.md` (makepkg only sees the package folder). After editing the guide, copy it,
  update its sha256 in the PKGBUILD, bump `pkgrel` and rebuild kiri-branding, or the Help page
  shows the old guide. `build()` checks that the anchors the window links to exist.

## 6. Moving to a newer archiso

`iso-upstream.conf` pins one archiso version. To move forward:

1. `sudo pacman -Syu archiso` on the builder.
2. Read `/usr/share/doc/archiso/CHANGELOG.rst` for the new version.
3. Diff `/usr/share/archiso/configs/releng` against our `iso/kiri-desktop/` and carry
   over what applies (Phase 8 automates this as a pull request).
4. Set `ARCHISO_VERSION` in `iso-upstream.conf`, then build and boot-test again.
