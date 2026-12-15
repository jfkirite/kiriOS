# HANDOFF

## Active AI & Timestamp
Claude Code (Opus 5.5), 2026-12-13 (late), audit Phase 0 (from the Taxi Meter session). Before that, kiriOS artwork redrawn for the wordmark brand (from the Taxi Meter session). Before that 2026-12-13, linked with Kiri Taxi. Before that 2026-12-10 (Pacific/Rarotonga), kiri shared brand block. Earlier the same day: installer
slideshow, real-PC fixes, owner decisions (Steam + [multilib], Arch-only updates, news never holds).

## 2026-12-14 evening: kiri start-up splash (owner "Do 5 to 7"; 7 = release key/ISO/bundle skipped by owner)
- kiri-branding **2026.12.08-12** (built, test key): KSplash `splash.qml` (look-and-feel org.kirios.desktop:
  night + ocean glow, wordmark, teal bar = stage/6, palette colours only, no KDE logo) set by `/etc/xdg/ksplashrc`
  and `lookandfeel-defaults`; KCM preview. Calm: bar jumps when `/run/kiri/calm.qml` exists or Animation speed is
  "Instant". New `kiri-calm-flag` + `kiri-calm-flag.service` (enabled via wants link) write that flag on installed
  PCs too, when Plymouth theme is `kirios-calm` or the cmdline has kiri.calm=1 / accessibility=on.
- Checks: brand gate PASS; test-meta 62/62 (no file conflict for ksplashrc); fast test ISO rebuilt (4.8 GB);
  UEFI VM shows the kiri splash at 35-36 s (`docs/test-results/audit-phase9/iso-smoke-3/uefi-35s.png`), desktop by
  37 s. Previews in `docs/test-results/audit-phase9/splash/`.
- Not tested: calm boot entry in a VM (smoke-vm boots the default entry), installed-PC calm flag, real PC.
  Known: harmless QML "cannot open" log line on non-calm logins (Loader on the missing flag file).
- Still waiting: release key (owner, docs/SIGNING-KEY.md), release ISO, USB bundle; user guide does not mention
  the start-up splash yet.

## 2026-12-14 15:18-16:05 Phase 9 build (owner "now build kiriOS"; Claude Code from the Taxi Meter session)
- Built with the test key (`--only` the 5 bumped packages) into repo/test: kiri-pacific-defaults 2026.12.08-3,
  kiri-branding -11, kiri-calamares-config -13, kiri-update 2026.12.09-23 (check() 353 OK), kiri-welcome -9 (133 OK).
  The fontconfig hook "error" in the chroot (no systemd) is harmless.
- Package tests: test-repo 19/19, test-build-guards 42/42, test-meta 62/62 (downloads from Arch mirrors only).
- Test ISO (`KIRI_ISO_FAST=1`): `out/kiri/kirios-2026.12.14-x86_64.iso`, 4.8 GB (under 6 GB) + `.sha256`.
- Smoke VMs (`KIRI_VM_DIR=~/kirios-vm/p9-iso-{uefi,bios}`, shots at 6/35/90/150/240 s, copied to
  `docs/test-results/audit-phase9/iso-smoke/`): UEFI GRUB lists the new "calm (no motion)" entry; BIOS syslinux
  shows the new wordmark; both reach the live Plasma desktop (wordmark wallpaper, "Install kiriOS" icon with the
  coral "kiri" tile); Welcome does not open in the live session. At 35 s Plasma's own stock splash shows
  ("Plasma 30th Anniversary Edition by KDE"), not a kiri splash: check if a kiri splash is wanted.
- Logs: `docs/test-results/audit-phase9/logs/` (build-packages, test-repo, test-build-guards, test-meta, build-iso,
  smoke-uefi/bios). Not done: real-PC boot, release (xz) ISO with the release key, USB bundle. Never stage the 26 " T".

## 2026-12-14 consistency audit Phase 9 (fix stage, kiriOS + brand kit; Taxi Meter `docs/audit/2026-12-13/`)
- Active AI: Claude Code (Opus 5.5), 2026-12-14, from the Taxi Meter session. **Nothing committed, pushed, built or
  deployed** (no package build, no ISO, no VM). The 42 tracked `__pycache__` files are untracked in the index
  (`git rm --cached`, staged) and ignored (`.gitignore`); everything else is unstaged. Never stage the 26 " T" links.
