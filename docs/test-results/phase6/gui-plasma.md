# kiri-update GUI in a real Plasma session (2026-12-09)

Until now the window and tray had only been tested offscreen (`tests/test_gui.py`, PNGs in
`gui/`). This run uses the real thing: Plasma 6 on Wayland, the plasmalogin greeter, the KDE
polkit agent, the system tray (StatusNotifierItem), Plasma notifications, session restore and
restart through `org.kde.Shutdown`. PNGs are in [gui-plasma/](gui-plasma/) (60 files).

Result: **every requested check PASSES** on kiri-update 2026.12.09-14. The run found **8 GUI
bugs**. All 8 are fixed, each has a test, and all 8 were checked again in Plasma: 7 in -13 and
the eighth (found during the -13 re-check) in -14.

## Environment and method

- **Machine:** the aged UEFI base (`test-update-vm.sh prepare-aged`, archive date D0, 389
  updates / 2.2 GB to date D1; see [ENVIRONMENT.md](ENVIRONMENT.md)) with a fresh overlay per
  run (`aged-uefi-G1`…`G4`). Update sources: the harness's pacoloco (:9129) and darkhttpd
  (:8090). Packages: kiri-update -12 (first pass), then -13 and -14 (re-checks), all signed with
  the throwaway **test** key. The Phase 5 disks (`~/kirios-vm/disk-*.qcow2`) were not used.
- **Display and input:** `test-update-vm.sh boot … --tablet` (new option) adds a USB tablet and
  a QMP socket. Clicks go through QMP `input-send-event` with absolute coordinates; HMP
  `mouse_move` is relative and its moves add up on a tablet, so it is not usable for this.
  Screenshots come from the QEMU monitor (`screendump FILE -f png`, 1280×800). Keys go through
  HMP `sendkey`. USB sticks are FAT32 image files hot-plugged as `usb-storage` on the xhci bus.
- **Users:** `testu` (in wheel) and `student` (not in wheel). Their passwords are throwaway
  values the harness set inside the VM overlays: `testu` gets `testu` through chpasswd, and
  `student` keeps the `p6-inject.sh` default `student`. They exist only in these disposable
  overlays.
- **Power cut:** the harness kills QEMU (`kill -9`) when `/run/kiri-update/progress.json`
  reports the install stage at ≥ 40 % of the main transaction.

## Checks (first pass on -12; re-checks on -13/-14)

| Check | PNG(s) | Result |
|---|---|---|
| Greeter; "Updates" found from the launcher | `00-login-screen`, `00b-launcher-search-updates` | PASS |
| Never checked: notification asks whether the connection is unlimited; window "not known yet" | `01-never-checked-notification`, `02-ask-connection` | PASS |
| Metered question before a check; Check runs | `03-metered-check`, `04-checking` | PASS |
| Tray notification "Updates available (about 2.2 GB)" after a check, plan page with System/Apps tick boxes and sizes | `05-plan-tray-notification`, `06-tray-tooltip` | PASS (tooltip without size: bug 3) |
| Metered: "Download only" with the size; download progress; downloaded | `07-metered-download`, `08-downloading`, `09-downloaded` | PASS |
| As student: plan → Install → polkit dialog with the plain-English message ("Installing updates changes the programs on this computer. Please enter the administrator password."); Cancel returns calmly | `10-student-plan-downloaded`, `11-confirm-install`, `12-student-polkit-dialog`, `13-student-cancelled` | PASS (page behind the dialog: bug 1) |
| As testu (wheel, no password, owner decision): install progress page with "Do not switch off the computer", safety copy first | `14-tray-at-login`, `15-installing-safety-copy`, `16-installing-progress` | PASS |
| Finished/restart page; restart through Plasma; up to date after restart | `17-finished-restart`, `18-after-restart-uptodate` | PASS |
| Undo list; "What will change?"; Undo (polkit) puts the old versions back; plan offered again | `19-undo-list`, `31-undo-polkit`, `32-what-will-change`, `33-undo-put-back`, `34-after-undo-plan-again` | PASS |
| Settings; office cache switch (polkit) saved; find a faster mirror (metered warning) | `20-settings`, `21-office-cache`, `22-office-cache-polkit`, `23-office-cache-saved`, `24-mirrors-metered` | PASS (Back: bug 7) |
| USB pages: no stick; stick auto-mounted; stick without updates; export (choose, copying, done); import (choose, polkit, done) | `25-usb-import-nostick` … `30-usb-export-done`, `35-usb-import-choose` … `38-usb-import-done` | PASS (bugs 2 and 6) |
| Power cut mid-install → boots the safety copy → tray + "did not finish" page → Repair from the GUI → repaired → Finish → finished | `45-at-power-cut`, `39-tray-safe-boot`, `40-safe-boot-page`, `42-repaired-two-tray-icons`, `43-finish-goes-to-plan`, `44-finished-after-repair` | PASS (two tray icons: bug 5) |
| **Re-check -13:** notification sender "Updates" | `50-fixed-notification-sender-updates` | PASS |
| **Re-check -13:** tray tooltip has the size | `51-fixed-tray-tooltip-with-size` | PASS |
| **Re-check -13:** student install: "Waiting for permission to install…", no warning behind the dialog | `52-fixed-waiting-for-permission` | PASS |
| **Re-check -13:** "Look again" names a stick without updates (KIRIBLANK) | `53-fixed-look-again-names-stick` | PASS |
| **Re-check -13:** USB import as student: page greyed with "Please wait…" while it runs | `54-fixed-admin-please-wait` | PASS |
| **Re-check -13:** Back from mirrors goes to Settings | `55-fixed-back-to-settings` | PASS |
| **Re-check -13:** power cut at package 173/388 → safety copy → Repair (wheel, no password) → repaired, **one** tray icon and one GUI process after session restore → Finish → finished | `56-recheck-safety-copy-notification`, `57-recheck-safe-boot-page`, `58-fixed-repaired-one-tray-icon`, `59-recheck-finished-after-repair` | PASS (found bug 8) |
| **Re-check -14:** wheel install shows the safety copy step, then "Installing 13 of 388 updates" with the warning; finished; Restart now reboots into the new kernel (6.18.67-1-lts) | `60-fixed14-wheel-install-safety-copy`, `61-fixed14-wheel-install-progress`, `62-fixed14-finished` | PASS |

