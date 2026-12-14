# Phase 7 design: `kiri-welcome`, the first-boot welcome app

**Status (2026-12-09, evening):** IMPLEMENTED AND TESTED IN VMs, **awaiting the owner's OK**. Built
with the test key into `repo/test`: kiri-welcome 2026.12.09-4, kiri-update -17, kiri-hwdetect -4,
kiri-desktop-defaults -4, kiri-pacific-defaults -2, kiri-branding -4, kiri-meta -8, and on the
Phase 7 ISO (`out/kiri/kirios-2026.12.09-x86_64.iso`). Evidence index:
`docs/test-results/phase7/README.md` (unit tests, offscreen pages, the Plasma walkthrough 23/23
PASS, the ISO checks, and the list of §15 tests not yet run). The design text below was updated
where the review and the tests changed it (§4.1, §5.2, §5.5, §6.3, §7.3, §10.1, §13).
Earlier: the owner answered §17 (top of §17), and the [verify] items were
checked the same day ("Verification results", before §17), which changed §7.3 and §8 slightly and
settled Q1 (ship ntfs-3g first). This document combines three independent drafts (minimal-first, user-first,
risk-first) after two reviews: the risk-first draft is the backbone (principles, risk register,
security tests), with the first-run flow, video-calls page and accessibility rules of the
user-first draft and the scope discipline of the minimal-first draft grafted in.

**Sources:** CLAUDE.md §1 (UX rules), §4 Phase 7, §5 (Pacific defaults and the country picker
idea); docs/PLAN.md §5–§8 and D4/D6/D9/D10; docs/PHASE6-DESIGN.md (§5 metered rules, §6 LAN cache,
§9 polkit); the code in `pkgs/kiri-update`, `pkgs/kiri-hwdetect`, `pkgs/kiri-desktop-defaults`,
`pkgs/kiri-printing`, `pkgs/kiri-pacific-defaults`, `pkgs/kiri-live-overrides`; and the Phase 7
survey of 2026-12-09 (builder `kirios-build`, Arch repos only, `extra.files` of Dec 9; scripts in
`C:/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p7/`).