- Done (owner answers, sittings 1 + 2): K-001/002 (hwdetect tests find the ID lists by themselves; summary shows the
  GTX 970 tree), K-003 (cache-server count line), K-005 (`#B4441E`), K-006/016 (palette `kirios-ui`, `wallpaper`),
  K-007/031 (calm option: GRUB entry `kiri.calm=1`, kiri-calm.service, show.qml still, `kirios-calm` Plymouth theme),
  K-008 (darker patch behind the wordmark on slides 02/08/10), K-010/027 (CI: brand-gate.yml, no iso.yml cron, no
  packages.yml push), K-011, K-013 (grey lines), K-017, K-018 (`kirios-wordmark-96.png`), K-022/K-020 (PLAN rows),
  K-023 (gate compares splash.png), K-024/025 (test-repo.sh), K-026, K-028 (kiri-update LINGUAS + msgfmt), K-030
  (no mi_NZ, "Māori keyboard (macrons)"). Kit: one-word titles, legacy files in `archive/`, sail tokens gone,
  `--kiri-accent`, taxi/driver on-light `#866700` / `#B04F0E`. New: `scripts/make-usb-bundle.sh` +
  `scripts/test-usb-bundle.sh` (USB update bundle for installed PCs, docs/RELEASE.md step 4).
- pkgrels bumped (sha256sums updated, NOT built): kiri-branding -11, kiri-calamares-config -13, kiri-welcome -9,
  kiri-update -23, kiri-pacific-defaults -3.
- Tests run 2026-12-14 (builder, no downloads): kiri-welcome 133 OK, kiri-update 353 OK, kiri-hwdetect 63/0 (standalone,
  lists from repo/test), kiri-cache-server 31/0, test-brand-gate.sh PASS (exit 0), test-usb-bundle.sh 16/0; slides
  rendered (`docs/test-results/audit-phase9/slides/`, calm: two grabs 1 s apart identical); Sunset and BIOS splash
  before/after in `docs/test-results/audit-phase9/`.
- Next (owner OK each): look at the Sunset before/after; commit (with `scripts/test-brand-gate.sh`, the new scripts
  and `archive/`); `./scripts/build-packages.sh --test-key` for the 5 bumped packages, then test-repo.sh,
  test-build-guards.sh, test-meta.sh (downloads; test-meta now expects no mi_NZ and the kirios-calm theme), ISO,
  smoke VM (Welcome/Update header screenshots), then a release bundle with make-usb-bundle.sh.
- Not done: K-004 (needs a download OK; rerun already passed 19/19), K-009/012/014/015 kept by the owner, K-019 and
  K-029 wait for translations, K-021 optional (Noto Sans for Plymouth not checked on the ISO). BIOS syslinux has no
  calm entry (8 menu rows full): the speech entry is calm there, or Tab + `kiri.calm=1` (user guide §1.2).