## Bugs found and fixed

| # | Bug (seen in Plasma) | Fix | Test |
|---|---|---|---|
| 1 | While the student's password dialog was still open, the install page already said "Do not switch off the computer" and showed progress, though nothing had started. The repair page had the same problem. | `Window.waiting_for_permission()`; the installing and restoring pages show "Waiting for permission to install…" / "Waiting for permission…" with a busy bar and no warning until the unit runs (uiwindow.py, -13) | `test_install_waits_for_the_password_before_warning`, `test_repair_waits_for_the_password_before_warning` |
| 2 | pkexec admin actions (USB import, office cache, settings, undo) gave no sign that anything was happening: up to a minute of an unchanged page (`37-usb-import-no-feedback`) | `Page.working()` / `done_working()`: the page is greyed with "Please wait…" and a busy bar until the action answers (uiwindow.py, -13) | `test_admin_action_shows_that_it_runs` |
| 3 | Tray tooltip said only "Updates are ready" with no size (the size was only in the notification) | The tooltip is title + message (uitray.py, -13) | tray test extended (tooltip has "MB") |
| 4 | Notifications were sent by "kiri-update" | `setApplicationDisplayName(_("Updates"))` (uimain.py, -13) | — (Plasma only; `50-…`) |
| 5 | Two tray icons after a restart when the window had been left open: session restore and autostart started two processes at once, and the QLocalServer check is not atomic | Single-instance `flock` on `$XDG_RUNTIME_DIR/kiri-update-<uid>.lock` before the local server; the second process hands its options over and exits (uimain.py, -13) | `TestSingleInstance.test_only_one_process_takes_the_lock` |
| 6 | "Look again" on the USB import page said nothing when a stick **without** updates was plugged in | Names the sticks: "There are no kiriOS updates on: KIRIBLANK." (uiwindow.py, -13) | `test_look_again_names_sticks_without_updates` |
| 7 | Back on the office-cache and mirror pages went to the plan page, not Settings | Back → Settings (uiwindow.py, -13) | `test_lan_and_mirrors_go_back_to_settings` |
| 8 | **No answer from systemd ever reached the window.** PyQt6's `QDBusPendingCallWatcher` has no `isError()`/`error()` (Qt's C++ class does), so every StartUnit/StopUnit callback raised AttributeError. Effects: a refused or failed StartUnit/StopUnit was never shown, the 90 s "did not answer" clock never started, the logind fallback of "Restart now" never ran, and with bug 1's fix the wheel install showed "Waiting for permission" all the way through (found in the -13 re-check) | `uibackend.reply_error()` reads the answer through `QDBusPendingReply`, and `waiting_for_permission()` is never true once the unit is running, even if the answer is late (uibackend.py, uiwindow.py, -14) | `TestDbusReplies` (real PyQt6 watchers: error and success; no `watcher.isError(` left), `test_running_install_warns_even_if_the_answer_is_late` |

Unit tests: 317 in -14 (308 in -12), all run in `check()` of the clean-chroot build
(`scripts/build-packages.sh --test-key --only kiri-update`).

## Observations outside kiri-update (reported, not changed)

- **Plymouth shows the Arch logo** at restart (`41-plymouth-arch-logo-on-restart`). The
  `kirios` theme is installed (`/usr/share/plymouth/themes/kirios`), but the aged test base has
  no `/etc/plymouth/plymouthd.conf` selecting it, so the default (bgrt + firmware logo + Arch
  logo) is used. The installer (kiri-calamares-config) or kiri-branding must set `Theme=kirios`
  and rebuild the initramfs. Check this on an ISO-installed system; it matters for the
  trademark rule.
- **The launcher shows Discover's "See Available Updates" and System Settings' "Software
  Update"** next to our "Updates" (`00b-launcher-search-updates`). Discover is Flatpak-only, so
  they don't install system packages, but they could confuse users. Consider hiding them
  (kiri-desktop-defaults).
- During the keyring step the page says "Installing 1 of 1 update" before the main transaction
  ("Installing 13 of 388" follows). This is correct but can look odd; a keyring-specific line would be clearer.
- "Do not switch off the computer" appears twice during an install: in the progress line and in
  the warning box (`61-…`). This is harmless.
- Plasma session restore reopens the Updates window after a restart if it was left open. This
  is fine: one process (bug 5).
- "Undo" and "Repair" for a wheel user restart the computer right after the click (no
  password, by owner decision), with no extra "restarting now" message. Consider a short
  notice.
- The plan is now 389 packages / 2.2 GB (the ENVIRONMENT.md baseline said 385). The pacoloco
  cache has changed since then; the numbers are not otherwise affected.

## How to repeat

`test-update-vm.sh boot aged-uefi-GN --tablet` (fresh overlay of the aged UEFI base), `wait-boot`, log in on the greeter,
then drive the window with QMP `input-send-event` (abs) and take screenshots with
`mon NAME "screendump F -f png"`. Pre-download through `exec` (`systemctl start
kiri-update-check.service kiri-update-download.service`) to save time. The helper scripts used
here (`gp.sh`, `qmp.py`, `shotkill.sh`, `plug.sh`) were session scratch and are not in the
repo. The harness option is the only harness change.
