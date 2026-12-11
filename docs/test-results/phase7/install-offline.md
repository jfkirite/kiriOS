# Phase 7: offline install from the final Phase 7 ISO, then the first sign-in (2026-12-09)

**Result: PASS.** Tester: Claude Code. Only the throwaway test key was used. Nothing was published.

## What was tested

- **ISO:** `out/kiri/kirios-2026.12.09-x86_64.iso`, SHA-256
  `1ec5a07ef854be94a30a021932b148b3c41e90407fd9d16dd13dd4355d1ce51d` (see [iso.md](iso.md)).
  It has kiri-welcome **2026.12.09-5** and kiri-update **2026.12.09-18**, the walkthrough fixes.
- **VM:** a new folder `~/kirios-vm/p7-final-uefi/` on the builder. No other VM folder was used.
  - UEFI (OVMF), 6 GB RAM, 4 CPUs and a new 40 GB disk.
  - **No network card (`-nic none`)** during the install and during every boot of the installed system.
  - The QEMU arguments are the same as `scripts/test-vm.sh --uefi --offline --disk 40G`. Four things were
    added for driving the VM: an xhci USB tablet, a QMP socket (for clicks), the HMP monitor
    (`sendkey`, `screendump`) and a serial log file.
- **Install:** Calamares with Erase disk and btrfs. The defaults were left as they were:
  Pacific/Rarotonga, en_NZ and the US keyboard.
  - A throwaway user, `testu`, was created by the installer with a throwaway password. Automatic
    sign-in was off. The installer puts this user in `wheel`.
  - The install took about 7 minutes and ended with "All done." It then restarted into the
    installed system.
- **Root checks:** these ran in Konsole with `sudo`, and the output went to the serial log:
  [logs/install-offline/c1-root-checks.txt](logs/install-offline/c1-root-checks.txt) and
  [c2-second-signin.txt](logs/install-offline/c2-second-signin.txt).

Screenshots: `install-offline/NN-*.png` (38 PNGs, 1280×800).

## Results