**[verified]** = checked in the survey on the builder or by reading our code.
**[verified 2026-12-09]** = checked in the verification run of 2026-12-09 (§16 step 1; results in
"Verification results" before §17; logs in `docs/test-results/phase7/logs/`).
**[verify]** = a design assumption that must be tested before code depends on it (the few left are
tests that need a Windows PC, Discover's GUI or the full Plasma walkthrough, §15 D).

---

## 1. Goals and scope

kiri-welcome is a small PyQt6 app (owner-approved toolkit, Q8 of Phase 6) with big plain buttons.
It is the GUI path for the jobs CLAUDE.md Phase 7 lists, and it closes gaps PLAN.md left to it:

| Requirement | Source | Where |
|---|---|---|
| Set up a printer / vendor driver help | CLAUDE Phase 7; PLAN §7 | §5.1 |
| Install Zoom / Teams / WhatsApp / OnlyOffice via Flatpak, with download size, only on request | CLAUDE Phase 7; PLAN §5 | §6 |
| Video calls in the browser | CLAUDE Phase 3 (`kiri-office`); PLAN §5 | §5.2 |
| Connect to a shared folder | CLAUDE Phase 7; PLAN §7 | §5.3 |
| Connect to the office update cache, find a faster mirror | CLAUDE Phase 7 | §5.4 (reuses kiri-update) |
| Windows drive locked by Fast Startup | PLAN §6 | §8 |
| Check my graphics driver | CLAUDE Phase 7; PLAN §8 | §5.5 |
| Country picker (time zone + locale in one click) | CLAUDE §5 | §7 |
| "Show all Flathub apps" (admin) | CLAUDE Phase 7; PLAN D4 | §5.6 |
| English now, gettext ready for Cook Islands Māori | CLAUDE Phase 7 | §12 |

**Scope rules**

1. **Open, don't copy.** If KDE or kiri-update already has a screen for a job, the button opens that
   screen. kiri-welcome only has its own code where nothing exists: the curated app list, the
   shared-folder box, the Windows-drive page, the graphics page, the country picker, the D4 switch
   and the first-run steps.
2. **No new root code in kiri-welcome.** It ships no polkit `.policy`, no `.rules` file and no root
   helper. The only root-side change proposed is a metered guard inside `kiri-hwdetect` (§5.5, Q4).
3. **Target size:** about 1,500–2,000 lines of Python plus data files and tests (the minimal-first
   draft's 1,000–1,300 plus the first-run flow, graphics page and accessibility work).

**Not in this phase:** sharing folders *from* a kiriOS PC (needs `smb.conf` and a firewall change,
Q9); installing vendor printer drivers (Q8); a background "install when on free Wi-Fi" queue (Q13);
a watcher that pops up the Windows-drive page by itself; D6 runtime preinstall (Q14).

---

## 2. Principles

1. **The GUI never runs as root.** `kiri-welcome` refuses to start when `EUID == 0` ("Don't run this
   as root"). Root work goes only through mechanisms that already have their own polkit action:
   flatpak-system-helper, systemd-timedated/localed, UDisks2, `pkexec /usr/bin/kiri-hwdetect
   --install`, and the one no-password kiri-update verb `set-connection-cost`.
2. **Reuse kiri-update; don't duplicate it.** LAN cache, cache server, mirrors, USB updates, undo and
   free space open `kiri-update --page=…` [verified: `OPEN_PAGES`, uiwindow.py:47]. The metered rule
   comes from `kiri_update.net.snapshot()` / `effective_cost()`; Flatpak sizes from
   `kiri_update.apps.summarize()` [verified: apps.py:27]; size wording from `kiri_update.uitext`.
3. **Nothing downloads before the user has seen a size and said yes.** Metered or unknown connections
   get kiri-update's stronger question. Offline, nothing downloads and nothing is queued.
4. **Polkit is the only real control.** Hiding or labelling a button for non-admins is cosmetic.
   Every admin action must still ask polkit if someone calls the backend directly.
5. **No shell strings.** Every child process is started from an argv list (`QProcess` or
   `subprocess`, `shell=False`) with an absolute path from one allow-list table (`launch.py`).
   User text (share addresses) is validated and passed as one argument after `--`.
6. **Every page works offline** and nothing waits on the network without a timeout (D-Bus calls 10 s,
   `kiri-hwdetect --json` 20 s, Flathub size check 60 s with Cancel).
7. **Data, not code, for things that drift upstream.** The app list, country table and printer-brand
   help are root-owned data files in the package. The GUI never accepts an arbitrary Flatpak ID, ref,
   `.flatpakref` or remote.
8. **Plain English, one idea per sentence, no jargon** ("app store", not "Flatpak remote"); units on
   every number; state shown by icon plus word, never colour alone.

---

## 3. Risk register (highest first)

| # | Risk | Impact | Mitigation | Test / owner decision |
|---|---|---|---|---|
| R1 | **NTFS + Windows Fast Startup.** kiriOS mounts NTFS with the kernel `ntfs3` driver (udisks2 2.12 default `ntfs_drivers=ntfs3,ntfs`; linux-lts 6.18 ships ntfs3.ko) [verified]. ntfs3 refuses read-write only when the volume's *dirty* flag is set and has **no hiberfile check** [verified: fs/ntfs3/super.c:1409]. If Fast Startup does not always set the dirty flag, writing to a hibernated volume can corrupt Windows files. | Data loss | §8 never uses `force`, `remove_hiberfile` or `ntfsfix`; offers read-only. **[verified 2026-12-09]: ntfs3 mounts a volume with a hibernated `hiberfil.sys` read-write** through UDisks2, so per Q1 kiri-desktop-defaults ships `ntfs_drivers=ntfs,ntfs3` (ntfs-3g first, it falls back to read-only by itself). | **T-NTFS gates release** of the Windows-drive page. Q1: prefer ntfs-3g (now decided: yes). A real Windows Fast Startup disk is still tested on hardware (§15 F). |
| R2 | **Surprise data use.** A first Flatpak app is often >1 GB (runtimes); `kiri-hwdetect --install` downloads with no size and no metered check [verified]. Discover has no metered gate at all. | Money on prepaid data | §6 size + metered gate on every install; §5.5 graphics page gate plus a root-side guard (Q4). | VM tests D5, D7; Q4 |
| R3 | **A new privileged path becomes an escalation.** | Root compromise | kiri-welcome adds none (§9). | T-SEC-1/2; if Q4 accepted, T-SEC-3 fuzz |
| R4 | **The D4 switch is silent for wheel.** The survey says `remote-modify --subset` needs `org.freedesktop.Flatpak.configure-remote` (auth_admin_keep, not exempted by flatpak's wheel rule). If it maps to `modify-repo`, wheel gets it with no password. | Admin-only control bypassed | §5.6 [verified 2026-12-09: the CLI goes through the helper's `ConfigureRemote` = `configure-remote`, auth_admin_keep; pkcheck says **auth** for wheel and non-wheel; with no agent both are refused and nothing changes]. The pkexec fallback is not needed. | T-SEC-4 done; Q7 |
| R5 | **Two welcome windows at first login.** KDE's tour still runs on installed systems: `/etc/xdg/plasma-welcomerc` sets only `ShowUpdatePage=false` [verified]. | Confusing first minute | §10.2 `LastSeenVersion` in `/etc/xdg/plasma-welcomerc` [verified 2026-12-09: honoured]. | VM D1; Q5 |
| R6 | **Flathub drift.** Renamed (teams_for_linux → "Portal for Teams"), delisted (com.microsoft.Teams, two WhatsApp apps), EOL (Skype), lost verification [verified]. | Dead or unsafe buttons | `apps.json` data file; at runtime a missing/EOL ref shows "Not available right now"; a weekly CI check (§15). | Maintainer acts when CI fails |
| R7 | **Live session.** Installs fill the RAM overlay; the live user has passwordless polkit (`49-kiri-live.rules`), so nothing asks. | Live crash | §11: no autostart in live; install, driver, country and admin actions disabled. | VM D3 |
| R8 | **Power cut during a Flatpak install.** | Half-installed app | ostree deploys atomically; each finished operation (runtime/app) stays installed after a cut and the retry finishes the rest [verified 2026-12-09: cut at 308 MB, 3 of 6 refs already installed, retry 631 MB, total 939 MB ≈ one clean download, so little or nothing was fetched twice; the retry printed one harmless "Cannot create repo on revokefs mountpoint" line and still exited 0]. `/var/lib/flatpak` is not needed to boot. | VM D9 |
| R9 | **Running at the same time as kiri-update.** | Lock failures, confusing errors | `/usr/lib/kiri-update/kiri-update-busy` before every install or driver action (exit 1 prints `locked`, `unfinished` or `reboot-needed`) [verified]. | VM D14 |
| R10 | **Contract drift with kiri-update** (page names, module API). | Dead buttons after an upgrade | Versioned depend; contract test (§14 A9); a missing page falls back to plain `kiri-update`. | Unit test |
| R11 | **The country picker changes the clock for everyone.** | Wrong clock on a shared PC | Stock timedated/localed polkit (auth_admin_keep, also for wheel); a summary screen before applying. | Q6 |
| R12 | **The Māori translation can't be selected.** glibc has no `rar` locale [verified], so `LANG` alone cannot pick a `rar` catalogue. | Translation never shown | gettext `LANGUAGE` priority list (`rar:en_NZ`) [verified 2026-12-09: works; see §12 for how it gets set]. | T-I18N-3; Q17 |
| R13 | **Share address used as an option trick** (`-oProxy…`, `..`). | Unintended program option | Strict parser, `QUrl`, `dolphin --new-window -- URL`. | ~100 fuzz inputs (A2) |
| R14 | **First-login window nags or blocks** (repair pending, Calamares running, non-user session). | Bad first impression | `--autostart` skip checks (§10.1); shown once per user. | VM D1/D2 |

---

## 4. Window, first-run steps and home page

One `QMainWindow` with a `QStackedWidget`, built with the same visual helpers as kiri-update (title,
paragraph, big buttons, links). Everything sits in a scroll area; the window opens at 900×640 or the
screen size if smaller, and is resizable. Keyboard focus starts on the first button (Phase 6 found
the Updates window opened with no focus; don't repeat that).

**One process per user**, kiri-update's pattern: lock plus local socket
`$XDG_RUNTIME_DIR/kiri-welcome-<uid>.lock`. A second start passes `{"page": …}` to the running window
and exits, so the menu, autostart and `kiri-welcome --page=X` from other apps never open two windows.

Command line: `kiri-welcome [--autostart] [--page=home|printers|apps|calls|shares|windows-drive|graphics|country|updates|admin|help]`.

### 4.1 First-run steps (installed system, autostart only; each step has [Skip])

Shown only on the autostarted first window; opening from the menu goes to the home page.

**Step 1, Hello.**
> **Kia orana! Welcome to kiriOS.**
> We'll check a few things so your computer is ready. This takes about a minute.
> [Start] [Skip, take me to the main page]

**Step 2, "Is this right?"** (short form of the country picker, §7)
> Country: **Cook Islands** · Time now: **3:45 pm** (Rarotonga time)
> Dates look like **09/12/2026** · Money looks like **$1,234.50** · Paper: **A4**
> [Yes, this is right] [Change]

The country is guessed from the current system time zone (set by Calamares) through
`countries.json`; the preview uses `QLocale(<current LANG>)`. "Yes" changes nothing. [Change] opens
§7.

**Step 3, Internet** (only when online **and** the active connection's cost is `unknown`):
the same question, words and storage as kiri-update:
> **Is this internet connection unlimited?** Some apps and updates are large. If you pay for data
> (prepaid, pocket Wi-Fi, phone hotspot), we will always ask before downloading anything big.
> [Unlimited data] [Prepaid / pay per MB] [I'm not sure] (= Prepaid / pay per MB)

[Review 2026-12-09] The page uses kiri-update's own msgids ("Connection: {name}", its
"Choose “Prepaid / pay per MB”…" sentence, "Unlimited data", "Prepaid / pay per MB"), plus
"I'm not sure", which kiri-update does not have; tests/test_static.py fails if kiri-update stops
using them. Keyboard focus starts on "I'm not sure", so one key press never gives the riskier
answer.

The answer goes through `pkexec /usr/lib/kiri-update/kiri-update-admin set-connection-cost <UUID>
unlimited|metered` (no password, active connection only) [verified]. kiri-update then won't ask
again. Skipped when offline or when NetworkManager or a saved answer already knows the cost.

**Step 4, "Your computer is ready"**: checks from **local data only** (no network, no data cost),
each line with an icon and words:
- **Graphics:** `kiri-hwdetect --check` exit 0 → "The right graphics driver is in use."; exit 10 →
  "A better graphics driver is available. [Show me]" (§5.5); other → "Couldn't check the graphics
  driver." [verified exit codes]
- **Printing:** `systemctl is-enabled cups.socket` → "Printers on your network and USB printers are
  found by themselves." Otherwise "! The printing service is off. [Open printer settings]".
- **Safety copies:** root is btrfs and snapper config `root` exists → "Before every update, kiriOS
  saves a copy so you can go back." Otherwise "Safety copies are not available on this computer."
- **Updates:** kiri-update's user-readable state, worded as its tray does ("Up to date" / "Updates
  are ready, about 450 MB") [verified 2026-12-09 by reading kiri-update: `/run/kiri-update/status.json`
  (0644, written by `state.publish()`: `plan.download_bytes`, `plan.count`, `plan_stale`,
  `state.last_check`, `result`) plus `/var/lib/kiri-update/plan.json`; read them through
  `kiri_update.uimodel` (the tray's own reader), and treat a missing status file as "not checked
  yet", since `/run` is empty until a stage runs]. [Open Updates].

[Finish] goes to the home page. Finishing **or** closing at any step writes `ShowOnStartup=false`
(§10.1).

### 4.2 Home page

A grid of big buttons (icon, title, one-line description) that reflows to one column on narrow or
scaled screens:

| # | Button | Second line | Page |
|---|---|---|---|
| 1 | **Printer or scanner** | Set up a printer, or scan a page | §5.1 |
| 2 | **Get more apps** | OnlyOffice, Teams, WhatsApp and more | §6 |
| 3 | **Video calls** | Zoom, Teams and Google Meet work in Firefox | §5.2 |
| 4 | **Open a shared folder** | A folder on another computer in your office | §5.3 |
| 5 | **A Windows drive won't open** | Help for drives used with Windows | §8 |
| 6 | **Graphics driver** | Check your computer uses the right one | §5.5 |
| 7 | **Country, time and money** | Change your country, time zone and formats | §7 |
| 8 | **Updates and downloads** | Office update cache, faster server, USB | §5.4 |

Below a divider **"For the administrator: these ask for the administrator password"** (shown to
everyone; Principle 4): "Show all apps on Flathub" (§5.6), "This computer is the office update cache"
(`kiri-update --page=lan`), "Users" (`kcmshell6 kcm_users`), "App permissions" (`kcmshell6
kcm_app-permissions`).

**Footer:** [ ] *Show this window when I sign in* · Help (§5.7) · About kiriOS ("Based on Arch
Linux") · Close.

**Offline banner** when NetworkManager `Connectivity` is not FULL: "You are not connected to the
internet. Everything here still works except installing apps and drivers." Buttons that need the
internet stay clickable and explain why when pressed (never greyed out without a reason).

---

## 5. What each button does, exactly

Notation: **cmd** = `QProcess.startDetached(<absolute path>, [args])` from the `launch.py` table;
**D-Bus** = QtDBus/GIO call from the user process.

### 5.1 Printer or scanner

Page text: "Most printers appear by themselves: on the network, or when you plug them in with USB.
You don't need a driver disc. Try printing first."

| Button | Action |
|---|---|
| Open printer settings | cmd `/usr/bin/kcmshell6 kcm_printer_manager` (standalone window); fallback `/usr/bin/systemsettings kcm_printer_manager` [verified: both exist; kcmutils 6.32.0, print-manager 6.8.4] |
| Show print jobs | cmd `/usr/bin/plasma-print-queue` [verified] |
| Scan a page | cmd `/usr/bin/skanpage` |
| Add a printer by hand | cmd `/usr/bin/system-config-printer` (only when the printer isn't listed) |
| My printer isn't found | sub-page below |

`configure-printer`'s options could not be confirmed, so it is not used.

**"My printer isn't found"** is a plain-English checklist: (1) switched on, same network or USB
plugged in; (2) wait a minute, then [Look again] (re-opens printer settings); (3) add it by its IP
address, with where to find that on the printer; (4) **brand help**: pick Epson / HP / Canon /
Brother / Kyocera / Samsung / Ricoh / Other from `printers.json` (built from
docs/HARDWARE-TESTED.md). Each says what kiriOS already includes and whether driverless should work.
For vendor-only cases v1 shows information only ("This printer may need a driver from Epson. kiriOS
can't include it because Epson doesn't allow it. Most of these printers still work with the steps
above. Ask your IT person, or see the guide.") and a button that opens the vendor's support page in
Firefox. **No vendor installer is downloaded or run** (unsigned root code, restricted licences, and
no PackageKit for `install-printerdriver`). Q8 covers a later guided flow.

No root here; printer admin happens inside print-manager through cups-pk-helper, as today.

### 5.2 Video calls (no download)

> Zoom, Microsoft Teams and Google Meet work in **Firefox**. Open the meeting link from your email or
> calendar and choose "Join from your browser".

[Open Zoom in Firefox] `https://app.zoom.us/wc` [verified 2026-12-09: HTTP 200] · [Open Teams in
Firefox] `https://teams.microsoft.com` · [Open Google Meet] `https://meet.google.com` (cmd
`/usr/bin/firefox -- URL`) · [Test my microphone and speakers] → `kcmshell6 kcm_pulseaudio`
(renamed in the review of 2026-12-09: that page has no camera test)
[verified 2026-12-09: `kcm_pulseaudio.so` in plasma-pa 6.8.4] ·
"Prefer an app? → Get more apps" (Portal for Teams, ZapZap). No proprietary client is bundled.

### 5.3 Open a shared folder (client side)

> **Open a folder on another computer.** Type the address your IT person gave you, for example
> `\\office-pc\documents`. [address] [Open] · [Look for shared folders on this network]
> You may be asked for a user name and password. Tick "Remember" to save them safely.

- **Parser** (`shares.py`, pure): accepts `\\host\share[\path]`, `//host/share…`,
  `smb://[user@]host[:port]/share…`, `host/share`, `host`. Host must be a hostname, IPv4 or bracketed
  IPv6; share/path parts must not contain control characters or `..` and must not start with `-`.
  The URL is built with `QUrl` (scheme `smb`, percent-encoded path). Anything else: "That doesn't
  look like a shared-folder address."
- **Open:** cmd `/usr/bin/dolphin --new-window -- <url>`. kio-extras' `smb.so` asks for the login and
  KWallet stores it [verified installed]. kiri-welcome never sees a password.
- **Look for shared folders:** `dolphin --new-window -- smb://`. Note: "Some networks don't show
  their computers here. Then type the address." `network:/` is not used (no worker found in Arch's
  files) [verified]; kio-extras depends on `kdsoap-ws-discovery-client` (WS-Discovery is built into
`smb.so`, no separate worker) [verified 2026-12-09], but whether `smb://` really lists Windows
10/11 PCs is [verify] (needs a Windows PC; D12 / Phase 9). The
  firewall zone `kiri` already allows samba-client and WS-Discovery clients [verified].
- Recent addresses (no passwords) in `~/.config/kiri-welcomerc [Shares] Recent=`.
- Tip after opening: "In Dolphin, right-click the folder and choose 'Add to Places' to find it again."
- **Sharing from this PC is out of scope:** Arch's samba ships no `/etc/samba/smb.conf` and kiriOS
  provides none [verified], so Dolphin's Share tab (kdenetwork-filesharing usershares) will probably
  fail, and the `kiri` zone blocks incoming SMB on purpose. The welcome app shows no "Share" tip
  until Q9 is settled.

### 5.4 Updates and downloads (reuse kiri-update)

| Button | Command |
|---|---|
| Updates | `/usr/bin/kiri-update` |
| Connect to the office update cache | `kiri-update --page=lan` (client and "this PC is the cache" on one page) [verified uiwindow.py:1595/1649] |
| Find a faster download server | `kiri-update --page=mirrors` |
| Update from a USB stick | `kiri-update --page=usb` |
| Copy updates to a USB stick | `kiri-update --page=usb-export` |
| Go back to before an update | `kiri-update --page=undo` |
| Free up space | `kiri-update --page=free-space` |

All pages exist [verified OPEN_PAGES]; kiri-update's single-instance socket makes repeated calls safe.
Each button shows a one-paragraph explanation first. kiri-welcome **never** calls `kiri-update-admin`
itself except `set-connection-cost`.

### 5.5 Graphics driver (PyQt6 page; replaces the kdialog flow)

1. **Read:** `kiri-hwdetect --json` as the user in a worker thread (20 s timeout) [verified mode].
   Show `gpus[].description`, the driver in use and `chosen`, in plain English. Exit 2 → "kiriOS
   couldn't read your graphics card. Please tell your IT person." [Show details].
2. **Nothing to do** (`missing`, `unwanted` empty): "Your computer is using the right graphics
   driver."
3. **Change recommended:** "A better driver is available. It makes the screen faster and videos
   smoother." Before the [Install the better driver…] button is enabled:
   - **Size:** `/usr/bin/pacman -Sp --print-format '%s %f' -- <missing + missing_opt>` as the user
     against the local sync DB and sum `%s` [verified 2026-12-09 on the builder: runs as a normal
     user, works while another process holds `db.lck`, prints dependencies too; a file already in
     the cache prints size **0** and a `file://` location, so a plain sum is the download; with no
     sync DB it prints "error: target not found" and exits 1]. If the
     sync DB is missing or stale (hwdetect would refuse with "install updates first"): "Install
     updates first, then try again." [Open Updates].
   - All packages cached (offline ISO repo copied in, or a USB update): "No download needed."
   - **Busy gate** (`kiri-update-busy`), **battery** (UPower, as kiri-update: on battery below 50% →
     "Plug in the charger first"), **metered rule** (§6.3, same helper), **disk** check.
   - Confirm: "Download: about 380 MB. Keep the computer switched on. It must restart afterwards. An
     administrator password will be asked for."
4. **Install:** cmd `/usr/bin/pkexec /usr/bin/kiri-hwdetect --install` (the only form accepted under
   pkexec; polkit `org.kirios.hwdetect.install`, auth_admin_keep) [verified]. Indeterminate bar,
   "Installing the driver. Do not switch off the computer." snap-pac takes safety copies. Exit
   mapping: 0 → "Done. Restart to use the new driver." [Restart now] [Later] (logind
   `Reboot(true)`, as kiri-update does); 126/127 → "Nothing was changed."; 3 → internal error with
   details; 4 → "The driver could not be installed. Nothing was changed. Try again later."; 11 (Q4)
   → metered refusal text; still 10 afterwards → "Still not right. Ask your IT person." + details.
5. **Root-side metered guard (Q4, recommended):** in `kiri-hwdetect --install` under pkexec, refuse
   with new exit code **11** when a download is needed and `kiri_update.net` says the connection is
   not `unmetered`; accept a second exact form `--install --allow-metered` that the GUI uses only
   after the user's "Download anyway". This matches Phase 6's rule that money rules are enforced by
   root, not by a button. Same polkit action; fuzz-tested like kiri-update-admin (T-SEC-3).
6. **One menu entry:** `kiri-hwdetect-gui` does `exec /usr/bin/kiri-welcome --page=graphics` when
   that file exists, and keeps its kdialog flow as the fallback (no new dependency of kiri-hwdetect
   on kiri-welcome). The kdialog strings stay English-only (fallback only).

### 5.6 Show all apps on Flathub (admin, D4)

- **State:** `flatpak remotes --system --columns=name,subset`: `verified` = filter on; `-` = off
  [verified]. Shown as a switch:
  > kiriOS normally shows only apps whose maker Flathub has confirmed ("verified"). Turning this off
  > shows every Flathub app (for example Zoom), including apps nobody has checked. Some, like Zoom,
  > download parts directly from the company. Only do this if you know which app you need.
- **Off:** cmd `/usr/bin/flatpak remote-modify --system --subset= flathub`. **On:** `--subset=verified`.
  As the user this goes through flatpak-system-helper and polkit `configure-remote`, which asks for
  the admin password even for wheel [verified 2026-12-09, T-SEC-4: policy auth_admin_keep, not in
  flatpak's wheel rule; pkcheck = auth for testu (wheel) and student; with no agent the CLI prints
  "Flatpak system operation ConfigureRemote not allowed for user", exit 1, config unchanged, 0 bytes
  of network]. No pkexec helper is needed (Q7).
- **Then:** `flatpak update --appstream --system flathub` (polkit `appstream-update` = yes; small
  metadata download: [verified 2026-12-09] **36 MB the first time** on a fresh PC (82 MB on disk,
  42 s), about 40 KB–1 MB later; wheel and non-wheel need no password). Skipped on metered/unknown
  with "The app list will refresh next time you're on an unlimited connection." Then: "Close
  Discover and open it again to see the change." [verify Discover's reaction in D10]
- **Interaction with kiri-desktop-defaults** [verified in its `.install`]: `post_install` sets
  `verified` only when the subset is `-`; `post_upgrade` never touches it; `pre_remove` reverts only
  while the value is still `verified`. A pacman *reinstall* runs `post_upgrade`, so an admin's "off"
  survives upgrades and reinstalls. Only **remove then install** would turn the filter back on
  (the subset reads `-` again) [verified 2026-12-09: `--subset=` leaves `xa.subset=` and
  `xa.subset-is-set=true` in `/var/lib/flatpak/repo/config`, and `flatpak remotes` shows `-`;
  `--subset=verified` restores `xa.subset=verified`]. Recommended: accept that (Q7).
- The app list (§6.1) reads the same state: the Zoom row appears only when the filter is off.

### 5.7 Help

Opens an **offline HTML copy** of docs/USER-GUIDE.md in `/usr/share/doc/kirios/` with `xdg-open`
(shipped by kiri-branding or kiri-welcome, Q10). Plasma's own tour stays one click away: "Plasma
basics" → `/usr/bin/plasma-welcome`.

---

## 6. Get more apps: Flatpak installs with size and metered rules

### 6.1 App list (`/usr/share/kiri-welcome/apps.json`, root-owned)

Fields: `id`, `name`, `note`, `unofficial` (bool), `needs_unverified` (bool). `name`/`note` are
msgids extracted by `po/update-pot.sh`.

| Flathub ID | Shown as | Note | Flathub state 2026-12-09 [verified] |
|---|---|---|---|
| `org.onlyoffice.desktopeditors` | OnlyOffice | Best for Microsoft Word, Excel and PowerPoint files. | verified, AGPL-3.0, 10.0.0 |
| `com.github.IsmaelMartinez.teams_for_linux` | Portal for Teams | **Unofficial** app for Microsoft Teams. Teams also works in Firefox. | verified, GPL-3.0, 2.33.1 |
| `com.rtosta.zapzap` | ZapZap (WhatsApp) | Uses WhatsApp Web. You link it to your phone. | verified, GPL-3.0+, KDE 6.11 runtime |
| `us.zoom.Zoom` | Zoom | **Not checked by Flathub.** Downloads the program from zoom.us. | **unverified**, proprietary, extra-data; shown **only** when §5.6 filter is off (`needs_unverified`) |

Dropped: Skype (EOL May 2025), com.microsoft.Teams and the two delisted WhatsApp apps. Telegram
(verified) is optional (Q12). Signal is unverified and stays hidden.

Last card: **"More apps: open Discover"** → `/usr/bin/plasma-discover`, with the note "Discover does
not check whether you are on mobile data. Apps there can be large."

**Card states:** Installed [Open] · [Install…] · Checking size… · Installing… 45% · Not available right
now (ref missing, EOL, or hidden by the filter). Installed state:
`Flatpak.Installation.new_system().get_installed_ref(APP, id, None, "stable")`; [Open] runs
`/usr/bin/flatpak run <id>`.

### 6.2 Size (no download beyond metadata)

A worker process `/usr/lib/kiri-welcome/kiri-welcome-flatpak plan <id>` (JSON lines; keeps GLib off
the Qt thread and makes Cancel a clean SIGINT):

`Flatpak.Transaction.new_for_installation(system)` → `set_no_interaction(True)` → `add-new-remote` →
False → `add_install("flathub", "app/<id>/x86_64/stable", None)` → on `ready`, sum download and
installed sizes with `kiri_update.apps.summarize()` and return False; `run()` raises `ABORTED`, which
counts as success [verified pattern on the builder]. Runtimes already installed are left out by the
transaction itself.

- Runs **only after the user clicks [Install…]** on a card, never when the page opens, and only when
  online. The click is the consent for the small metadata fetch; the card says "Checking the size
  uses a little data." [verified 2026-12-09 on a fresh installed PC, system installation: the first
  size check fetched **1.0 MB** in 2 s, a second app about 20 KB; it does not need the appstream
  data. Under the 5 MB line, so no extra question on metered links.]
- **Wording:** always "up to" (Locale extensions are counted whole although Flatpak pulls only the
  user's languages): "Download: up to 1.4 GB (less if you already have other apps). Space needed:
  up to 4.3 GB." Uses `kiri_update.uitext.size()` / `about_size()`.
- Upper bounds measured on a PC with no runtimes [verified]: OnlyOffice 1,366 MB / 4.3 GB; Portal for
  Teams 1,097 MB / 3.5 GB; Zoom 1,262 MB / 3.2 GB; ZapZap 1,378 MB / 4.4 GB (KDE runtime). A second
  freedesktop 25.08 app downloads only its own part. The bound is high mainly because the
  `org.freedesktop.Platform.Locale` operation is reported as 380 MB but pulled almost nothing
  (installed: 512 bytes; flatpak `languages` default = `en`) [verified 2026-12-09].

### 6.3 Metered and offline rule (`kiri_welcome/cost.py`, `decide()`)

Inputs from `kiri_update.net.snapshot()` / `effective_cost()` (sys.path `/usr/lib/kiri-update`);
saved answers in `/var/lib/kiri-update/connections.json` (0644); unknown counts as metered
[verified].

| Connectivity | Cost | Behaviour |
|---|---|---|
| not FULL | any | "Connect to the internet to install this app. Apps come from Flathub on the internet." Nothing queued. |
| FULL | `unmetered` | "Install OnlyOffice? Download: up to X. Space needed: up to Y." **Install** / Cancel |
| FULL | `unknown` | kiri-update's question first (§4.1 step 3, `set-connection-cost`), then re-decide |
| FULL | `metered` | kiri-update's `paid_download_warning` wording: "You are on mobile data or a hotspot. Downloading up to X could cost money." Title, buttons and words are kiri-update's: "This connection may cost money", default button **Wait for a free connection**, second button **Download anyway** (review 2026-12-09) |

The same helper gates the graphics download (§5.5) and the appstream refresh (§5.6). It is
client-side by design for Flatpak (Discover has no gate, so a root-side Flatpak gate would not close
the real hole); the cost source is kiri-update's, so the rule cannot drift.

### 6.4 Install

1. **Gates:** not live (§11); `kiri-update-busy` → "An update is running. Try again when it has
   finished."; **disk:** free space on `/var/lib/flatpak` ≥ installed size + 1 GB, otherwise "There
   isn't enough free space. [Free up space]" → `kiri-update --page=free-space`.
2. **Who:** system installation (shared by all users, runtimes not duplicated). Wheel users need no
   password (flatpak's own rule, D10) [verified]; others get polkit's admin dialog (auth_admin_keep).
   For non-wheel users the confirm dialog says first: "An administrator password will be asked for."
   Admin status from `os.getgrouplist`; the GUI never shows a password field.
3. **Run:** `kiri-welcome-flatpak install <id>`, same transaction without abort; progress from
   `new-operation` / `FlatpakTransactionProgress` as JSON lines; the bar is weighted by each
   operation's download size: "Downloading OnlyOffice… 230 MB of up to 1.4 GB". [Stop] sends SIGINT
   → `Gio.Cancellable` (as kiri-update's `apps._cancellable`).
4. **Connection watch:** poll `snapshot()` every 5 s; if the cost changes from unmetered to metered
   or unknown, stop and ask again (mirrors kiri-update's connection-change behaviour).
5. **Done:** "OnlyOffice is installed. You'll find it in the menu under Office." [Open] [Back].
   Errors in plain words with [Show details]: no space, network lost ("what's already downloaded is
   kept"), cancelled, not authorised ("Nothing was installed"), not available.

No automatic updates: these apps update through kiri-update's ask-first Apps section, as before.

### 6.5 D6 and the OnlyOffice size

D6 ("preinstall OnlyOffice's runtime if chosen at install") is **not implemented**: Calamares only
mentions OnlyOffice and WhatsApp in its slideshow (`kiri-calamares-config/show.qml:111`) [verified].
It belongs to the installer/ISO, not this app; the welcome app benefits automatically if it is done
(Q14). PLAN §5's "about 0.7 GB" for OnlyOffice is too low. **Measured 2026-12-09 (Q16, D8):** a
real install on a fresh installed kiriOS VM (en_NZ, no runtimes) downloaded **939 MB** (308 MB
before a deliberate power cut + 631 MB on the retry) and uses **2.38 GB** in `/var/lib/flatpak`
(Platform 671 MB, GL.default 462 MB, GL.default-extra 462 MB, codecs-extra 43 MB, OnlyOffice
1.1 GB); the size check had said "up to 1,366 MB / 4.3 GB". Correct PLAN §5 and USER-GUIDE to
"about 0.95 GB download, 2.4 GB of space on a new PC".

---

## 7. Country picker (time zone and locale)

### 7.1 Data (`/usr/share/kiri-welcome/countries.json`; names are msgids)

Default locales use only en_NZ / en_AU / fr_FR / en_US; second choices are native-language locales
that exist in glibc `SUPPORTED` [verified]. All zones exist in tzdata [verified]. There is **no**
fj_FJ, en_FJ, en_WS, en_TO or Cook Islands Māori locale [verified]. Keyboard is not touched (US +
`nz(mao)`).

| Country | Code | Time zone(s) | Default | Second choice |
|---|---|---|---|---|
| Cook Islands | CK | Pacific/Rarotonga | en_NZ | |
| Niue | NU | Pacific/Niue | en_NZ | niu_NU |
| Tokelau | TK | Pacific/Fakaofo | en_NZ | |
| Samoa | WS | Pacific/Apia | en_NZ | sm_WS |
| Tonga | TO | Pacific/Tongatapu | en_NZ | to_TO |
| Fiji | FJ | Pacific/Fiji | en_AU | |
| Vanuatu | VU | Pacific/Efate | en_AU | bi_VU |
| Papua New Guinea | PG | Pacific/Port_Moresby, Pacific/Bougainville | en_AU | tpi_PG |
| Solomon Islands | SB | Pacific/Guadalcanal | en_AU | |
| Kiribati | KI | Pacific/Tarawa, Pacific/Kanton, Pacific/Kiritimati | en_AU | |
| Tuvalu | TV | Pacific/Funafuti | en_AU | |
| Nauru | NR | Pacific/Nauru | en_AU | |
| New Caledonia | NC | Pacific/Noumea | fr_FR (Q5) | |
| French Polynesia | PF | Pacific/Tahiti, Pacific/Marquesas, Pacific/Gambier | fr_FR (Q5) | |
| Wallis and Futuna | WF | Pacific/Wallis | fr_FR (Q5) | |
| American Samoa | AS | Pacific/Pago_Pago | en_US | |
| Guam | GU | Pacific/Guam | en_US | |
| Marshall Islands | MH | Pacific/Majuro | en_US | |
| Micronesia | FM | Pacific/Pohnpei, Pacific/Chuuk, Pacific/Kosrae | en_US | |
| Palau | PW | Pacific/Palau | en_US | |
| New Zealand | NZ | Pacific/Auckland | en_NZ | |
| Australia | AU | several (Australia/Sydney, Brisbane, Adelaide, Darwin, Perth, …) | en_AU | |

Pacific countries first (alphabetical by translated name), then New Zealand, Australia, and
"Other…" → `kcmshell6 kcm_clock` / `kcm_regionandlang`. The owner approves this mapping (Q3).

### 7.2 Page

> **Where is this computer?** [Cook Islands ▼] · Time zone: [Rarotonga (UTC−10) ▼] (only with more
> than one)
> **Preview:** Time 3:45 pm · Date 09/12/2026 · Money $1,234.50 · Paper A4
> The language stays English. Keyboard: US and Māori ([Keyboard settings] → `kcmshell6 kcm_keyboard`).
> [Use these settings] [Cancel]

The preview uses `QLocale(<locale>)` and the zone's current offset (`zoneinfo`). Nothing changes until
[Use]. A summary then says: "This changes the clock and the standard formats for **everyone** on this
computer. An administrator password will be asked for."

### 7.3 Apply

1. **Time zone:** D-Bus `org.freedesktop.timedate1.SetTimezone(zone, true)` (polkit `set-timezone`,
   auth_admin_keep, stock) [verified].
2. **System default locale:** D-Bus `org.freedesktop.locale1.SetLocale([...], true)` (polkit
   `set-locale`, auth_admin_keep). **`LANG` is never changed** (corrected in the review of
   2026-12-09); English countries set **every `LC_*` format variable** (`LC_TIME`, `LC_NUMERIC`,
   `LC_MONETARY`, `LC_PAPER`, `LC_MEASUREMENT`, `LC_ADDRESS`, `LC_NAME`, `LC_TELEPHONE`,
   `LC_IDENTIFICATION`). Reasons [verified 2026-12-09]: SetLocale replaces the whole list; Plasma
   pins `LANG` per user (step 4), so only the `LC_*` values reach users who have already signed
   in; and **localed drops every `LC_*` value equal to `LANG`** when it writes
   `/etc/locale.conf` (VM, `docs/test-results/phase7/logs/localed-simplify.log`: `LANG=fr_FR` plus
   every `LC_*=fr_FR` was written as `LANG=fr_FR.UTF-8` alone, and the existing user kept
   `en_NZ` for everything). The first version set `LANG=<default>` too, so for an existing user
   (including the one running the picker) nothing changed. Values equal to `LANG` are left out of
   the list, as localed would, so choosing the current settings again asks for no password. For
   the French territories, by default set only `LC_TIME`, `LC_NUMERIC`, `LC_MONETARY`, `LC_PAPER`
   to `fr_FR.UTF-8` (French formats, English desktop); "Use French for everything" (Q5) sets every
   `LC_*` format variable **and `LC_MESSAGES=fr_FR.UTF-8`**. [verified 2026-12-09, VM,
   `logs/french-lc-messages.log`, `verify/french-lc-messages.png`: for a user who had signed in
   before, `LC_MESSAGES` reached plasmashell and apps started from the session; Dolphin, `flatpak`
   and `date` came up in French. The home folder names (Desktop, Documents…) stay as they were
   created at the first sign-in.] Choosing any other option removes a French `LC_MESSAGES`
   again (an administrator's own non-French value is kept). The second-choice native locales are
   offered the formats-only way under "More choices".
3. **Only generated locales are offered:** the page checks `locale -a` (normalised, e.g. `en_AU.utf8`)
   and shows "This language isn't installed on this computer" for others. No root `locale-gen` path
   (Plasma on Arch has no localegen helper [verified]).
4. **This user's Plasma formats:** kiri-welcome **never writes `~/.config/plasma-localerc`**.
   [verified 2026-12-09] At a user's **first** sign-in Plasma writes `[Formats] LANG=<system LANG>`
   into that file, and from then on that `LANG` wins over `/etc/locale.conf` (system LANG changed
   to en_AU: an existing user kept `LANG=en_NZ`, a new user got en_AU); `LC_*` values from
   `/etc/locale.conf` still pass through (`LC_TIME=en_AU`, `LC_MONETARY=en_US` reached both users'
   plasmashell). So: the file always exists and a `[Formats] LANG` alone is normal, not a sign of a
   personal choice. Only if `[Formats]` has keys **other than `LANG`** (the user's own `LC_*`
   choices): "You chose your own formats before. [Open Region & Language settings]" →
   `kcmshell6 kcm_regionandlang`.
5. **Result:** "Done. The clock has changed. Dates and money will look new after you sign out and in
   again." [Sign out now] [Later]. Cancelling the password changes nothing.
6. Paper: `/etc/papersize` stays A4 in v1. **Correction [verified 2026-12-09]:** LibreOffice does
   **not** follow `LC_PAPER` here: with `LC_PAPER=en_US.UTF-8` a new document is still A4
   (595×842 pt), because `/etc/papersize` (a4) wins. So en_US countries keep A4 in LibreOffice in
   v1 (acceptable; Letter would need `/etc/papersize`, a later choice). CUPS is not yet checked.

### 7.4 Locales on disk (change in kiri-pacific-defaults)

Today `_kiri_locales` (en_NZ, mi_NZ, en_US) runs **only in `post_install`** [verified], by the
package's rule that opinionated edits run once. Add a separate, add-only `_kiri_picker_locales`
(en_AU.UTF-8, en_GB.UTF-8, fr_FR.UTF-8, plus sm_WS.UTF-8, to_TO.UTF-8, niu_NU, tpi_PG, bi_VU, with the
exact names from `/usr/share/i18n/SUPPORTED`) called from **both** `post_install` and `post_upgrade`,
so PCs that are already installed get them. It only uncomments/appends and runs `locale-gen` once
when something changed; it never removes a locale. Cost: a few MB of locale-archive and one
`locale-gen` run [verified 2026-12-09 in the VM: exact `locale.gen` lines `en_AU.UTF-8 UTF-8`,
`en_GB.UTF-8 UTF-8`, `fr_FR.UTF-8 UTF-8`, `sm_WS UTF-8`, `to_TO UTF-8`, `niu_NU UTF-8`,
`tpi_PG UTF-8`, `bi_VU UTF-8`; `locale-gen` took 9 s and the locale-archive grew by 35 KiB].
This is survey option (a): no new root path.

---

## 8. A Windows drive won't open (NTFS, Fast Startup)

1. **List:** UDisks2 over D-Bus (`ObjectManager.GetManagedObjects` on `/org/freedesktop/UDisks2`):
   blocks with `IdType == "ntfs"`, a `Filesystem` interface, not `HintIgnore`, not the running system.
   Each card: label, size, drive name, state "not open" / "open, read-only" / "open".
2. **[Open]:** `org.freedesktop.UDisks2.Filesystem.Mount({})`; internal drives mount without a
   password (`50-kiri-udisks.rules`, D9) [verified; again 2026-12-09 for testu and student, rw and
   ro, no agent]. On success: `dolphin --new-window -- <mountpoint>`.
   **Read-only check [verified 2026-12-09, design change]:** with ntfs-3g first (item 6), a
   hibernated / Fast-Startup volume does **not** fail: `Mount({})` succeeds and ntfs-3g mounts it
   **read-only** by itself ("Windows is hibernated ... Falling back to read-only mount"; only in
   the udisksd journal). So after every successful `Mount({})` the page reads the mount's options
   (`/proc/self/mountinfo` for the device) and, if it is `ro` although rw was asked, shows the
   message below as "**opened read-only**" (no extra button needed).
3. **On failure** (any error from `Mount({})` on an NTFS volume), or **read-only as above**.
   [verified 2026-12-09] The error text does **not** say why: ntfs3 refusing a dirty volume
   reaches UDisks2 as the generic "wrong fs type, bad option, bad superblock on /dev/…, missing
   codepage or helper program, or other error" (`org.freedesktop.UDisks2.Error.Failed`); "volume is
   dirty and \"force\" flag is not set!" appears only in the kernel log. So the classifier must not
   depend on the words `dirty`/`hibernat`/`unclean`; it offers the read-only open for any NTFS
   mount failure and keeps the words only to choose the wording:
   > **Windows is still holding this drive.** Windows did not shut down fully. This happens with
   > "Fast Startup" or when Windows was put to sleep or hibernated. Changing files now could damage
   > them.
   > **[Open it to read and copy files]** — calls `Mount({"options": <"ro">})` (`ro` is always allowed)
   > [verified; again 2026-12-09: a dirty volume refused rw by ntfs3 mounts with `ro` for testu and
   > student, writes fail with "Read-only file system"].
   > **To use it normally:** start Windows, then hold **Shift** while you click **Shut down**. To stop
   > this happening again, turn off "Fast Startup" in Windows (Control Panel → Power Options →
   > "Choose what the power buttons do"). [Show me step by step] → the offline guide.
4. If the read-only open fails too: "Couldn't open this drive." with the technical text in
   [Show details].
5. **Never:** the `force` option, `remove_hiberfile`, `ntfsfix`, or anything else that writes.
6. **Safety (R1, outside the app, blocks v1):** T-NTFS (2026-12-09) showed that ntfs3 mounts a
   volume with a hibernated `hiberfil.sys` ("HIBR") **read-write** through UDisks2, so per Q1
   **kiri-desktop-defaults ships `/etc/udisks2/mount_options.conf`** with
   ```
   [defaults]
   ntfs_drivers=ntfs,ntfs3
   ```
   [verified 2026-12-09: syntax and token from udisks2 2.12's `mount_options.conf.example`; `ntfs`
   runs `/usr/bin/mount.ntfs` = ntfs-3g (FUSE, `fuseblk`) and gets udisks' `ntfs:ntfs_defaults`
   (`uid=,gid=,windows_names`). The token `ntfs-3g` also mounts with ntfs-3g but without those
   defaults, so use `ntfs`. ntfs3 also registers the type name `ntfs` in `/proc/filesystems`, but the
   mount helper takes precedence.] ntfs-3g forces hibernated volumes read-only [verified again].
   **udisks does not fall back** to the next driver after a mount error [verified 2026-12-09: the
   example file says so ("Mount errors are reported as usual and are not subject to the fallback"),
   and with ntfs3 first a dirty volume failed with no ntfs-3g attempt]; the list only skips drivers
   that are not available. With ntfs-3g first, a volume whose only problem is the dirty flag mounts
   read-write (ntfs-3g's own rule). File: a new file owned by kiri-desktop-defaults, no Arch file is
   edited (record it in docs/UPSTREAM-DIFF.md as a file next to udisks2's). Cost: slower NTFS
   (FUSE). Q1.

Deep link: `kiri-welcome --page=windows-drive` (the guide links it). No background watcher in v1.

---

## 9. Permissions (polkit)

| Action | Mechanism | Wheel | Standard user |
|---|---|---|---|
| Open printers, scanner, shares, KCMs, Discover, links, kiri-update pages | unprivileged processes | — | — |
| Mount NTFS (rw or ro) | UDisks2 `filesystem-mount(-system)` | no password (50-kiri-udisks.rules, D9) | no password |
| Install a Flatpak app | flatpak-system-helper `app-install` / `runtime-install` | no password (flatpak's rule, D10) [verified] | admin password |
| Refresh appstream | `appstream-update` | none | none |
| Flathub verified-only switch | `configure-remote` | **admin password** [verified 2026-12-09, T-SEC-4] | admin password |
| "Is this connection unlimited?" | `pkexec kiri-update-admin set-connection-cost` | no password (active connection only) [verified] | no password |
| Install graphics driver | `pkexec /usr/bin/kiri-hwdetect --install` (`org.kirios.hwdetect.install`) | admin password (auth_admin_keep) | admin password |
| Time zone / system locale | timedated / localed | admin password (stock) | admin password |
| LAN cache, mirrors, USB, undo, cache server | kiri-update pages → kiri-update-admin | as Phase 6 §9 | as Phase 6 §9 |

kiri-welcome ships **no** polkit policy or rules in v1. Before any prompt the app says why it will
appear ("An administrator password is needed to change this for everyone on this computer.").
If Q4 or Q7 add a pkexec form or action, it gets a `gettext-domain` annotation and T-SEC tests.

---

## 10. First boot (installed system)

### 10.1 Autostart

`/etc/xdg/autostart/org.kirios.Welcome.desktop`:
```
[Desktop Entry]
Type=Application
Name=Welcome to kiriOS
Exec=/usr/bin/kiri-welcome --autostart
Icon=org.kirios.Welcome
OnlyShowIn=KDE;
NoDisplay=true
X-KDE-autostart-condition=kiri-welcomerc:General:ShowOnStartup:true
```
Plasma 6's systemd-xdg-autostart-generator turns the condition into
`ExecCondition=/usr/bin/kde-systemd-start-condition --condition "…"` [verified mechanism], so it
costs nothing once switched off. With no `~/.config/kiri-welcomerc` the default `true` applies, so
**each user sees it once**, including users created later.

**Existing users (decided in the review of 2026-12-09):** when kiri-welcome arrives on a PC that
already has users (an update that pulls in kiri-meta -8), each of those users also sees the window
once at the next sign-in; closing it switches it off as for a new user. This is on purpose: it is
how they learn about the new printer, apps, country and driver pages, and it costs one click. No
release has shipped without kiri-welcome, so in practice this only touches test machines.
kiri-welcome has no install script and changes nothing in home folders.

`--autostart` exits silently (without writing anything) when: the live session (`/run/archiso` or
`/usr/bin/kiri-install-launcher` exists); `$XDG_SESSION_CLASS` is not `user`; Calamares is running;
`kiri-update-busy` prints `unfinished` (the repair UI has priority; show next login). It shows the
window after the desktop settles (QTimer ~5 s, not sleep).

**Once per user (recommended, Q15):** finishing or closing the autostarted window writes
`ShowOnStartup=false`, unless the footer box *Show this window when I sign in* is ticked. The box is
**unticked by default**; ticking it brings the window back at every sign-in. Always available from
the menu: `/usr/share/applications/org.kirios.Welcome.desktop`, "Welcome to kiriOS",
Categories=System, and KRunner.

### 10.2 KDE's first-login tour

Add `LastSeenVersion=6.8.4` to `/etc/xdg/plasma-welcomerc` in kiri-desktop-defaults (resolves its
"Phase 7 revisits this" comment). KConfig cascades it, so plasma-welcome treats users as already
welcomed; `ShowUpdatePage=false` stays, so Plasma upgrades show nothing [verified 2026-12-09 in
the VM with new users and Plasma 6.8.4 (screenshots `docs/test-results/phase7/verify/lsv-*.png`):
with `LastSeenVersion=6.8.4` in `/etc/xdg` no plasma-welcome started and no user file was written;
the control user without it got the tour; with an older `LastSeenVersion=6.7.0` plus
`ShowUpdatePage=false` nothing showed and kded wrote `LastSeenVersion=6.8.4` into the user's own
file]. The value must be raised with Plasma only if we ever want KDE's tour back; an old value is
harmless while `ShowUpdatePage=false`. The tour stays one click away (Help → "Plasma basics"). Alternative (Q5):
keep it.

### 10.3 Offline first boot (the normal outer-island case)

Every page renders; the first-run steps work offline (step 3 is skipped); nothing touches the network
at startup. App and driver buttons explain why they need the internet.

---

## 11. Live ISO

- **No autostart:** `iso/kiri-desktop/airootfs/home/live/.config/kiri-welcomerc` with
  `[General] ShowOnStartup=false` (same pattern as the live `plasma-welcomerc`; a new file, not a
  releng edit). `--autostart` also checks `/run/archiso` (belt and braces).
- **Opened from the menu in live:** banner "You are trying kiriOS. Nothing you do here is saved.
  To add apps or drivers, install it with the 'Install kiriOS' icon." [Install kiriOS] →
  `gtk-launch kiri-install`.
  - **Disabled with that reason:** app installs (overlay space, R7), graphics install (status only),
    country picker (the installer asks), the admin section, and the first-run steps.
  - **Working:** printers and scanner, shared folders, video-call links, Windows drive (useful for
    rescuing files; read-only offered on error).
- Orca: with the speech boot entry (`kiri-live-screenreader`) Orca is running, so the window must be
  fully readable (§13).

---

## 12. Text and translation (gettext)

- Domain **`kiri-welcome`**, `/usr/share/locale/<lang>/LC_MESSAGES/kiri-welcome.mo`; layout copied
  from kiri-update: `po/kiri-welcome.pot`, `po/update-pot.sh` (xgettext over `*.py`, plus `name`/`note`
  fields of apps.json, countries.json and printers.json via a tiny extractor, plus the `.desktop`
  Name/Comment listed as Python strings like kiri-update's polkit trick), `po/LINGUAS` (empty).
  A test fails if the `.pot` is out of date.
- All sentences in `kiri_welcome/uitext.py` (pure, no Qt): `_()`/`ngettext()` with named
  `{placeholders}`, no concatenation or f-strings inside `_()`, `# TRANSLATORS:` comments where
  context is unclear ("Open" a drive vs an app; "Kia orana" is kept as is; app names aren't
  translated).
- Sizes come from `kiri_update.uitext.size()` / `about_size()` (translated in the kiri-update domain;
  one look, one translation). Numbers and dates use Qt locale formatting (`install_qt_formatting` as
  in kiri-update).
- Language selection: `gettext.translation(DOMAIN, fallback=True)` honours `LANGUAGE` → `LC_ALL` →
  `LC_MESSAGES` → `LANG`. Cook Islands Māori (ISO 639-3 `rar`) has no glibc locale, so it is chosen
  with `LANGUAGE=rar:en_NZ` on `LANG=en_NZ.UTF-8` [verified 2026-12-09: a user's
  `~/.config/plasma-localerc` `[Translations] LANGUAGE=rar:en_NZ` reaches plasmashell's
  environment at sign-in, and Python's gettext then picks a `rar` catalogue (dummy `.mo`), even with
  `LC_ALL=C`; without `LANGUAGE` it stays English]. **Not yet shown:** that Plasma's Region &
  Language page offers `rar` (it lists languages Plasma itself has translations for, so probably
  not until KDE has a `rar` translation). When a reviewed `rar.po` exists (Q17), decide how users
  pick it (an IT-staff step or a welcome-app choice that sets that one key); not needed for v1.
- Translation by a native speaker only; no machine translation (stated in `po/README`). Untranslated
  strings fall back to English. Reuse kiri-update's agreed words ("safety copy", "administrator
  password", "unlimited connection").
- Layout: word-wrapping labels, no fixed widths; tested with a pseudo-locale that makes every string
  ~40% longer.

---

## 13. Accessibility

- **Screen reader:** standard Qt widgets; every button has `setAccessibleName` (title) and
  `setAccessibleDescription` (second line); status changes ("Installing…", errors) are announced via
  `QAccessible` events on a live label. Walk every page with Orca (live speech entry and installed).
- **Keyboard:** logical tab order, visible focus, Enter activates, Esc = Back (sub-page) / Close
  (home), Alt+letter shortcuts on main buttons; nothing needs the mouse.
  [Review 2026-12-09] Implemented as: every button has `autoDefault` (Qt ignores Enter on other
  buttons outside a QDialog); the main-page buttons have Alt+1…Alt+8, shown on each button (a
  small third line), because the big buttons draw their own labels and cannot underline a
  mnemonic letter; focus starts on a page's own first field (the address on the shared-folder
  page, the country list), else its default button, except where that button would restart or
  sign out (then "Later"); choosing in a list or radio group rebuilds the page and puts the focus
  back on that list or radio button; Esc inside the first-run steps acts as Skip or Cancel and a
  return to the main page always ends the steps.
- **Scaling:** no fixed pixel fonts; everything in a scroll area; checked at 1024×600 (old netbooks),
  1366×768 and 200% scale; buttons at least 44 px high at 100%.
- **Colour:** palette roles only (Breeze light/dark and high contrast); state by icon + word.
- **Time:** no timeouts and no auto-advancing steps.

---

## 14. Packaging: `pkgs/kiri-welcome/`

| Installed path | What |
|---|---|
| `/usr/bin/kiri-welcome` | `#!/usr/bin/python3 -I` launcher (sys.path `/usr/lib/kiri-welcome`, then `/usr/lib/kiri-update`) |
| `/usr/lib/kiri-welcome/kiri_welcome/` | `__init__`, `uimain` (args, single instance, root refusal), `uiwindow` (pages), `uitext`, `firstrun`, `cost`, `appsui`, `shares`, `ntfs`, `graphics`, `country`, `flathubfilter`, `launch` (allow-list), `live` |
| `/usr/lib/kiri-welcome/kiri-welcome-flatpak` | worker: `plan ID` / `install ID`, JSON lines, runs as the user |
| `/usr/share/kiri-welcome/{apps,countries,printers}.json` | data (root-owned) |
| `/usr/share/applications/org.kirios.Welcome.desktop` | menu entry |
| `/etc/xdg/autostart/org.kirios.Welcome.desktop` | first-login autostart |
| `/usr/share/icons/hicolor/scalable/apps/org.kirios.Welcome.svg` | from kirios-art.py: the kiriOS app icon (coral tile, "kiri" in night; was the vaka) |
| `/usr/share/locale/*/LC_MESSAGES/kiri-welcome.mo` | when translations exist |

- `arch=(any)`, `license=(GPL-3.0-or-later)`.
- `depends=(python python-pyqt6 python-gobject flatpak 'kiri-update>=2026.12.09-15' kiri-hwdetect
  kcmutils systemsettings dolphin kio-extras udisks2 networkmanager polkit plasma-workspace firefox
  print-manager skanpage system-config-printer)` — all already pulled in by kiri-meta [verified
  2026-12-09 with `pacman -Si` on the builder: all exist in core/extra; also plasma-pa,
  plasma-welcome, ntfs-3g, flatpak-kcm (`kcm_app-permissions`), gtk3 (`gtk-launch`), discover
  (`plasma-discover`); add `plasma-pa`, `flatpak-kcm` and `discover` to depends since the app
  opens their programs].
- `makedepends=(gettext)`; `checkdepends=(python-pyqt6 python-gobject ttf-dejavu tzdata glibc)`;
  tests in `check()` as in kiri-update.
- All paths are unowned by Arch packages; `scripts/build-packages.sh` runs the overlap check.

**Other packages touched** (each its own pkgrel bump):
- `kiri-meta`: depend on `kiri-welcome`.
- `kiri-desktop-defaults`: `plasma-welcomerc` `LastSeenVersion` (§10.2); `mount_options.conf` only if
  Q1 says so.
- `kiri-pacific-defaults`: `_kiri_picker_locales` in post_install and post_upgrade (§7.4).
- `kiri-hwdetect`: `kiri-hwdetect-gui` forwards to `kiri-welcome --page=graphics`; metered guard and
  exit 11 if Q4 is accepted.
- ISO profile: `airootfs/home/live/.config/kiri-welcomerc` (new file; no UPSTREAM-DIFF entry needed).
- Docs: PLAN.md (§5 OnlyOffice size, §11 row, D6 status), USER-GUIDE.md (Welcome window, Windows
  drives, shared folders, getting apps), AI_README.md, BUILD.md, HANDOFF.md.

---

## 15. Test plan

**A. Unit tests** (`check()`, chroot, no network, no display):
1. `cost.decide()`: full matrix (connectivity × NM metered 0–4 × saved answer) → expected dialog.
2. Share parser: ~100 fuzz inputs (`-oProxy`, `..`, control chars, IPv6, ports, UNC paths, macron and
   unicode folder names, `smb://evil@`, empty) → URL or rejection; argv always has `--` before it.
3. Country data: every zone in `/usr/share/zoneinfo`, every locale in glibc `SUPPORTED`, all names in
   the `.pot`; preview formatting for en_NZ / en_AU / fr_FR / en_US; `locale -a` normalisation.
4. `apps.json` schema; reverse-DNS IDs; no duplicates; `needs_unverified` set for Zoom only.
5. NTFS error classifier (dirty / hibernated / unclean vs other).
6. hwdetect `--json` → page state, with fixtures (Intel, AMD, NVIDIA Turing, Maxwell, Kepler, hybrid,
   exit 2, never-synced); exit-code text mapping incl. 11.
7. `flathubfilter` parses `flatpak remotes` output (`verified`, `-`, missing remote).
8. Autostart file content (condition key, OnlyShowIn, no `Terminal=true`); `ShowOnStartup` written
   on finish/close, not when the box is ticked; `--autostart` skip checks with a fake root.
9. **Contract test** against the installed kiri-update in the chroot: `OPEN_PAGES` contains lan,
   mirrors, usb, usb-export, undo, free-space, settings; `net.snapshot`, `net.effective_cost`,
   `apps.summarize`, `uitext.size`, `uitext.about_size`, `uitext.paid_download_warning` importable.
10. **Static allow-list test:** no `shell=True`, `os.system` or `os.popen`; every external program is
    an absolute path from `launch.py`; pkexec appears only as `pkexec /usr/bin/kiri-hwdetect --install
    [--allow-metered]` and `pkexec /usr/lib/kiri-update/kiri-update-admin set-connection-cost UUID
    unlimited|metered`; every launched program is in `depends`.
11. `.pot` is current.
12. Root refusal; the test-fixture override (`KIRI_WELCOME_TEST=1`) is ignored when uid is 0.

**B. Offscreen renders** (`QT_QPA_PLATFORM=offscreen`, fake backend as in kiri-update): every page in
every state (online / metered / unknown / offline; wheel / non-wheel; live; busy; not available;
installed; each first-run step) at 1024×600, 1366×768 and 200%, in English and the pseudo-locale.
PNGs to `docs/test-results/phase7/gui/`. Focus on open, tab order, accessible names on every button.

**C. Builder checks** (real Flathub, temporary user installation, as in the survey): the size plan for
every app in `apps.json` gives non-zero sizes and aborts cleanly; with `--subset=verified` the three
verified apps are visible and Zoom is "Not available".

**D. Plasma VM walkthrough** (offline-installed ISO, Phase 6 harness; log in
`docs/test-results/phase7/vm-tests.md`):
1. First user's first login: exactly one window (no KDE tour); first-run steps work offline; second
   login shows nothing; ticking the box brings it back.
2. A new standard user: shown once; Flatpak install, driver install and time zone change all ask for
   the admin password.
3. Live ISO (UEFI + BIOS): nothing at login; from the menu the banner shows and installs are disabled;
   Orca reads the window (speech entry).
4. `-nic none`: every page opens within 2 s, nothing hangs, offline texts shown.
5. NM `connection.metered yes`: [Install…] shows the paid warning, **Not now** downloads 0 bytes
   (host tap counters). Unknown: the question is asked once; kiri-update agrees afterwards.
6. Wheel user installs OnlyOffice without a password; non-wheel gets the polkit dialog; cancel
   installs nothing.
7. Connection changes to metered during the download → stop and question.
8. **Measure** the real OnlyOffice download on a fresh PC (en_NZ only); correct PLAN §5.
9. Power-off (`system_reset`) during a Flatpak install → boots; retry finishes.
10. D4 switch as wheel: a password is asked (T-SEC-4); Zoom row and Discover (after restart) follow;
    upgrade and reinstall of kiri-desktop-defaults keep the admin's choice.
11. Country picker: Samoa → `timedatectl` Pacific/Apia and `/etc/locale.conf` en_NZ; Kiribati zone
    choice; New Caledonia formats-only; cancel → nothing changed; an ungenerated locale is greyed.
12. Shared folder against a Samba VM (`\\srv\pub`): Dolphin opens, asks, remembers.
13. Graphics page: QEMU std/virtio VGA → "nothing to do"; NVIDIA paths via JSON fixtures; real NVIDIA
    is Phase 9 hardware.
14. kiri-update installing → welcome install and driver buttons show the busy text.
15. Accessibility pass: keyboard only, Orca, 200%, high contrast.

**E. Security (T-SEC):**
1. With no polkit agent, as a non-wheel user: Flatpak install, subset change, SetTimezone, SetLocale
   and hwdetect install are all refused.
2. kiri-welcome refuses `EUID == 0`.
3. If Q4: pkexec fuzz of kiri-hwdetect argument forms (only the two exact forms accepted).
4. Which polkit action `flatpak remote-modify --subset` triggers, and that wheel is asked (R4).

**F. NTFS (T-NTFS, gates release of §8):** a Windows 10/11 evaluation VM with a second disk: (1) Fast
Startup shutdown, (2) hibernate, (3) full shutdown. For each: dirty flag, what ntfs3 does through
udisks (rw / refused / error text), what ntfs-3g does, and whether udisks falls back. Outcome decides
Q1 and the classifier.

**G. Translation (T-I18N):** (1) `.pot` current; (2) pseudo-locale layout; (3) a dummy `rar` .mo with
the user's Plasma language set to it → strings switch.

**Phase 8 CI:** `scripts/check-welcome-apps.py` weekly: each `apps.json` ID returns appstream 200,
verification status unchanged, not EOL, runtime not EOL; fail or open an issue otherwise.

---

## 16. Implementation order (after the owner's answers)

1. ~~Run T-NTFS and T-SEC-4 and the small [verify] checks~~ **Done 2026-12-09** (see
   "Verification results").
2. Package skeleton: single instance, root refusal, home page, first-run steps, autostart rc, live
   detection, gettext + `.pot`, launch allow-list; kiri-desktop-defaults `plasma-welcomerc`; live
   `kiri-welcomerc`. Tests A8, A10–A12, B, D1–D3.
3. Pages that only open existing tools: printers, video calls, shared folders, updates, admin links,
   help.
4. Get more apps (§6) with `cost.py` and the worker; then the D4 switch. Tests A1, A4, A7, C, D5–D10.
5. Graphics page + kiri-hwdetect changes (Q4). Tests A6, E3, D13.
6. Country picker + kiri-pacific-defaults locales (Q2/Q3/Q5). Tests A3, D11.
7. Windows-drive page (T-NTFS done) plus `mount_options.conf` in kiri-desktop-defaults (Q1: yes).
8. kiri-meta dependency; rebuild packages and the ISO; full VM walkthrough; docs (PLAN, USER-GUIDE,
   AI_README, BUILD, HANDOFF); test report in `docs/test-results/phase7/`.

### Docs corrections found by the survey
- PLAN §5: OnlyOffice "about 0.7 GB" → "about 0.95 GB download and 2.4 GB of space on a new PC"
  (measured 2026-12-09).
- PLAN §5 / CLAUDE.md Phase 7: Skype is EOL; the official Teams app is delisted; Zoom's Flatpak is
  unverified and hidden under D4.
- PLAN §7: "right-click Share" doesn't work without an `smb.conf` (Q9).
- PLAN D6 is not implemented in the installer (Q14).
- `kiri-desktop-defaults/plasma-welcomerc`: resolve "Phase 7 revisits this" per Q5.
- Builder tidy-up (harmless): stale `/var/lib/pacman/sync/cachyos.files` on `kirios-build`.

---

## Verification results (2026-12-09)

**How:** two fresh overlays of the Phase 6 base `~/kirios-vm/p6/base-uefi.qcow2` (the Phase 5
install plus test users testu (wheel) and student; Plasma 6.8.4, udisks2 2.12.0, ntfs-3g 2026.11.30,
flatpak 1.18.6, polkit 128, linux-lts 6.18.67). VM A had user-mode network and a raw 1 GB file as a
second internal virtio disk; VM B was offline with a USB tablet. Users acted through real logind
sessions without a polkit agent (the Phase 6 `as_user` helper), or through Plasma autologin. The
bases and the Phase 5 disks were not changed; both overlays and the disk image were deleted
afterwards, and no VM is left running. The builder checks ran as the normal user `builder`. Logs:
`docs/test-results/phase7/logs/` (`t-ntfs.log`, `t-ntfs-dirty.log`, `t-sec4-flatpak.log`,
`q16-onlyoffice.log`, `lastseenversion.log`, `locales.log`, `p7-probe.log`); screenshots:
`docs/test-results/phase7/verify/`.

| Item | Result | Design change |
|---|---|---|
| **T-NTFS** (simulated; no Windows VM) | Clean volume: ntfs3, rw. **Dirty flag** (set in `$Volume`): ntfs3 refuses rw with UDisks2's generic "wrong fs type, bad option, bad superblock…" error (the "volume is dirty" text is only in the kernel log); `ro` works. **Hibernated** (`hiberfil.sys` starting with `HIBR`, flag clean): **ntfs3 mounts it read-write** (R1 is real). ntfs-3g: hibernated → mounted read-only by itself, Mount reports success; dirty flag only → rw. testu and student mount internal NTFS (rw and ro) with no password. | Q1 resolved: ship `ntfs_drivers=ntfs,ntfs3`; §8 detects a read-only result after a successful Mount and offers ro for **any** NTFS mount error, not by error words. |
| udisks driver token and fallback | `ntfs` = ntfs-3g via `/usr/bin/mount.ntfs` (`fuseblk`) and gets the `ntfs:ntfs_defaults`; `ntfs-3g` also works but loses those defaults. No fallback to the next driver after a mount error. | §8 item 6 |
| **T-SEC-4** | `flatpak remote-modify --system --subset=…` → helper `ConfigureRemote` → `org.freedesktop.Flatpak.configure-remote` (auth_admin_keep, not in flatpak's wheel rule). pkcheck: **auth** for testu (wheel) and student. Without an agent both are refused; config unchanged; 0 bytes of network. (`modify-repo` and `appstream-update` are yes for both; `app-install` yes for wheel, auth for student.) | None: the flatpak CLI is used; no pkexec helper (Q7). |
| `--subset=` state | Leaves `xa.subset=` + `xa.subset-is-set=true`; `flatpak remotes` shows `-`. | None (remove-then-install turns the filter on again, as accepted in Q7). |
| `pacman -Sp` as a user | Works without root and while `db.lck` is held; lists dependencies; cached files print size 0 and `file://`; no sync DB → "target not found", exit 1. | §5.5: just sum `%s`. |
| Size-check data (fresh PC) | 1.0 MB for the first app, about 20 KB after. | No extra question on metered links. |
| Appstream refresh (fresh PC) | 36 MB (42 s, 82 MB on disk), then 40 KB–1 MB. No password for either user. | Keep "skip on metered/unknown" (§5.6). |
| **Q16 OnlyOffice measured** | Fresh PC: **939 MB downloaded**, **2.38 GB** on disk (size check said up to 1,366 MB / 4.3 GB; the Locale extension accounts for most of the difference). | §6.5; PLAN §5 → about 0.95 GB / 2.4 GB. |
| R8 power cut during a Flatpak install | Cut at 308 MB: the VM booted; 3 of 6 refs were already installed; the retry downloaded 631 MB and finished (exit 0). | None (D9 still runs on the built app). |
| `LastSeenVersion` in `/etc/xdg` | Honoured: no KDE tour for a new user; control user without it got the tour; older value + `ShowUpdatePage=false` stays silent. | None (§10.2). |
| New user's Plasma locale | Plasma writes `[Formats] LANG=<system LANG>` at first sign-in and that LANG then wins; `LC_*` from `/etc/locale.conf` still pass through. | §7.3: SetLocale passes LANG **and all LC_\***; "own formats" = `[Formats]` keys other than LANG. |
| LibreOffice paper | Stays A4 with `LC_PAPER=en_US.UTF-8` (`/etc/papersize` = a4 wins). | §7.3 item 6 corrected. |
| Picker locales | Exact `locale.gen` names found; `locale-gen` 9 s; locale-archive +35 KiB. | None (§7.4). |
| T-I18N-3 (`rar`) | `plasma-localerc [Translations] LANGUAGE=rar:en_NZ` reaches the session; Python gettext picks `rar`. Whether the Region & Language page can offer `rar` is not shown. | §12 note; decide when a `rar.po` exists (Q17). |
| Video calls | `https://app.zoom.us/wc` answers 200; `kcm_pulseaudio` exists. | None. |
| Package names (§14) | All exist in core/extra. | Add `plasma-pa`, `flatpak-kcm`, `discover` to depends. |
| kiri-update status for step 4 | `/run/kiri-update/status.json` + `plan.json`, read via `kiri_update.uimodel`. | §4.1 note. |
| Still [verify] | Real Windows Fast Startup disk (§15 F, hardware); `smb://` listing Windows PCs (D12); Discover's reaction to the filter switch (D10); CUPS and `LC_PAPER`. | — |

---

## 17. Open questions for the owner (recommended answer in bold)

**Owner answers (2026-12-09):** Q12 app list as designed (OnlyOffice, Portal for Teams marked unofficial, ZapZap marked "uses WhatsApp Web", Zoom only when verified-only is off); Q8 vendor printer drivers: explanation and vendor links only in v1; Q15 the window opens at first sign-in only, with an opt-in "Show at every sign-in" tick box. All other questions use the recommended (bold) answer.

1. **Q1 NTFS driver.** Prefer ntfs-3g over ntfs3 for Windows drives? **Only if T-NTFS shows ntfs3
   mounts a Fast-Startup/hibernated drive read-write; then ship `ntfs_drivers=ntfs,ntfs3`.
   Otherwise keep ntfs3 plus the read-only offer.**
2. **Q2 Locales for the picker.** **(a) Pre-generate the Pacific locales in kiri-pacific-defaults, also
   on upgrade (§7.4)**, or (b) a new root helper that runs locale-gen on demand.
3. **Q3 Country table** (§7.1) and default locales en_NZ/en_AU/fr_FR/en_US, native locales as second
   choices. **Approve as listed.**
4. **Q4 Graphics driver on mobile data.** **Yes: root-side guard in kiri-hwdetect (`--install` refuses
   with exit 11 on metered/unknown unless `--install --allow-metered`), plus the size/metered page in
   kiri-welcome; kiri-hwdetect-gui forwards to it.**
5. **Q5 KDE's tour and French territories.** **Suppress KDE's tour (`LastSeenVersion`), keep it one
   click away. For New Caledonia, French Polynesia and Wallis and Futuna: French formats with an
   English desktop by default, "Use French for everything" as an option.**
6. **Q6 Time zone/locale password.** **Keep the admin password for everyone** (shared PCs); no polkit
   rule relaxing timedated/localed.
7. **Q7 Flathub verified-only switch.** **Use the flatpak CLI with polkit's `configure-remote` prompt if
   T-SEC-4 confirms wheel is asked (else a fixed pkexec verb); respect the admin's choice on upgrade
   and reinstall; accept that only remove-then-install turns verified-only back on.**
8. **Q8 Vendor printer drivers.** **v1: explanations and vendor links only.** Later: build drivers whose
   licence allows redistribution into `[kiri]`, per vendor (which brands matter most locally?).
9. **Q9 Sharing folders from a kiriOS PC.** **Defer to after v1** (needs `smb.conf` with usershares and
   an admin-only firewall switch); remove "right-click Share" from PLAN §7 for v1.
10. **Q10 Help.** **Ship an offline HTML copy of USER-GUIDE.md in kiri-branding** and open it from Help.
11. **Q11 Code sharing.** **Import `kiri_update.net`, `apps.summarize` and `uitext.size/about_size`
    directly**, with the versioned depend and the contract test.
12. **Q12 App list.** **OnlyOffice, Portal for Teams (unofficial), ZapZap (WhatsApp Web); Zoom only
    when the admin switch is off, marked "not checked by Flathub".** Add Telegram (verified)? Owner's
    call; recommended no until someone asks.
13. **Q13 "Install later" queue.** **Not in v1** (hidden background downloads contradict "ask first").
14. **Q14 D6 runtime preinstall.** **Drop D6 for v1** and rely on the welcome app's sized install;
    revisit after measuring the real OnlyOffice download (it would add ~1 GB to a 4.28 GB ISO).
15. **Q15 Showing at sign-in.** **Once per user**; the user can tick "Show this window when I sign in".
16. **Q16 Data for measuring.** **Yes, spend about 1–1.5 GB once** on a real OnlyOffice install in a VM
    to correct PLAN §5.
17. **Q17 Cook Islands Māori.** Who translates, and is `rar` the right code? **Use `rar` and a native
    speaker; keep English until a reviewed `rar.po` exists.**
