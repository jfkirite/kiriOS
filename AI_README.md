# AI_README: kiriOS

kiriOS is an **Arch Linux derivative** (not a fork) for the Cook Islands and the Pacific. **On 2026-12-08 it was rebased from CachyOS to plain Arch**, because CachyOS's policy forbids other distributions from redistributing its packages (`docs/CACHYOS-POLICY.md`). The brief is in `CLAUDE.md`; the current plan is `docs/PLAN.md` (version 2, approved with all decisions D1–D10 on 2026-12-08).

> **2026-12-10 owner decisions:** (1) native **Steam** on the ISO, Arch's official **`[multilib]` is ON** (build + installed `pacman.conf`); (2) **installed systems have NO `[kiri]` repo** and update only from Arch (`core`, `extra`, `multilib`): `[kiri]` is a local build-time repo for the ISO; kiriOS's own packages change only with a newer ISO or a USB package bundle (`pacman -U`); the 580xx NVIDIA driver is frozen at the ISO version; (3) **Arch news never holds updates**: the Updates page only shows the latest headline. PLAN.md "Decisions of 2026-12-10".

## Sister project: Kiri Taxi (linked 2026-12-13)
- `C:\Users\Jay\Documents\Taxi Meter`: the owner's taxi service (Kiri Driver, Kiri Services passenger app on web + Android, website, admin; Cloudflare backend). It has its own `AI_README.md`, `HANDOFF.md` and rules (ask before every live publish, never touch the owner's phone without checks). Shared: the kiri brand kit (source here, see "kiri brand" below). Claude Code opens both folders (`.claude/settings.json` `additionalDirectories` in each project). Before changing anything there, read its `AI_README.md`, and record the change in that project's docs, not here.

## Guardrails (read before changing anything)
- **Never use CachyOS packages, repos or files.** Arch `core`/`extra`/`multilib` only; `[kiri]` (ISO build only) listed **last**. The builder's own /etc/pacman.conf has no multilib: `build-packages.sh` uses a staged copy (`stage_multilib_conf` in scripts/lib/arch-only.sh). The builder, chroot and ISO profile are checked by `scripts/lib/arch-only.sh` (all build scripts stop on a non-Arch repo).
- **Never rebuild or re-host Arch packages.** `[kiri]` holds `kiri-*` packages plus a few upstream programs Arch lacks (Calamares, free printer drivers, NVIDIA 580xx), built by us from official sources in `pkgs/aur/`.
- **No terminal for users.** Every feature needs a GUI path. Users get extra apps from **Flathub via Discover (Flatpak-only, no PackageKit)**; never ship an AUR helper or AUR access in the GUI.
- **Drives auto-mount and Flatpak apps can see them** (`kiri-desktop-defaults`, PLAN §6). Kernel: `linux-lts`.
- **Verify package names** with `pacman -Si <pkg>` on the builder (Arch-only since 2026-12-08).
- Logo: the vaka from the shared **kiri brand** (`docs/branding/kiri-brand/`, 2026-12-10; see "kiri brand" below). Never use the Arch logo or "Arch" in our branding; plain-text "based on Arch Linux" is allowed.
- Phases 1 and 2 are redone on Arch and tested (PLAN §11, `docs/test-results/phase1-arch`, `phase2-arch`). Phase 3 (all packages) is done and tested (`docs/test-results/phase3-arch`). Phase 4 (ISO + Calamares installer) is done and approved (`docs/PHASE4-DESIGN.md`, `docs/test-results/phase4/`). Phase 5 (offline install, incl. the offline NVIDIA driver repo on the ISO) is done and approved (`docs/PHASE5-DESIGN.md`, `docs/test-results/phase5/`). Phase 6 (updates) is done and approved (`docs/PHASE6-DESIGN.md`, `docs/test-results/phase6/README.md`). **Phase 7 (the Welcome window, `kiri-welcome`) is implemented and tested in VMs, awaiting the owner's OK** (`docs/PHASE7-DESIGN.md`, `docs/test-results/phase7/README.md`). Old CachyOS outputs are kept in `out/old-cachyos/` and `repo/old-cachyos-test/`, for the record only.

