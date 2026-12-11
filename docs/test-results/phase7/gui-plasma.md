# Phase 7: kiri-welcome in a real Plasma session

Date: 2026-12-09. Tester: Claude Code. Only a test key was used, and nothing was published.
Screenshots: `docs/test-results/phase7/gui-plasma/NN-*.png` (77 PNGs, 1280×800).

## Environment

- **QEMU VM `aged-uefi-W1`**
  - A fresh overlay on the Phase 6 base `aged-uefi`. The base itself was not modified.
  - Inside the overlay only, the system was brought up to date with Arch + the test `[kiri]` repo.
  - Software: Plasma 6.8.4 on Wayland (plasmalogin autologin) and linux-lts 6.18.67.
  - A USB tablet for absolute clicks, QMP/HMP for input and screendumps, and qemu-guest-agent for checks.
  - kiri-welcome was **2026.12.09-2** at the start, then **-3** and **-4** for the re-checks. kiri-update was **-16**, then **-17**.
- **Second disk:** a 1 GB raw disk with an NTFS partition `WINDATA`. It is "hibernated" (`hiberfil.sys` with a `HIBR` header), so it looks like a Windows drive after Fast Startup.
- **Users:**
  - `mere`: wheel, new in the overlay, password `mere`.
  - `testu`: wheel, from Phase 6.
  - `student`: not wheel, from Phase 6.
- **Live ISO:**
  - `~/kirios-p7iso/out/kiri/kirios-2026.12.09-x86_64.iso`: a zstd test build (`KIRI_ISO_FAST=1`), 4,442,722,304 bytes, SHA-256 `85fb0019…8f9cbd`.
  - It was built outside `out/` so the Phase 6 ISO stays. It contains kiri-welcome -2 and kiri-update -16.
  - It was booted UEFI with networking.
- **Network:** QEMU user networking. "Metered" was set through NetworkManager (`connection.metered yes`). Downloads were measured with the guest NIC's `rx_bytes`.

## Results

