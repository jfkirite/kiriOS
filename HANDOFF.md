# HANDOFF

## Active AI & Timestamp
Claude Code (Opus 5.5), 2026-12-10 (Pacific/Rarotonga), installer slideshow block. Earlier: real-PC fixes; owner decisions of
2026-12-10 implemented (native Steam + [multilib]; Arch-only updates, no [kiri] on installed systems; news never holds).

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
1. Owner: reinstall the real PC from the new 2026.12.10 ISO (SHA-256 012cc8ae…98210c; watch the new installer slideshow); check: Updates no
   longer says the date is wrong, "Open Date & Time settings" shows the "&", the weather shows Rarotonga,
   the boot splash animates, Firefox about:support shows hardware video decoding, Steam tip in guide 2.10.
2. Owner: an AMD or NVIDIA PC: the graphics settings app (LACT / NVIDIA Settings) opens.
   (Done: test-offline-repo.sh on this ISO 43/43 PASS, incl. nvidia-settings with open, removed with 580xx, LACT + lactd for AMD.)
3. Release path is now ISO-only (docs/RELEASE.md); real signing key still needed before any release.
4. Update ckbcomp to 1.250 when convenient; later Cook Islands Maori translations.

## Recently Modified Files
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
- No git repository yet; the CI files are untested until the owner creates the GitHub repo.
- Not tested on real hardware: power pulls, battery rule, NVIDIA, Windows Fast Startup, printers/scanners.
- Small open points from Phase 7: Esc closes the welcome window; the mirror page offline shows the cost
  note instead of "not connected".

## Resume Note
(2026-12-10, latest) Read AI_README "Real-PC fixes". Next: owner feedback from the real PC on the new ISO. Older note:
Read AI_README.md, then docs/RELEASE.md. If the owner has created the GitHub repo and key, run the packages
workflow and fix the CI scripts until it publishes `[kiri]`; otherwise wait for the owner's Phase 8–9 OK.