## Environment facts
- **No git, by the user's choice (2026-12-08).** The project is a plain folder. Don't `git init` or suggest git workflows unless the user asks; revisit at Phase 8.
- The dev host is Windows 11 with Git Bash. Builds run in the **WSL2 distro `kirios-build`** (Arch) straight from the Windows folder (`/mnt/c/Users/Jay/Documents/KiriOS`); work files go to `~/kirios-work` and VM disks to `~/kirios-vm` on the Linux side. See `docs/BUILD.md`.
- The ISO profile is copied to `~/kirios-work/stage` and built there (`build-iso.sh` refuses a work dir on a Windows drive). The archiso version is pinned in `iso-upstream.conf`. Keep `.sh` files LF.

## Commands
- One-time setup: `scripts\windows\setup-wsl.ps1` (admin) or `sudo scripts/setup-builder.sh <user>` on Arch.
- Build: `./scripts/build-iso.sh --stock` (unmodified archiso releng, Phase 1) or `./scripts/build-iso.sh` (kiriOS profile `iso/kiri-desktop/`, Phase 4+).
- Test: `./scripts/test-vm.sh <iso> --uefi|--bios [--disk 40G] [--offline]` (window), or `./scripts/smoke-vm.sh <iso> --uefi|--bios` (headless screenshots).
- From Windows/Git Bash: `MSYS_NO_PATHCONV=1 wsl.exe -d kirios-build -u builder --cd /mnt/c/Users/Jay/Documents/KiriOS -- bash ./scripts/<script>`. Run long builds in the background.