| # | Check | Result | Screens |
|---|---|---|---|
| 1 | First sign-in (mere): the window opens once by itself (`kiri-welcome --autostart`), no KDE welcome tour | PASS | 01 |
| 2 | Kia orana → step 2 country confirm → Change → country page | PASS | 02, 03 |
| 3 | Change to **Samoa**: preview UTC+13, summary, polkit "set the system timezone" (wheel), done; timezone `Pacific/Apia`, locale unchanged, one password prompt only | PASS | 04–07 |
| 4 | Step 3 "Is this connection unlimited?" (cost unknown, focus on "I'm not sure"); "Unlimited data" saved | PASS | 08 |
| 5 | Ready checklist (graphics ✓, printing ✓, safety copies ✓, updates "not checked yet"); Finish writes `ShowOnStartup=false` | PASS | 09, 10 |
| 6 | Back to **Cook Islands**: Cancel at the password → "Nothing was changed", timezone unchanged (found Bug B); with the password → `Pacific/Rarotonga` | PASS (Bug B fixed) | 11–13, 68 |
| 7 | **Second sign-in**: no window (`ShowOnStartup=false`, no process) | PASS | 50 |
| 8 | Opened from the launcher ("welcome" → Welcome to kiriOS) | PASS | 51, 52 |
| 9 | Tick "Show this window when I sign in" → sign in again → the window opens; untick → not shown | PASS | 53, 54 |
| 10 | Printer button → print settings (`kcmshell6 kcm_printer_manager`); "My printer isn't found" → Epson help + link | PASS | 14–16 |
| 11 | Shared folder: a bad address (`-oProxyCommand=x`) is refused; `//office-pc/documents` → Dolphin `smb://office-pc/documents` (login dialog); recent list | PASS | 17–20 |
| 12 | Updates page: office cache → `kiri-update --page=lan`; mirror → mirrors page; USB import/export pages | PASS (Bug A fixed) | 21–27, 65, 66 |
| 13 | Video calls page; "Open Zoom in Firefox" → `firefox -- https://app.zoom.us/wc` | PASS | 28, 29 |
| 14 | **Metered** connection: Install… → size check (~1.0 MB), the warning "This connection may cost money", default "Wait for a free connection", sizes shown; Wait → 0 bytes downloaded | PASS | 30–33 |
| 15 | Install one app end to end (Portal for Teams, unmetered): confirm "up to 1.1 GB", progress, Done, then Installed/Open. **Real download 564 MB** (rx 41.55→605.58 MB) against "up to 1.1 GB" shown | PASS | 34–37 |
| 16 | Graphics page on the VM GPU (virtio 1af4:1050): built-in drivers, "right driver in use" | PASS | 38 |
| 17 | NTFS hibernated disk: Plasma automounted it read-only at sign-in, the page says "Open, read-only". After unmounting: "Not open" → Open → "Windows is still holding this drive… opened read-only"; a write is refused (read-only file system); "Open the folder" → Dolphin | PASS | 39–42 |
| 18 | Verified-only admin switch: "Show all apps" → polkit (wheel) → subset `-`, app list refreshed (~54 MB), Zoom listed; "Show only verified apps" → `flathub verified` again | PASS (Bug C fixed) | 43–49 |
| 19 | **student** (not wheel): first sign-in autostart, country change → polkit admin dialog → Cancel → nothing changed (`Pacific/Rarotonga`, locale same) | PASS | 55–59 |
| 20 | student: app install → polkit "install software" for an admin → Cancel → "Nothing was installed" (`flatpak` repo size unchanged); found Bug D (text) | PASS (Bug D fixed) | 60–62, 69, 70 |
| 21 | student: verified switch → polkit "configure software repositories" → Cancel → "Nothing was changed", still `flathub verified` | PASS | 63, 64 |
| 22 | student with an admin's password (mere via "Switch…"): ZapZap installs; real download 474 MB against "up to 1.1 GB (less if you already have other apps)" | PASS | 71, 72 |
| 23 | **Live ISO**: no window at live sign-in; from the launcher the window shows the "You are trying kiriOS" banner with "Install kiriOS"; app Install… buttons are greyed out ("To add apps, install kiriOS first."); admin buttons "Not available while you are trying kiriOS"; the country page says "Install kiriOS first"; the graphics page only checks (no install button); no sign-in tick box | PASS | 73–77 |

No admin-only change happened without a password in any of the student checks (19–21). The timezone, locale, Flatpak remotes and installed apps were checked after each Cancel.

## Bugs found and fixed

| Bug | What happened | Fix | Test |
|---|---|---|---|
| **A** (kiri-update and kiri-welcome) | With kiri-update already open behind the welcome window, "Find a faster download server" switched kiri-update's page, but the window stayed behind. Only its taskbar entry flashed (23, 24). KWin on Wayland does not let an already-mapped window raise itself when another program asks. | New `bring_forward(win)` in both `uimain.py`: a window that is visible but not active is hidden and shown again (re-mapped, so KWin activates it), then `raise_()`/`activateWindow()`. kiri-update -17 uses it when another instance hands over a page. kiri-welcome -3 does the same for a second launch. Re-checked in Plasma: kiri-update comes forward (65, 66), and so does the welcome window (67). | `pkgs/kiri-update/tests/test_gui.py` `TestSingleInstance.test_bring_forward_remaps_a_window_left_behind`; `pkgs/kiri-welcome/tests/test_pure.py` `TestRootAndOverride.test_bring_forward_remaps_a_window_left_behind` |
| **B** (kiri-welcome) | Country change refused at the password, then Back: the picker showed the **system's** country (Samoa) instead of the one the user had just chosen. | `country_apply`'s failure result carries `back_data` (code, zone, option), and the result page's Back uses it. Re-checked: Back after Cancel shows Tonga, as chosen (68). | `tests/test_gui.py` `TestCountry.test_refused` now clicks Back and expects the chosen country |
| **C** (kiri-welcome) | The Zoom card said "! Not checked by Flathub." and then the note "Not checked by Flathub. Downloads the program from zoom.us." (47). | The note in `apps.json` is now "Downloads the program from zoom.us."; `po/kiri-welcome.pot` was regenerated. | the existing `test_texts` .pot check; the Zoom card test still checks the warning line |
| **D** (kiri-welcome) | A standard user's install showed "Downloading ZapZap (WhatsApp)… less than 1 MB of up to 1.1 GB" behind polkit's password dialog (61). Flathub's small index is fetched before the password. | For a non-wheel user the installing page says "Waiting for the administrator password…" until 1 MB has arrived (`WAIT_UNTIL_BYTES`), then shows the download text. Wheel users are unchanged. The first try (-3, waiting until the first byte) was not enough in Plasma; -4 with the 1 MB rule shows the right text (69), then the download (71). | `tests/test_gui.py` `TestApps.test_standard_user_waits_for_the_password` |