| # | Check | Result | Screens |
|---|---|---|---|
| 1 | Offline install (no network card), with the Rarotonga defaults already chosen: Erase disk, btrfs, "All done." | PASS | 01–06 |
| 2 | **First sign-in** of the installer-created user (`testu`, wheel) with no network: "Welcome to kiriOS" opens **by itself** and was already on screen 10 s after the password. The offline banner says "You are not connected to the internet. Everything here still works except installing apps and drivers." No KDE welcome tour opened | PASS | 07, 08 |
| 3 | Kia orana → Start → "Is this right?" shows Cook Islands, Rarotonga time, 09/12/2026, $1,234.50, A4 | PASS | 09 |
| 4 | Country step: Change → **Samoa** (Apia UTC+13, preview) → "Change the country settings?" → Change it → polkit asks "Authentication is required to set the system timezone" for testu → with the password: "Done. The clock has changed…"; the panel clock moved to 6:41 PM 10/12/2026 | PASS | 10–14 |
| 5 | Step 3, "Is this connection unlimited?", is **skipped** offline: Later went straight to the ready checklist | PASS | 15 |
| 6 | Ready checklist (local checks only): "Graphics: the right graphics driver is in use.", "Printing: … found by themselves.", "Safety copies: before every update…", and "! Updates: not checked yet. Open Updates when you are on an unlimited connection." | PASS | 15 |
| 7 | Finish → home page with the offline banner | PASS | 16 |
| 8 | **Every main-page button** (Alt+1 … Alt+8) was screendumped 1.5 s after the key press, and each page was already complete: Printer or scanner, Get more apps, Video calls, Open a shared folder, A Windows drive won't open ("No Windows drive was found…"), Graphics driver, Country (picker), Updates and downloads. A second screendump 4 s later showed the same page. Nothing hung | PASS | 17–24 |
| 9 | **App install offline:** OnlyOffice Install… → "You are not connected to the internet. Connect to the internet to install this app. Apps come from Flathub on the internet. Nothing was downloaded." with Back | PASS | 25 |
| 10 | **Graphics page (kiri-welcome -5, re-checked in Plasma):** "Graphics: virtual machine display", "Recommended driver: The built-in drivers. Nothing extra is needed.", "✓ Your computer is using the right graphics driver."; the PCI ids (`0000:00:01.0 1af4:1050 other …`, `driver: none`) appear only under "Details for IT support" | PASS (fix confirmed) | 22, 26 |
| 11 | Country page back to **Cook Islands** with the password → `Pacific/Rarotonga`; `/etc/locale.conf` keeps `LANG=en_NZ.UTF-8` | PASS | 27–29, c1 |
| 12 | **Help** → "The guide is on this computer, so it opens without the internet." → "Open the kiriOS guide" → Firefox shows `file:///usr/share/doc/kirios/user-guide.html` offline | PASS | 30, 31 |
| 13 | Shared folder → "Look for shared folders on this network" → Dolphin `smb://` → "No shared folders found" after about 10 s (no hang in the welcome window) | PASS | 32 |
| 14 | Updates page → "Find a faster download server" → kiri-update's page appears, with its button greyed out and the note "kiriOS doesn't know if this connection costs money. This only works on a connection you have marked as unlimited (Settings)." | PASS (see observation 2) | 33 |
| 15 | Updates page → "Update from a USB stick" → kiri-update -18 lists only the kiriOS installation medium (`KIRIOS_202612`, the virtual DVD that Plasma mounted; it has the kernel's removable flag): "There are no kiriOS updates on: KIRIOS_202612." | PASS (see observation 3) | 34 |
| 16 | **No errors from kiri-welcome:** the user journal has no traceback and no kiri-welcome error. The only lines from the window's `python3` processes are a portal registration notice and four Qt "Invalid path data; path truncated." SVG warnings. `systemctl --failed` is empty. The installed packages are kiri-welcome 2026.12.09-5, kiri-update 2026.12.09-18 and hwdata 0.412-1. No network interface except `lo`; NetworkManager says `disconnected` | PASS | 35, c1, c2 |
| 17 | `~/.config/kiri-welcomerc` = `ShowOnStartup=false` after Finish/Close | PASS | c1 |
| 18 | Opened again from KRunner ("welcome to kiri" → Welcome to kiriOS) → home page | PASS | 36 |
| 19 | **Second sign-in** (signed out with `loginctl terminate-user`, then the password again): no window after 15 s or 40 s, no kiri-welcome process (`pgrep`) | PASS | 37, 38, c2 |

## Observations (not bugs)

1. **Esc on the home page closes the window.** On the inner pages Esc goes back to the home page.
   During the run an Esc on the home page closed the window. The typing that followed went to the
   desktop and opened Discover, which showed "Discover is Offline". This is normal dialog behaviour,
   and closing stores `ShowOnStartup=false` as Close does.
2. **kiri-update's mirror page has no offline wording.** With no network at all, it gives the
   cost message ("doesn't know if this connection costs money"), not "not connected". Nothing is
   downloaded and the button is greyed out, so the behaviour is safe. A plainer offline sentence
   would be a small kiri-update (Phase 6) text change for the owner to decide.
3. **The installation medium appears as a USB stick** on kiri-update's import page. It has the
   kernel's removable flag. On a real PC it is the kiriOS USB stick, so this is correct, and the page
   says there are no updates on it. This run had no second internal disk, so it does not re-check
   the walkthrough case (an internal NTFS disk automounted under `/run/media`, gui-plasma.md
   observation 1). That case is covered by kiri-update -18's unit tests only.
4. The Qt "Invalid path data" warnings come from an SVG icon that the window draws. They are
   harmless, and nothing visible is missing.

## Clean-up

- The installed system was shut down with `systemctl poweroff`. QEMU exited and no qemu process was
  left running.
- Disk kept: `~/kirios-vm/p7-final-uefi/disk-uefi.qcow2` (about 6.6 GB). It is a throwaway, and the
  folder can be deleted.
- The Phase 5 disks and the p6 bases were not touched.
- The driver scripts were scratch copies of the Phase 6 ones, with the VM folder changed. They are
  not part of the repo.