## [kiri] repo (Phase 2)
- Build: `./scripts/build-packages.sh --test-key` (throwaway key, `repo/test/`) or `./scripts/build-packages.sh` (release key from `kiri-repo.conf`; it doesn't exist yet; the first release also needs `--first-release`). Tests: `./scripts/test-repo.sh` (19 checks, fresh Arch root), `./scripts/test-build-guards.sh` (42 checks) and `./scripts/test-meta.sh` (61 checks: `pacman -S kiri-meta` on a fresh Arch Plasma root). Rules: docs/REPO.md (no downgrades, no `replaces=`, provides/conflicts on Arch packages only via `pkgs/upstream-overlap.allow` (per pkgname), folder = pkgbase, split packages only in `pkgs/aur/`, pinned https sources, no -debug packages).
- `repo/<channel>/` is the source of truth. Never rebuild or re-sign a published version: bump `pkgrel`. Key rotation is two-step (docs/SIGNING-KEY.md). Never create the real signing key without the user's OK.
- pacman 7.1 does not embed package signatures in the DB: always publish the `.sig` files.
- **No hosting, ever (2026-12-10):** `[kiri]` is not on installed systems; `kiri-mirrorlist` is no longer installed (kiri-meta -9). `KIRI_REPO_SERVERS` is unused by installed systems.
- `pkgs/aur/<name>` (upstream programs we build) is built with full dependencies; the folder name must equal pkgbase (split packages such as `nvidia-580xx-utils` are allowed there).

## Offline driver repo (Phase 5)
- `build-iso.sh` runs mkarchiso, then `make_offline_repo` (sets from the live system's `kiri-hwdetect --package-sets`, resolved against its local DB; stops on upgrades of installed packages, kernel-module mismatch, missing .sig, or a failed offline-only self-test), copies the repo to `<work>/iso/kirios/repo`, deletes the stamps `iso._build_iso_image` + `build._build_buildmode_iso` and reruns mkarchiso (only xorriso runs again).
- The live `/etc/kiri/offline-repo.conf` points pacman at `/run/archiso/bootmnt/kirios/repo` (Server and CacheDir, so packages are read in place). `kiri-hwdetect-step` deletes it and the kiri-offline sync DB from the target on every exit, and stops itself after 3300 s.
- Test: `./scripts/test-offline-repo.sh <iso>` (no-network namespace, fake PCI IDs, real DKMS build; 29 checks, ~15 min).

## ISO and installer (Phase 4)
- Profile `iso/kiri-desktop/` (releng copy; every change listed in `docs/UPSTREAM-DIFF.md`; symlinks recreated from its `SYMLINKS` file). Build: `KIRI_ISO_FAST=1 ./scripts/build-iso.sh` (test, zstd) or `./scripts/build-iso.sh --repo repo/release` (xz).
- Installer: Calamares from `pkgs/aur/calamares` (one patch: `countryLocaleFallback`, so Rarotonga gets en_NZ) + config `pkgs/kiri-calamares-config` (module order in `settings.conf`; our scripts in `/usr/lib/kiri-calamares/`). Live-only files are in `pkgs/kiri-live-overrides`, removed on the target.
- GRUB 2.16 cannot read a btrfs file that ends in a hole: anything copied into `/boot` from the live system must be written non-sparse (`kiri-cleanup` does this for the kernel).
- VM install tests are driven through the QEMU monitor; mouse clicks don't reach the guest, use keys (Alt+F2 "install kirios", Alt+N, Tab/Space).

## Key docs
- `docs/PLAN.md`: architecture and decisions
- `docs/BUILD.md`: build machine setup and build/test commands
- `docs/REPO.md`: [kiri] rules, layout, hosting options
- `docs/SIGNING-KEY.md`: test key vs release key plan, rotation
- `docs/test-results/`: evidence per phase
- `docs/research/phase0/*.md`: evidence (upstream file paths and line numbers, package versions as of 2026-12-08)

## Updates (Phase 6, implemented and approved 2026-12-09; `docs/PHASE6-DESIGN.md`)
- **How it works:** ask first, size shown; automatic checks only on connections known to be unlimited (NM or the user's saved answer per connection UUID; root enforces it, not only the GUI). check → download (into a private staging dbpath `$S`; the real sync DBs change only inside install) → install: preflight (battery: AC or > 50 %, disk, news gate) → snapper `pre` snapshot → `/boot/grub/kiri-recovery.cfg` ("kiriOS safety copy (from before the update)", default after 10 s) → keyrings first, then a full `-Su` under an inhibitor → finish (checks incl. `pacman -Dk`, DKMS, then the recovery file is removed). After a cut the safety copy boots by itself; "Repair and restart" swaps it in atomically (`exch`), then "Finish the update" needs no download. Arch news holds system updates until `kiri-update-policy` (signed, `[kiri]` only) says it was reviewed. Flatpak apps are a separate "Apps" tick box. Users: `docs/USER-GUIDE.md` §3; maintainers (policy bumps, remedies, K-tests): `docs/UPDATES-MAINTAINERS.md`.
- **Phase 6 builds (test key, `repo/test`; newer Phase 7 builds are listed below):** kiri-update 2026.12.09-15 (339 unit tests in check(), GUI tests required), kiri-update-policy -2 (`kiri-news-reviewed-at=YYYYMMDD.HHMM`, UTC moment), kiri-cache-server -2, kiri-meta 2026.12.08-7, kiri-calamares-config -6 (installer step `kiri-plymouth` sets the boot splash), kiri-desktop-defaults -3 (kiosk hides "Software Update"), kiri-hwdetect -3. The aged UEFI base carries -15, the aged BIOS base -14. Review fixes: docs/test-results/phase6/review-15.md.
- `kiri-update` (root helper + systemd units + polkit + PyQt6 window/tray `ui*.py`; the GUI reaches root **only** via systemd StartUnit of the units (when polkit needs no password) and `pkexec kiri-update-admin` (settings etc., and `start-install|start-unprotected|start-paid` when a unit needs the password, so the dialog shows our plain-English message), never pacman; one word for snapshots in every text: "safety copy"; strings via gettext domain `kiri-update`, regenerate `po/kiri-update.pot` with `bash pkgs/kiri-update/po/update-pot.sh`, `tests/test_gui.py` fails if it is stale) and `kiri-update-policy` (signed news review date/holds). Power-cut K-tests: `scripts/test-update-k.sh` (see `docs/test-results/phase6/`). K11 needs a T from a K0 run with **one** VM; run K1 alone (its server-log byte check can't tell VMs apart). The other §12 VM tests (metered, polkit/pkexec, size/disk, stop/resume, news, remedy, DKMS, USB on FAT32, LAN cache, cache-server firewall) are in `docs/test-results/phase6/vm-tests.md`, with their harness in `logs/vm/harness/` (TEST ONLY). USB sticks store `:` as `%3A` (FAT/exFAT), and the import copies the files into root-only `$S/usb-pkg/` first. An `overwrite` remedy is only for files no installed package keeps owning. GUI: read D-Bus answers only through `uibackend.reply_error` (PyQt6's QDBusPendingCallWatcher has no `isError()`); one GUI process per user via an flock in `$XDG_RUNTIME_DIR`; real-Plasma GUI test = `test-update-vm.sh boot NAME --tablet` + QMP absolute clicks (`docs/test-results/phase6/gui-plasma.md`).
- `kiri-cache-server`: office update cache = Arch's `pacoloco` + our `/etc/kiri/pacoloco.yaml` (drop-in `-config`), firewalld zone `kiri-office` (port 9129 opened at run time only for the office subnet), Avahi `_kiri-cache._tcp`, NM dispatcher + hourly timer (stop it on metered links), never runs without firewalld. In `kiri-meta` on every PC but **off** (preset); only `kiri-update-admin cache-server on|off UUID` switches it (only that connection is in the zone; UUID stored in `/var/lib/kiri-cache-server/connection`; every step checked and undone on failure). Data-use estimate: `/var/lib/kiri-cache-server/usage.json`.

## Welcome app (Phase 7, implemented and approved 2026-12-09; `docs/PHASE7-DESIGN.md`)
- `pkgs/kiri-welcome` (PyQt6, gettext domain `kiri-welcome`, `po/` ready for Cook Islands Maori `rar`; never machine-translate). **No root code of its own:** root work only through polkit-checked services (flatpak-system-helper, timedated, localed, UDisks2, `pkexec kiri-hwdetect --install [--allow-metered]`, kiri-update-admin `set-connection-cost`). Every program it starts is an absolute path in `launch.py`'s allow-list, from an argv list (a static test enforces this). It imports `kiri_update` (net, apps, uitext, power, download) and a contract test fails if kiri-update changes those.
- Opens once per user at the first sign-in (`/etc/xdg/autostart`, `X-KDE-autostart-condition=kiri-welcomerc:General:ShowOnStartup:true`; closing writes `false` unless the tick box is ticked). Never in the live session (`home/live/.config/kiri-welcomerc` + `/run/archiso` check). KDE's own tour is off (`LastSeenVersion` in `/etc/xdg/plasma-welcomerc`).
- **Locale rule (country picker):** never change `LANG`. Set the `LC_*` format variables, and leave out values equal to `LANG`: systemd-localed drops them, and Plasma pins each user's `LANG` at the first sign-in. "Use French for everything" = `LC_MESSAGES=fr_FR.UTF-8`.
- Windows drives: udisks `ntfs_drivers=ntfs,ntfs3` (ntfs-3g first, so a Fast-Startup drive opens read-only); the window offers read-only for any NTFS mount error and never forces or repairs.
- Tests: `bash pkgs/kiri-welcome/tests/run-tests.sh` (131). Regenerate the .pot with `bash pkgs/kiri-welcome/po/update-pot.sh` after changing any text (a test fails if it is stale).
- **The user guide has a packaged copy:** `pkgs/kiri-branding/user-guide.md` = `docs/USER-GUIDE.md`, rendered to `/usr/share/doc/kirios/user-guide.html` (the Help page). After editing the guide: copy it, update the sha256, bump kiri-branding's pkgrel and rebuild. Keep the `<!-- id: … -->` anchors the window links to.
- Under KWin/Wayland a window that is already open cannot raise itself on request; both kiri-update and kiri-welcome use `bring_forward()` (hide+show) when a second launch hands over a page. Single-instance sockets live in `$XDG_RUNTIME_DIR`.
- Current builds (test key, `repo/test`): kiri-welcome 2026.12.09-5 (depends on `hwdata`), kiri-update -18 (USB pages: removable drives only, `usb.removable()`), kiri-hwdetect -4, kiri-desktop-defaults -4, kiri-pacific-defaults -2, kiri-branding -4, kiri-meta -8. Phase 7 ISO (final): `out/kiri/kirios-2026.12.09-x86_64.iso`, SHA-256 `1ec5a07e…1ce51d` (earlier Phase 7 build in `out/phase7-first/`, the Phase 6 ISO in `out/phase6/`).
- Evidence: `docs/test-results/phase7/README.md` (index), `gui-plasma.md` (real Plasma walkthrough, 23/23 PASS, test harness as in Phase 6), `install-offline.md` (offline install of the final ISO, first sign-in, 19/19 PASS), `iso.md` (incl. the BIOS live boot).

## CI and release (Phases 8-9, written 2026-12-09, not yet run on GitHub)
- `.github/workflows/`: packages.yml, iso.yml (draft releases only), upstream-sync.yml (PRs only, never merges).
  All run `scripts/ci/in-container.sh <packages|iso|sync|upstream>` in a privileged `archlinux:latest` container.
- Secrets: `KIRI_SIGNING_KEY_B64` (signing SUBKEY only) and `KIRI_SIGNING_PASSPHRASE`. No real key exists yet.
- `[kiri]` is hosted as assets of the GitHub release tagged `repo`.
- Release steps: docs/RELEASE.md. Real-hardware checklist: docs/HARDWARE-TESTED.md.

## Games and Arch-only updates (2026-12-10)
- ISO packages: `steam lib32-mesa lib32-vulkan-radeon lib32-vulkan-intel gamemode lib32-gamemode` (steam pulls `steam-devices`).
- kiri-hwdetect -5: `lib32-nvidia-utils` / `lib32-nvidia-580xx-utils` in the NVIDIA sets, chosen only when the target pacman.conf has `[multilib]` (`multilib_ok`, test override `KIRI_PACMAN_CONF`). New `pkgs/aur/lib32-nvidia-580xx-utils` (same NVIDIA .run; unpacked in `prepare()` so the chroot needs no lib32 deps). `--only` for pkgs/aur needs `aur/NAME`.
- kiri-update -19: `news.gate()` never holds (returns `latest` headline; plan page shows "Arch Linux news: ..." + link); no remedies; LAN CacheServer for core/extra/multilib (no kiri); USB export/import carry the DBs of the repos in /etc/pacman.conf (`usb.db_names()`; kiri.db/sig only if `[kiri]` is configured). kiri-cache-server -3: pacoloco serves `archlinux` only.
- `out/usb-update/` was deleted on 2026-12-10 (owner: no longer needed).

## Real-PC fixes (2026-12-10, Intel H610 PC; PLAN decision log)
- **Builder clock:** Windows/WSL run **10 h ahead of real UTC** (checked against archlinux.org's Date header), so BuildDates are in the future. kiri-update's clock rule now allows 2 days (`preflight.CLOCK_SLACK`); fix the Windows clock/time zone when convenient.
- **Button labels:** every QPushButton/QCheckBox/QRadioButton/QAction label in kiri-update and kiri-welcome must be wrapped in `uitext.mn()` (escapes `&`); a static AST test and a rendered-page test enforce it.
- **Weather:** kiri-branding ships `look-and-feel/org.kirios.desktop/contents/layouts/org.kde.plasma.desktop-layout.js` (Plasma's default panel + weather widget, provider `bbcukmet`, placeInfo `Rarotonga, Cook Islands|1899402`). No provider's search finds Cook Islands places (Plasma 6.8.4).
- **Plymouth:** theme `kirios` = two-step, throbber frames `throbber-0001..0048.png` rendered from `plymouth-vaka.svg` (vaka rocking on waves; plymouth loops them every 2 s). Installed systems get `quiet splash` from Calamares; the live boot has no splash unless `splash` is added at the GRUB menu.
- **GPU settings apps:** kiri-hwdetect OPTIONAL tools `nvidia-settings` (nvidia-open) and `lact` (+ `systemctl enable lactd.service`, any AMD GPU); `--package-sets` has 5 lines now. kiri-welcome's graphics page shows "Open <tool>" via `gtk-launch` (`launch.GPU_TOOLS`).
- ISO 2026-12-10 (rebuilt after the real-PC fixes): `out/kiri/kirios-2026.12.10-x86_64.iso`, 4,644,902,912 bytes, SHA-256 `2c69671eâ€¦7816fda` (test key only; never publish). Builds in it: kiri-update -20, kiri-welcome -6, kiri-hwdetect -6, kiri-branding -7.

## Installer slideshow (2026-12-10)
- `pkgs/kiri-calamares-config/show.qml`: 10 pages, each `KiriSlide { heading; points: [qsTr(...)]; c1/c2 (gradient); accent; art: Component {...} }` (pictures drawn in a 100x100 box with Rectangles and `Pth` SVG paths, QtQuick.Shapes from qt6-declarative). Waves + the vaka run off ONE 50 ms timer (`presentation.tick`), only while `activatedInCalamares`. Keep body text white on dark gradients (WCAG AA); long text auto-shrinks above the vaka. Inline-component properties must not be named like Item's FINAL ones (`top`, `bottom`, ...).
- Never write "AltGr" for users: say "the right Alt key (next to the space bar)" (USER-GUIDE §2.12).
- Render check: `docs/test-results/slides/README.md` (offscreen `qml` + `runner.qml`; needs qt6-declarative on the builder, installed 2026-12-10).

## kiri brand (2026-12-10; PLAN decision log "kiri shared brand 2026-12-10")
- **Kiri Taxi uses this kit too:** a read-only subset is copied to `Taxi Meter/docs/brand/` (and from there into its web and Android apps). After changing a file here that Kiri Taxi copies, run its check from the Taxi Meter folder: `tools\node\node.exe tools\brand\check-brand-sync.mjs --fix`, then follow that project's docs.
- Source of truth: `docs/branding/kiri-brand/` (README, palette.json, tokens.css, SVGs with outlined text, OFL fonts). kiriOS = coral sail `#F2784B`; sand `#F6EFE3` hull/wordmark on night `#0A0C12`; lagoon `#3CC8C4` = live/progress; buttons on coral use night text.
- Size rule: small mark < 48 px, standard 48-127 px, detailed vaka 128 px+; icons sit on a night tile. All kiriOS artwork SVGs (icons, wallpapers, Plymouth, Calamares banner, syslinux splash) are GENERATED by `python3 docs/branding/kiri-brand/tools/kirios-art.py .` (builder, repo root): edit the generator, not the SVGs; then `updpkgsums` and bump pkgrel.
- UI text stays Noto Sans; Plus Jakarta Sans only as outlines in artwork; JetBrains Mono for versions (`ttf-jetbrains-mono` on the ISO).
- Qt apps: `brand.py` (identical copy in kiri-welcome and kiri-update): `brand.apply(window)`, `brand.header()`, `brand.primary(button)`, `brand.live(frame)`, `brand.mono(label)`; the header lockup PNG comes from kiri-branding (`/usr/share/kiri-branding/kirios-lockup-96.png`, env `KIRI_LOCKUP_PNG` for tests/previews).
- Login/lock screen wallpaper: `/usr/lib/plasmalogin/plasmalogin.conf.d/50-kiri-branding.conf` and `/etc/xdg/kscreenlockerrc` (kiri-branding). Previews: `docs/test-results/rebrand/`.
