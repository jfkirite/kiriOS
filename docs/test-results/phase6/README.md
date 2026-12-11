# Phase 6 test results: low-data, power-safe updates (2026-12-09)

Index of the evidence for Phase 6 (`kiri-update`). Design and verification results:
docs/PHASE6-DESIGN.md ("Verification results", "GUI results", "Second review fixes"). How to
run the tests: docs/BUILD.md §4 "Phase 6" and docs/UPDATES-MAINTAINERS.md §5.

Packages under test, all signed with the throwaway **test** key (never publish): kiri-update
2026.12.09-11 (K-test regression, most VM tests), **2026.12.09-12** (the four VM-test fixes) and
**2026.12.09-14** (the eight GUI fixes from the Plasma run), then **2026.12.09-15** (review fixes, review-15.md; the current build in `repo/test` and on the Phase 6 ISO). Other packages: kiri-update-policy 2026.12.09-1, then -2; kiri-cache-server 2026.12.09-2; kiri-meta
2026.12.08-7; kiri-calamares-config 2026.12.08-5, then -6; kiri-hwdetect 2026.12.08-3.

| File | What it holds |
|---|---|
| [ENVIRONMENT.md](ENVIRONMENT.md) | The test setup: Arch Linux Archive dates D0/D1, the update sources (`test-update-vm.sh serve`), how the aged UEFI and BIOS bases were made, the baseline plan (385 packages, 2.15 GB), known quirks, how to run the K-tests |
| [k-tests.md](k-tests.md) | The power-cut K-tests (design §12): results per test and firmware, the 9 kiri-update bugs they found and fixed, Finding A (owner decision: document only), the independent re-run and its discrepancies D1–D8, and the harness changes made afterwards |
| `logs/k/` | Raw K-test evidence: `TEST-fw.log` (every check line), `TEST-fw/serial.log*` (serial console of every boot), `results.tsv`, `T-uefi`. Sub-folders: `independent-rerun/` (second agent, kiri-update -9), `harness-v2-check/` (quick K2a check of the tightened harness), `superseded/` (runs made before a fix), `results-pre-fix.tsv` |
| `gui/` | 102 PNGs: 51 window pages and page variants, rendered offscreen by `tests/test_gui.py`, as `en-*.png` (English) and `pseudo-*.png` (fake locale with markers, macrons and three plural forms, to catch untranslated text) |
| [iso.md](iso.md) | The final Phase 6 ISO (`out/kiri/kirios-2026.12.09-x86_64.iso`, xz, 4,282,449,920 bytes, SHA-256 `8ac9a158…1ebde7`, rebuilt with kiri-calamares-config -7; the first build with -6 was `4a355288…2add`). It has kiri-update -15, kiri-update-policy -2, kiri-cache-server -2, kiri-branding -2 and kiri-calamares-config -7. `plymouth.splash=kirios` is on all 9 boot entries. test-offline-repo.sh: 29/29 PASS. In UEFI QEMU it reaches the kiriOS live desktop |
| `iso/`, `logs/iso/` | Screenshots of that boot (`uefi-<s>s.png`), the build log and the offline-repo test logs |
| [gui-plasma.md](gui-plasma.md) | The window and tray in a real Plasma 6 session (polkit dialogs, tray, notifications, session restore, restart, power cut → Repair from the GUI): all checks PASS; 8 GUI bugs found and fixed in kiri-update -13/-14 |
| `gui-plasma/` | 60 PNGs of that run (`00`–`45` first pass on -12, `50`–`62` re-checks on -13/-14) |
| [review-15.md](review-15.md) | The completeness-review fixes in kiri-update **-15** (Plymouth theme, same-day news gap, USB notification, texts, restart countdown, "Software Update" hidden), with Plasma screenshots in `review-15/` and the K0 re-run in `logs/k/regression-15/` |
| [vm-tests.md](vm-tests.md) | The other VM tests of design §12: 14 PASS (metered both ways, metered without the GUI, security boundary, pkexec fuzzing, size accuracy, disk, download stop/resume, connection change, news, remedy, DKMS failure, USB on FAT32 offline + tampered sticks, LAN cache stop/rogue, cache-server firewall zone), 4 NOT RUN with reasons (15–18); test 19 (real Plasma GUI) is covered by gui-plasma.md. The 4 kiri-update bugs they found are fixed in -12 |
| `logs/vm/` | Raw VM-test evidence (`<test>.log`, `<test>/serial.log`, screenshots, server-log extracts) and `harness/` (the test scripts, TEST ONLY) |

## Summary

- **Unit tests:** kiri-update 317 in -14 (289 in -11, 308 in -12 with the VM-test fixes, then 9 more
  for the GUI fixes; GUI tests offscreen), run in `check()`; kiri-cache-server 31.
- **K-tests:** K0–K12 passed on UEFI and K3, K5, K8, K10, K11 on BIOS, on kiri-update -7 to -9.
  K12 as the design states it is met only for cuts before pacman or after the kernel hooks;
  for cuts in between, GRUB first shows "file not found" for the normal entry, then the safety
  copy boots (Finding A, documented in docs/USER-GUIDE.md §3.8).
- **K-test regression on -11** (2026-12-09): UEFI K0, K1, K2b, K3, K6, K9c, K10, K12 (both parts),
  K11 ×5 and BIOS K3, K10, K11 ×2: all PASS (k-tests.md, `logs/k/regression-11/`).
- **Real Plasma session** (2026-12-09): see gui-plasma.md; kiri-update **2026.12.09-14** (317
  unit tests) has the 8 GUI fixes; the aged bases were updated to -14.
- **Phase 6 ISO** (2026-12-09, iso.md): a full xz build from `repo/test`, with the review fixes (-15/-6) on the live system. Offline driver repo 29/29 PASS. UEFI boot to the live desktop: PASS.
- **Not covered here:** real power cuts and NVIDIA on real hardware (Phase 9, docs/HARDWARE-TESTED.md).

## After the VM tests (2026-12-09)

- kiri-update **2026.12.09-12** was built officially with `scripts/build-packages.sh --test-key
  --only kiri-update` (clean chroot, the full `check()` incl. the GUI tests) into `repo/test`.
- The aged bases were updated to -12 (`prepare-aged all --update-kiri`). K0 UEFI, K3 UEFI and K3
  BIOS were then run on -12: all PASS (`logs/k/regression-12/`; T = 131 s pacman + hooks, 1 VM).
- The VM-test fixes were tested on the same source from a fixture build before the official
  build (vm-tests.md). Remaining not-run tests and the reasons: vm-tests.md tests 15–18 (19 was done later: gui-plasma.md).

## Offline installs from the final ISO (2026-12-09)
- [install-uefi/install-uefi.md](install-uefi/install-uefi.md): UEFI, PASS (splash, safety copies submenu, updater offline message).
- [install-bios/install-bios.md](install-bios/install-bios.md): BIOS, PASS.
- [install-uefi-bootnext.md](install-uefi-bootnext.md): UEFI install from the rebuilt ISO (kiri-calamares-config -7, `GRUB_DISABLE_BOOTNEXT`). PASS: no "(EFI BootNext)" entries, and "kiriOS safety copies" is line 3 of the GRUB menu. Also a legacy BIOS boot of the live ISO to the desktop: PASS.