Packages rebuilt with the test key in the clean chroot: **kiri-update 2026.12.09-17** and **kiri-welcome 2026.12.09-4**. Unit tests: kiri-welcome 125 OK, kiri-update 341 OK. Both were installed into the VM with pacman (snapper pre/post snapshots ran), and the checks above were redone.

## Observations (not fixed, for the owner)

1. **kiri-update USB pages list an internal NTFS disk as a USB stick** (from Phase 6). Plasma automounts the internal `WINDATA` disk under `/run/media/mere` (UDisks HintSystem=true, not removable). kiri-update's import/export pages offer it as a USB stick (27). Proposal: kiri-update should only offer removable drives (`Drive.Removable` / `ConnectionBus=usb`). This needs a Phase 6 package change, so the owner should decide. **Fixed in kiri-update 2026.12.09-18** (unit tests. On the offline install of the final ISO, install-offline.md check 15, the import page listed only the removable installation medium. No second internal disk was attached there, so the internal automounted NTFS case is **still to re-check in Plasma**): the window and `usb-import` now accept only drives with the kernel's removable flag, a USB connection, or an SD card (read from `/proc/self/mountinfo` and `/sys`; the SATA hotplug flag is no longer used).
2. **The download counter can run ahead of the network.** During installs the page said "738 MB of up to 1.1 GB" (35) and "749 MB" after a few seconds (71), while the NIC had received less. Flatpak's bytes include parts that are already on disk or deduplicated. The final real downloads (564 MB, 474 MB) were always below the "up to" size shown, so the promise holds.
3. **The graphics device name is technical** for the VM GPU ("Other graphics device (vendor 1af4, model 1050)"). On real hardware kiri-hwdetect names Intel/AMD/NVIDIA. **Fixed in kiri-welcome 2026.12.09-5** (unit tests and offscreen renders `gui/en-1024x600-graphics-vm.png`, `-matrox.png`; **re-checked in Plasma** on the offline install of the final ISO, install-offline.md check 10, and in the BIOS live session, iso.md): "Graphics: virtual machine display" for VM vendors, "Graphics card made by <maker from hwdata's pci.ids> – no extra driver needed" for other makers; the PCI ids are only under "Details for IT support".
4. **polkit picks the first admin (testu or mere).** The student sees "Authenticating as Test User (testu) Switch…". This is Plasma's standard polkit agent. testu was locked for 10 minutes by faillock after wrong tries (from this test). The user can pick another admin with "Switch…".
5. **A second launch puts the welcome window on the home page** at a new position (67), because the hide/show re-maps it. That is expected: a plain second launch asks for no particular page.
6. The live ISO used here contains kiri-welcome -2. The live-session rules (banner, disabled installs, country and admin pages) did not change in -3/-4.

## Clean-up

- Both VMs were powered off or killed: `vmx.sh status` shows nothing running and `pgrep qemu-system` finds nothing.
- The W1 overlay and the live run folder were deleted. The Phase 6 bases and the Phase 5 disks were not touched.
- The test ISO stays in `~/kirios-p7iso/out/` on the builder.