## 2026-12-13 consistency audit Phase 1 kiriOS artwork (latest; Taxi Meter `docs/audit/2026-12-13/01-kirios.md`)
- All 7 suites pass (702 checks, 0 failed), incl. test-repo.sh 19/19 (the Phase 0 failure K-004 was not a bug),
  test-build-guards.sh and test-meta.sh (owner OK'd the downloads). kirios-art.py and gen-wordmark.py rerun clean;
  the two brand.py are identical.
- New gate `scripts/test-brand-gate.sh` (grep gate + colour lint + identical brand.py) exits 1 on purpose until the
  Phase 9 fixes: leftover name kirios-lockup-96.png (K-018), brand.py UI colours and wallpaper stops not in
  palette.json (K-006, K-016), CORAL_SHADE #B9472A should be #B4441E (K-005). Not in CI yet.
- 23 findings (8 minor, 15 note), none blocking. Owner questions (decisions.md): sea waves in slideshow/wallpapers,
  coral "OS" contrast 2.2-2.5:1 on slides 02/08/10, thin coral lines, "Wayfinding Night", Welcome icon = kiriOS icon.
- iso.yml monthly cron will fail from 2027-01-01 (no `repo` release any more, K-027); fix in Phase 9 with owner OK.
- Art approval recorded in docs/PLAN.md decision log. No package or ISO rebuild.

## 2026-12-13 consistency audit Phase 0 (plan in Taxi Meter `docs/CONSISTENCY-AUDIT-PLAN.md`)
- Artwork redraw is COMMITTED (`c1e8d61`); only the 26 ` T` symlink typechanges stay unstaged (never commit them).
- Results: Taxi Meter `docs/audit/2026-12-13/00-baseline.md` (kiriOS rows K-001..K-004). kiri-welcome 133 OK,
  kiri-update 353 OK, kiri-hwdetect 63/0 only with KIRI_HWDETECT_DATA from the built package (K-001: fails standalone).
  repo/test holds exactly the 15 PKGBUILD versions.
- `scripts/test-repo.sh` was run WITHOUT the owner's download OK and failed mid-download (pacman "failed to retrieve
  some files", K-004). `test-build-guards.sh` and `test-meta.sh` were not run: they download too. Owner OK first.
- Docs fixed (uncommitted): AI_README (passenger app "kiri", git in use), docs/BUILD.md (git in use), docs/PLAN.md
  (decision row: product names one word everywhere), kit README (one word everywhere; vaka sections labelled
  "Legacy (vaka)"; colour table without wave/sail; orange/green rows).
- Next for kiriOS: audit Phase 1 (art contact sheet, owner questions: sea waves, coral "OS" contrast on slides,
  looping Plymouth bar), with the download OK for the builder tests; ISO rebuild + real-PC boot later (owner OK).

## 2026-12-13 kiriOS artwork redrawn for "Wordmark only" (PLAN decision log row "Wordmark only")
- `docs/branding/kiri-brand/tools/kirios-art.py` rewritten: builds everything from the kit's `wordmark-paths.json` +
  `icon-kirios.svg`/`icon-small-kirios.svg`. No vaka or k left in any package (grep: only legacy kit files/docs).
- Icons: coral tile, "kiri" in night (small tile < 48 px, standard 48 px+; no "detailed" any more) for kirios,
  org.kirios.Welcome, org.kirios.Update (lagoon badge, "kiri" smaller/raised). About logo = kirios-tile-standard.svg.
  Header PNG for kiri-welcome/kiri-update = the kiriOS wordmark (sand + coral). New kirios-wordmark-light.svg;
  kirios-icon-mono.svg = wordmark in night. Removed: kirios-vaka/-mark-small/-icon-on-dark/-tile-detailed,
  plymouth-vaka.svg, *-detailed.svg.
- Wallpapers: scenes kept; the default (also login + lock screen) has the wordmark, the other five none;
  "Sunset Vaka" -> "Sunset" (dir kiriOS-Sunset; sun reflection added in place of the boat).
- Plymouth: throbber = wordmark above a straight rounded bar, teal fills from the left then empties from the left
  (72 frames from plymouth-frame.svg); two-step's own bar off in every mode (also the update modes).
- Calamares: sidebar = wordmark in the fixed 80x80 box, banner = wordmark on night, show.qml: vaka removed (sea kept),
  wordmark top right (generated block between `// @kiri-wordmark-begin/end`). syslinux splash.svg/png: wordmark.
- Built (test key, repo/test, check() passed): kiri-branding 2026.12.08-10, kiri-calamares-config 2026.12.08-12
  (-11 was built before a QML fill-rule fix; superseded), kiri-welcome 2026.12.09-8 (133 tests OK),
  kiri-update 2026.12.09-22 (353 tests OK). Package tests after the build: test-repo.sh 19/19, test-build-guards.sh
  42/42, test-meta.sh 61/61 PASS (logs in docs/test-results/rebrand-wordmark/logs/).
- Previews (looked at): docs/test-results/rebrand-wordmark/ (README lists them; render-previews.sh, render-slides.sh).
- ISO NOT rebuilt. Not committed.

## 2026-12-13 kiri brand "Wordmark only" (kit only, no package or ISO change)
- Same day the owner dropped the k and the wave: logo = "kiri" + product word in its colour (kiriOS: "OS" in coral #F2784B), passenger app plain black. Kit: tools/gen-wordmark.py, wordmark-*, icon-*, README top section. k-* and vaka = legacy.
- kiriOS artwork: DONE (block above). Not committed.

## 2026-12-13 kiri brand "Sail on the line" adopted (superseded the same day)
- Owner adopted the round paddle k sailing on a wave line (kiri = master brand; PLAN decision log 2026-12-13;
  AI_README "kiri brand"). New kit files docs/branding/kiri-brand/k-*.svg from tools/gen-k.py, previews from
  tools/preview-k.sh (both run on the builder; sheet preview/sheet-k-family.png). Kit README top section rewritten;
  vaka files kept as legacy. Kiri Taxi has copied the kit and redesigned its apps + website (local only).
- NOT done here: kiriOS artwork still shows the vaka. Next: redraw kirios-art.py for the k (icons, wallpapers,
  Plymouth, Calamares, welcome/update headers), updpkgsums + pkgrel bumps, rebuild, check, then the ISO.
- Not committed.

## 2026-12-13 linked with Kiri Taxi ( docs + settings only, no package or ISO change)
- Sister project `C:\Users\Jay\Documents\Taxi Meter`: AI_README "Sister project: Kiri Taxi"; `.claude/settings.json`
  (`additionalDirectories`) here and there so Claude Code opens both folders.
- Kiri Taxi copies part of docs/branding/kiri-brand/; after changing it, run Taxi Meter's
  `tools/brand/check-brand-sync.mjs --fix` (AI_README "kiri brand"). First check 2026-12-13: all match.
- Owner: **don't put the Kiri Taxi apps into kiriOS yet.**
- Not committed in this repo (the owner commits here when ready).

## 2026-12-10 kiri shared brand block ( PLAN.md decision log "kiri shared brand 2026-12-10", AI_README "kiri brand")
- Brand kit: docs/branding/kiri-brand/ (one vaka for kiriOS + Kiri Taxi; kiriOS coral sail, sand on night).
  All kiriOS artwork SVGs are generated by docs/branding/kiri-brand/tools/kirios-art.py (edit it, not the SVGs).
- Built (test key, repo/test, check() passed): kiri-branding 2026.12.08-9 (icons small/standard/detailed on a
  night tile, About logo, six new wallpapers, Plymouth night + ocean glow + rocking detailed vaka + teal dots,
  night/coral password field, login screen + lock screen use the kiriOS wallpaper, lockup PNG for the apps),
  kiri-calamares-config 2026.12.08-9 (night sidebar, sand text, coral current page; detailed vaka; welcome banner;
  slideshow on the brand palette; installed GRUB colours), kiri-update 2026.12.09-21 (353 tests; header,
  coral primary buttons, lagoon progress, new org.kirios.Update icon), kiri-welcome 2026.12.09-7 (133 tests;
  header, coral buttons, lagoon live banner, version in JetBrains Mono).
- ISO profile: syslinux splash + colours, GRUB colours (live), ttf-jetbrains-mono in packages.x86_64
  (docs/UPSTREAM-DIFF.md). ISO NOT rebuilt.
- Previews: docs/test-results/rebrand/ (README lists mocks vs real renders).

## 2026-12-10 installer slideshow block (latest; PLAN.md decision log, AI_README "Installer slideshow")
- show.qml redone: 10 colourful animated pages (gradients, QML-drawn pictures, vaka sailing on waves, fade/slide-in;
  one 20 fps timer), new office/PDF/Steam pages. "AltGr" replaced by "the right Alt key (next to the space bar)";
  it was only user-visible in show.qml (kiri-keyboard comment fixed too). USER-GUIDE §2.12 macrons + GameMode line in §2.10.
- Built (test key, repo/test): kiri-calamares-config 2026.12.08-8, kiri-branding 2026.12.08-8 (guide copy, anchors check passed).
- Renders: docs/test-results/slides/slide-NN-{800x450,1366x768}.png (+ README, runner.qml). Builder now has qt6-declarative.
- ISO: `out/kiri/kirios-2026.12.10-x86_64.iso` (xz, 4,644,902,912 bytes, SHA-256
  `012cc8aef4aefb3b62cd187e75f03c3e4724e40b3b1a4c617fca3e6e5698210c`; replaces the previous 2026.12.10 ISO).
  UEFI live boot reaches the desktop (docs/test-results/slides/live-uefi-150s.png, VM dir ~/kirios-vm/slides-uefi, no VM running).
- Not done: the slideshow was not watched inside a real Calamares install (no install test, by request); software-rendered
  PNGs show hard edges on the rectangle pictures, OpenGL smoothing not checked.

## Current Goal
All nine phases have their code and docs. What is left needs the **owner**: approve Phases 8–9, then the
real-world steps in docs/RELEASE.md "Before the first release" (GitHub repo, real signing key, first CI run)
and the real-hardware checks in docs/HARDWARE-TESTED.md.

## 2026-12-10 real-PC fixes block (latest; PLAN.md decision log, AI_README "Real-PC fixes")
- Built (test key, repo/test, check() passed): kiri-update 2026.12.09-20 (353 tests: clock slack 2 days,
  `uitext.mn()` for all button labels), kiri-welcome 2026.12.09-6 (133 tests; mn(); "Open NVIDIA Settings/LACT"
  on the graphics page), kiri-hwdetect 2026.12.08-6 (60 tests; nvidia-settings with nvidia-open, lact +
  lactd.service for AMD), kiri-branding 2026.12.08-7 (animated Plymouth vaka; default layout with the
  Rarotonga weather widget; guide 2.9/2.10/2.11).
- ISO: `out/kiri/kirios-2026.12.10-x86_64.iso` (xz, 4,644,902,912 bytes, SHA-256
  `2c69671ea3a423c2d13ab81ebcffaeb5098646f125e13b301a554eca17816fda`; replaces the earlier 2026.12.10 ISO).
  Offline driver repo: 21 packages (now with nvidia-settings, lact).
- Tests: UEFI live boot reaches the desktop with the weather widget (23 °C, Rarotonga) and the animated
  splash shows (with `splash plymouth.use-simpledrm` added after the kernel path at GRUB), screenshots in
  docs/test-results/realpc/; test-offline-repo.sh 43/43 PASS (log docs/test-results/realpc/test-offline-repo.log).
  VM dirs ~/kirios-vm/realpc-*; no VM left running. out/usb-update deleted.
- Found: the Windows/WSL clock is 10 h ahead of real UTC (fix Windows time/time zone). Plymouth ignores a
  `splash` placed after `plymouth.splash=kirios` (first-match parsing); only matters on the live boot.
- Not done: install test of the splash on an installed system (long VM test; the installed cmdline has
  `quiet splash` and the kms hook, so it should show); Firefox/VLC VA-API not checked on the real Intel PC.

## 2026-12-10 work block (see PLAN.md "Decisions of 2026-12-10")
- Built (test key, repo/test, check() passed): kiri-update 2026.12.09-19 (344 tests), kiri-hwdetect
  2026.12.08-5 (56 tests), kiri-cache-server 2026.12.09-3 (31), kiri-meta 2026.12.08-9 (no
  kiri-mirrorlist), kiri-branding 2026.12.08-6 (guide 2.10 Games, 3.7 Arch news), new
  lib32-nvidia-580xx-utils 580.196.11-1. The Flathub Games page was NOT built (owner changed plan).
- ISO: `out/kiri/kirios-2026.12.10-x86_64.iso` (xz, 4,640,387,072 bytes, SHA-256
  `4dbadfd5208a2da49a3995cf24f20f515638fa54af3ac93d687be38d4061fb0c`; the 2026.12.09 ISO was replaced).
  Squashfs checked: the versions above + steam 1.0.0.87-3, lib32-mesa/-vulkan-intel/-radeon 26.3.1-3,
  gamemode 1.8.2-3, lib32-gamemode, steam-devices; no kiri-mirrorlist; live/installed pacman.conf repos =
  core, extra, multilib (no [kiri], no 127.0.0.1). Offline driver repo: 19 packages incl. lib32-nvidia-utils
  and lib32-nvidia-580xx-utils. UEFI live boot reaches the desktop (docs/test-results/games/uefi-live-150s.png,
  VM dir ~/kirios-vm/games-uefi, no VM left running); test-offline-repo.sh 32/32 PASS (incl. the new
  32-bit driver checks; log in docs/test-results/games/).
- USB bundle for the owner's existing test PC: out/usb-update/ (README.txt: remove [kiri], enable
  [multilib], pacman -U the bundle, install Steam; nvidia-580/ holds the 32-bit 580xx driver).
- Not done: a full offline install of this ISO in a VM, Steam start-up test (needs network + a GPU),
  BIOS boot; real-hardware NVIDIA 32-bit check. kiri-welcome unchanged (-5).

## What's Done (verified)
- **Phases 1–7 approved by the owner** (Phase 7 on 2026-12-09). Evidence: docs/test-results/phase5, phase6, phase7.
- **Phase 7 final ISO:** `out/kiri/kirios-2026.12.09-x86_64.iso`, 4,282,449,920 bytes,
  SHA-256 `1ec5a07ef854be94a30a021932b148b3c41e90407fd9d16dd13dd4355d1ce51d`. Test key only: never publish.
  Offline UEFI install with first sign-in 19/19 PASS, BIOS live boot PASS (docs/test-results/phase7/).
- **Phase 8 (written, checked locally, NOT run on GitHub):** `.github/workflows/packages.yml`, `iso.yml`,
  `upstream-sync.yml`; `scripts/ci/in-container.sh`, `scripts/sync-upstream.sh`, `scripts/check-upstream.sh`.
  Shell syntax and YAML parse OK. `check-upstream.sh` ran on the builder: everything current except
  **ckbcomp 1.249 → 1.250**. `sync-upstream.sh`: archiso still 92-1, nothing to sync.
- **Phase 9 docs:** new docs/RELEASE.md; docs/HARDWARE-TESTED.md (real power pull, battery, NVIDIA and
  Fast Startup checks; vendor printer drivers = links only); USER-GUIDE chapters 1 (USB stick, check the
  download, install), 2.2 (drives), 2.4 (scanning), 4 (help). The guide copy is in kiri-branding
  **2026.12.08-5** (built with the test key; **not yet in an ISO**).

## Exact Next Steps
00. (wordmark, 2026-12-13) Rebuild the ISO (`KIRI_ISO_FAST=1 ./scripts/build-iso.sh` for a test) and check on boot:
   syslinux/GRUB, live desktop wallpaper, then an install: Calamares sidebar/banner/slideshow, Plymouth wordmark +
   teal bar (live: add `splash plymouth.use-simpledrm` at GRUB), login + lock screen, About page, Welcome/Update
   icons and headers. Owner: review docs/test-results/rebrand-wordmark/.
0. (kiri brand, 2026-12-10) DONE: branded ISO rebuilt (SHA-256 388a3074…bbb9c, not released; GitHub release v2026.12.10 still has the pre-brand ISO 012cc8ae…). UEFI GRUB highlight changed to white/red (light-red rendered as unreadable black on dark red); syslinux, GRUB and live desktop checked in docs/test-results/rebrand/iso-boot/. Still to see on a real install:
   GRUB/syslinux colours, Calamares sidebar/banner/slideshow, then after an install the Plymouth splash + LUKS
   prompt, the login screen and lock screen wallpaper. Owner: review docs/test-results/rebrand/.
1. Owner: reinstall the real PC from the new 2026.12.10 ISO (SHA-256 012cc8ae…98210c; watch the new installer slideshow); check: Updates no
   longer says the date is wrong, "Open Date & Time settings" shows the "&", the weather shows Rarotonga,
   the boot splash animates, Firefox about:support shows hardware video decoding, Steam tip in guide 2.10.
2. Owner: an AMD or NVIDIA PC: the graphics settings app (LACT / NVIDIA Settings) opens.
   (Done: test-offline-repo.sh on this ISO 43/43 PASS, incl. nvidia-settings with open, removed with 580xx, LACT + lactd for AMD.)
3. Release path is now ISO-only (docs/RELEASE.md); real signing key still needed before any release.
4. Update ckbcomp to 1.250 when convenient; later Cook Islands Maori translations.

## Recently Modified Files
- 2026-12-13 (wordmark artwork): docs/branding/kiri-brand/tools/kirios-art.py; pkgs/kiri-branding/{PKGBUILD,
  kirios*.svg (new kirios-wordmark-light.svg; removed vaka/mark-small/icon-on-dark/tile-detailed), plymouth-frame.svg
  (new; plymouth-vaka.svg removed), plymouth-background.svg, kirios.plymouth, kcm-about-distrorc, LICENSE-artwork};
  pkgs/kiri-calamares-config/{PKGBUILD, branding.desc, show.qml, kirios-app-icon.svg, kirios-sidebar.svg (new;
  kirios-vaka.svg removed), kirios-welcome.svg, LICENSE-artwork}; pkgs/kiri-welcome/{PKGBUILD, brand.py,
  org.kirios.Welcome-{small,standard}.svg}; pkgs/kiri-update/{PKGBUILD, brand.py, org.kirios.Update-{small,standard}.svg};
  iso/kiri-desktop/syslinux/splash.{svg,png}; AI_README.md; docs/{PLAN,UPSTREAM-DIFF,PHASE7-DESIGN}.md;
  docs/branding/README.md; docs/test-results/rebrand-wordmark/ (new).
- 2026-12-10 (kiri brand): docs/branding/kiri-brand/ (new, incl. tools/kirios-art.py), docs/branding/README.md;
  pkgs/kiri-branding/* (icons, wallpapers, plymouth*, kcm-about-distrorc, new kscreenlockerrc, plasmalogin-kiri.conf);
  pkgs/kiri-calamares-config/{PKGBUILD,branding.desc,grubcfg.conf,show.qml,*.svg}; pkgs/kiri-welcome/{brand.py (new),
  uiwindow.py,PKGBUILD,icons}; pkgs/kiri-update/{brand.py (new),uiwindow.py,PKGBUILD,*.desktop,icons};
  iso/kiri-desktop/{grub/grub.cfg,syslinux/{archiso_head.cfg,splash.svg,splash.png},packages.x86_64};
  docs/{PLAN,UPSTREAM-DIFF}.md; docs/test-results/rebrand/; AI_README.md.
- 2026-12-10 (real-PC fixes): pkgs/kiri-update/{preflight,uitext,uitray,uiwindow}.py + tests/{test_clock,test_gui}.py;
  pkgs/kiri-welcome/{uitext,uiwindow,graphics,launch,paths}.py + tests + po; pkgs/kiri-hwdetect/{kiri-hwdetect,
  tests/run-tests.sh}; pkgs/kiri-branding/{PKGBUILD, kirios.plymouth, plymouth-vaka.svg (new; plymouth-throbber.svg
  removed), lookandfeel-layout.js (new), user-guide.md}; scripts/test-offline-repo.sh; docs/{USER-GUIDE,PLAN,
  UPSTREAM-DIFF}.md; docs/test-results/realpc/; AI_README.md.
- 2026-12-10: iso/kiri-desktop/{pacman.conf, airootfs/etc/pacman.conf, packages.x86_64};
  pkgs/kiri-update/{news,check,lan,usb,pacmanparse,uitext,uiwindow}.py + tests + po; pkgs/kiri-hwdetect
  (+tests); pkgs/kiri-cache-server; pkgs/kiri-meta; pkgs/kiri-branding (guide); new
  pkgs/aur/lib32-nvidia-580xx-utils; pkgs/upstream-overlap.allow; scripts/{build-packages.sh,
  lib/arch-only.sh, test-offline-repo.sh}; docs/{PLAN,RELEASE,UPDATES-MAINTAINERS,UPSTREAM-DIFF,USER-GUIDE}.md;
  AI_README.md; out/usb-update/.

## Open Blockers / Warnings
- Everything is signed with the **throwaway test key**; nothing is published. Never publish `repo/test` or the current ISO.
- Git repo exists (local commits only, never push without the owner); the CI files are untested on GitHub.
- Not tested on real hardware: power pulls, battery rule, NVIDIA, Windows Fast Startup, printers/scanners.
- Small open points from Phase 7: Esc closes the welcome window; the mirror page offline shows the cost
  note instead of "not connected".

## Resume Note
(2026-12-13, wordmark, latest) Read AI_README "kiri brand"; kiriOS packages carry the wordmark now. Next: rebuild the ISO and check the
branding on boot and install (Exact Next Steps 00); never publish, test key only.
(2026-12-10, kiri brand) Read AI_README "kiri brand"; rebuild the ISO and check the new branding on boot/install (HANDOFF step 0).
(2026-12-10, latest) Read AI_README "Real-PC fixes". Next: owner feedback from the real PC on the new ISO. Older note:
Read AI_README.md, then docs/RELEASE.md. If the owner has created the GitHub repo and key, run the packages
workflow and fix the CI scripts until it publishes `[kiri]`; otherwise wait for the owner's Phase 8–9 OK.
