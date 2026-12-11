# Phase 6 design: `kiri-update`, ask-first, low-data updates that survive a power cut

**Status (2026-12-09):** implemented and tested, awaiting the owner's OK (kiri-update 2026.12.09-15 with the review fixes in docs/test-results/phase6/review-15.md, test key only; evidence and the results of every test in docs/test-results/phase6/README.md; what is still untested: docs/PLAN.md §11 Phase 6 row). The text below is the design as
written 2026-12-08 after the owner approved Phase 5. This combines three
independent drafts into one, and was **revised the same day after a review** (37 findings; what was
changed and what was rejected is in "Review notes" at the end). Implementation starts after the
owner answers §14.
**[verified]** means the fact was checked on the `kirios-build` builder (Arch repos, 2026-12-08).
**[verify]** means it must be tested during implementation, before code depends on it.
**[verified 2026-12-09]** means the §13 step 1 checks (builder and throwaway VMs) confirmed it; where
a check refuted or only partly confirmed a fact, the design was changed and the change is listed in
"Verification results (2026-12-09)" just before §14.

---

## 1. Goals

1. **Ask first and show the size.** Nothing downloads without consent, and that includes the update
   check, because one check costs about **9.3 MB** (`extra.db` alone is 9.1 MB [verified]). That is
   the cost when the databases changed upstream; `-Sy` is conditional, so a check where nothing
   changed costs about 15 KB [verified 2026-12-09].
2. **Honour metered connections.** No automatic network use on mobile data or hotspots. The rule is
   enforced by the root helper, not only by the GUI (§5).
3. **Full upgrades only.** Keyrings go first, then a complete `pacman -Su`. Never a partial upgrade.
4. **Survive a power cut.** Download everything first, take a snapshot, then install. If the install
   is cut off, the next boot **starts the pre-update snapshot by itself** and offers a one-click repair.
   **Done-when:** kill the VM mid-update and it still boots, directly or from the previous snapshot.
5. **Pause on Arch news** until the kiriOS maintainers have reviewed it (every news item, not only
   ones that say "manual intervention"; §4.6).
6. **Battery rule:** install only on AC power or above 50 %. Block shutdown and sleep while installing.
7. **Flatpak apps** go through the same updater, with sizes shown. Discover stays on auto-updates off.
8. **Office/school LAN cache** and **update from a USB stick**, each with a GUI path.
9. **Plain English, gettext-ready** (domain `kiri-update`, with plural forms). Cook Islands Māori
   comes from a native speaker later, never machine translation.
10. **Small and boring.** We only add files. No upstream Arch package is changed, and there is no AUR.

### How the drafts' conflicts were settled

| Question | Choice | Why |
|---|---|---|
| GUI toolkit | **PyQt6** (Qt Widgets), standard-library Python for the root side (plus `python-gobject` for libflatpak) | Each Qt rebuild re-downloads 4.1 MiB, against 9.2 MiB plus shiboken6 for PySide6. GPL-3 suits our GPL-3.0-or-later code. QtDBus is included. Phase 7 uses the same stack (§14 Q8) |
| How root work runs | **systemd system units**. Fixed jobs need no arguments; the cost-relevant variants are **template instances** (`@metered`, `@unprotected`) with their own polkit decision; the few verbs that take arguments go through pkexec wrappers that validate them | Logging out, a GUI crash or a Qt/Python upgrade during the install can't kill pacman. Rules such as "not on a metered link" are enforced by root, not by a button |
| Where the new package lists live | A **private staging dbpath**. The real `/var/lib/pacman/sync` changes only inside the install step, and the old copy is put back whenever pacman did not start | `kiri-hwdetect --install` runs `pacman -S` without `-y`, so with this rule it can never cause a partial upgrade. (One draft copied the databases in before downloading. Rejected.) |
| Snapshot | **Our own snapper `pre` snapshot**, with `SNAP_PAC_SKIP=y` on our pacman runs [verified snap-pac 3.0.1] | One pre/post pair per update. snap-pac still covers everything else. `SNAP_PAC_SKIP=y` also skips the post snapshot and prints a "snapper snapshots skipped" warning, which is not an error [verified 2026-12-09] |
| Recovery boot entry | **A generated file, `/boot/grub/kiri-recovery.cfg`**, sourced by `/etc/grub.d/09_kiri_recovery` | Written with tmp + rename and deleted when done, so both steps are atomic. It is copied from the *current* main menu entry, so LUKS, microcode and kernel options match exactly. No grubenv writes. It doesn't depend on `grub-btrfs.cfg`, which is rewritten non-atomically [verified; re-checked 2026-12-09 in grub-btrfs 4.14: the file is renamed to `.bkp` for the whole scan and then rewritten in place with `cat`] |
| After a power cut | **Boot the snapshot by default (10 s menu)**, then "Repair and restart" makes it the normal system. Finishing the update then needs no download | One draft repaired the half-updated system in place (`--overwrite '*'`). That was rejected as too risky for v1 |
| Making a snapshot permanent | An **atomic subvolume swap** (`exch`, renameat2 RENAME_EXCHANGE; `mv` only as `mv -T --exchange`). **No two-rename fallback** [verified 2026-12-09: works on a mounted `@`, UEFI and BIOS] | GRUB's prefix is `/@/boot/grub`. A moment with no `@` means a GRUB rescue prompt |
| News holds | A **`kiri-update-policy` package** in `[kiri]`: its `provides=` carry a **reviewed-through date** and holds, and a small file carries **declarative remedies**. Read only from the `[kiri]` repo of the signed `kiri.db` | Needs no hosting, and it is signed by the `[kiri]` key. The Arch feed only speeds things up; it is not the authority (it shows only the latest items and is unsigned) |
| Metered default | **Automatic checks only when the connection is explicitly unmetered** (by NetworkManager or by the user's saved answer). The first time a connection's status is unknown or guessed, the user is asked once; the answer is kept by kiri-update, keyed by connection UUID | Pocket Wi-Fi, phone hotspots and prepaid 4G office routers look like ordinary Wi-Fi/Ethernet |
| LAN cache, client side | **`CacheServer` lines in a generated runtime pacman config** (`/run/kiri-update/pacman.conf`). `/etc/pacman.conf` is not changed. A cache that hands out bad files is dropped for the day and the files are fetched from the mirror | CacheServer is never used for databases and isn't dropped on a 404 [verified]. A laptop away from the office never waits on a dead cache |
| Mirror ranking | Reflector status plus `lastsync` plus `core.db` from the top 4. **Never `--sort rate`** | About 1 MB instead of a database download from every mirror |
| "Only security & drivers" button | **Dropped.** Instead there are **System** and **Apps** tick boxes and **Download now, install later** | On Arch it would be a partial upgrade. Owner to confirm (§14 Q1) |

---

## 2. Components and files

### 2.1 `kiri-update` (rewrite of the placeholder; `arch=any`)

`depends=(python python-pyqt6 python-gobject pyalpm pacman pacman-contrib snapper snap-pac grub grub-btrfs
btrfs-progs util-linux upower networkmanager polkit systemd flatpak reflector avahi kiri-keyring
kiri-update-policy)`. All of these are in core/extra [verified]. On top of what installed systems
already have, this adds only `python-pyqt6` plus `-sip` (about 26 MiB installed, 4.1 MiB to
download); `python-gobject` is small. The `flatpak` package ships `Flatpak-1.0.typelib` (GObject
introspection for libflatpak) and itself depends on `python-gobject`, so no extra typelib package is
needed [verified 2026-12-09, flatpak 1:1.18.6-1]. `pyalpm` (extra) is added for the prepare-only
conflict check (§4.2).

| Path | Purpose |
|---|---|
| `/usr/bin/kiri-update` | GUI (window) and `--tray-if-needed` (exits at once when nothing needs attention). `--page=lan\|usb\|mirrors` is for the Phase 7 welcome app |
| `/usr/lib/kiri-update/kiri-update-helper` | Root entry point. Verbs: `check`, `autocheck-allowed`, `download`, `install`, `apps`, `finish` (internal re-exec), `restore`, `boot`, `not-metered`. Refuses unless `EUID=0`. It also refuses when `INVOCATION_ID` is unset, **only as a guard against IT staff running it by hand in a terminal**; this is not a security boundary (any root process can set it). Security comes from root-owned files, unit names and polkit |
| `/usr/lib/kiri-update/kiri-update-mark-stale` | Tiny separate script for the alpm hook: needs no `INVOCATION_ID`, takes **no lock**, only atomically creates `/var/lib/kiri-update/plan.stale`. Runs fine from a terminal pacman and inside our own install transaction |
| `/usr/lib/kiri-update/kiri-update-admin` | pkexec target with validated arguments: `undo N`, `set KEY VALUE` (allow-listed keys only, §9), `set-protected KEY VALUE` (feed URL, `nonadmin_can_install`), `lan-cache …`, `cache-server on\|off CONNECTION-UUID`, `rank-mirrors`, `usb-import DIR`, `free-space LEVEL`, `set-connection-cost UUID unlimited\|metered` |
| `/usr/lib/kiri-update/kiri_update/*.py` | Shared code: state, plan, news, policy, power, net, grubrecovery, restore, lan, usb, checks, flatpakplan, locks. It lives outside site-packages, so a Python minor bump doesn't strand it |
| `/usr/lib/systemd/system/kiri-update-check.service` and `kiri-update-check@metered.service` (template `kiri-update-check@.service`) | Check started by the user (the GUI has already shown the size). The plain unit **refuses on a metered or unknown connection**; the `@metered` instance is the explicit "Check now anyway" (§5, §9) |
| `kiri-update-autocheck.service` + `.timer` | Timer: `OnBootSec=20min`, `OnUnitActiveSec=6h`, `RandomizedDelaySec=1h`. Service: `ExecCondition=helper autocheck-allowed` (§5), then `check --auto` |
| `kiri-update-download.service` and `kiri-update-download@metered.service` | Same metered split as check. `KillMode=control-group`, **`KillSignal=SIGINT`**, `TimeoutStopSec=60` (pacman 7.1 shuts down cleanly only on SIGINT/SIGHUP [verified: SIGTERM leaves `db.lck`]). SIGINT must reach the **whole cgroup**, including the `DownloadUser=alpm` child: SIGINT to the root parent alone is ignored during a download, and SIGTERM to the parent alone leaves an orphan child still downloading [verified 2026-12-09]. With SIGINT the partial file is kept and resumed next time (§4.3 step 8). The user may stop it, because a download changes nothing |
| `kiri-update-install.service` and `kiri-update-install@unprotected.service` | `KillMode=mixed`, `TimeoutStopSec=infinity`, `RefuseManualStop=yes`. Runs under `systemd-inhibit`. On a system without snapshots (ext4) only the `@unprotected` instance runs (the "second click") |
| `kiri-update-apps.service` | Apps-only update (Flatpak pull + deploy), for when System is unticked or held. Same polkit rule as install. Also `KillSignal=SIGINT` |
| `kiri-update-restore.service` | No arguments. Restores the snapshot recorded in the journal (or named by `kiri.safe=1` on the cmdline), **only in the states listed in §8.3**; otherwise exits non-zero and changes nothing |
| `kiri-update-boot.service` | Oneshot, `After=local-fs.target`, `Before=display-manager.service`. Records the boot mode, clears stale locks and `download-*` dirs, tidies interrupted pre-pacman steps. Never runs pacman |
| `/usr/lib/systemd/system-generators/kiri-update-safe-generator` | **Needed** [verified 2026-12-09, UEFI and BIOS]: `systemd-remount-fs` fails on the overlay root of a snapshot boot ("overlay: No changes allowed in reconfigure", exit 32), which leaves the system `degraded`. When the cmdline has `kiri.safe=1`, mask `systemd-remount-fs.service` for that boot (symlink to `/dev/null` in the generator's early dir). Does nothing otherwise. Tested: safety boot then reaches `running` with `systemctl --failed` empty; normal boots are unaffected |
| all units | `ConditionPathExists=!/run/archiso`, so nothing runs in the live session |
| `/usr/lib/systemd/system-preset/50-kiri-update.preset` | Enables the autocheck timer and the boot service |
| `/usr/lib/systemd/user/kiri-update-notify.path` + `.service` | `PathChanged=/var/lib/kiri-update/notify` starts the tray in the session (enabled with `systemctl --global enable` in `.install`) |
| `/etc/xdg/autostart/org.kirios.Update.tray.desktop` | `kiri-update --tray-if-needed` at login |
| `/usr/share/applications/org.kirios.Update.desktop` | Menu entry "Updates". Keywords: update; upgrade; undo; rollback; usb |
| `/usr/share/polkit-1/actions/org.kirios.update.policy`, `/usr/share/polkit-1/rules.d/50-kiri-update.rules` | §9 |
| `/etc/grub.d/09_kiri_recovery` | Static: `if [ -f "${prefix}/kiri-recovery.cfg" ]; then source "${prefix}/kiri-recovery.cfg"; fi`. It is a new file, so no Arch file is edited |
| `/usr/share/libalpm/hooks/zz-kiri-update-record.hook` | PostTransaction → `kiri-update-mark-stale`. When IT staff run pacman by hand, the next check recomputes the plan |
| `/usr/lib/systemd/system/archlinux-keyring-wkd-sync.service.d/50-kiri-metered.conf` | `ExecCondition=helper not-metered`. Arch's weekly key refresh is skipped on metered links (§14 Q7) |
| `/etc/kiri/update.conf` (backup=) | Settings, §5 |
| `/usr/lib/tmpfiles.d/kiri-update.conf` | Creates `/var/lib/kiri-update` (0700), `/run/kiri-update` (0755), and **`/var/cache/kiri-update`, `/var/cache/kiri-update/db`, `/var/cache/kiri-update/db/sync` as 0755 root:root**. pacman 7.1 downloads as `DownloadUser = alpm` into a `download-XXXX` dir inside `<dbpath>/sync` and the cachedir, so every parent must be searchable by `alpm` [verified: a 0700 parent fails with "Permission denied" / "failed to synchronize all databases"; 0755 works]. Preflight also runs `runuser -u alpm -- test -x $S/sync` and reports a clear error if it fails |
| `po/kiri-update.pot` (source tree) | gettext template (with plural forms, §3) |

### 2.2 `kiri-update-policy` (new, tiny, `[kiri]` only)

An otherwise empty package. Its `provides=` carry the maintainers' decisions:
- `kiri-news-reviewed-at=YYYYMMDD.HHMM` (UTC): every Arch news item published up to this moment has
  been reviewed. Items published later hold the system update (§4.6), even on the same day.
  `kiri-news-reviewed=YYYYMMDD` carries the same review as a bare date for kiri-update -14 and older;
  from -15 a bare date means 00:00 UTC of that day (fix for the "same-day gap", 2026-12-09).
- `kiri-news-hold-<arch-news-slug>`: a reviewed item that still needs a fix; held until removed.
- `kiri-hold-system`: a fleet-wide brake for a bad Arch push.

It also ships one data file, `/usr/share/kiri-update-policy/remedies.json`: **declarative,
allow-listed** fixes for news items that a `[kiri]` package can't fix (§4.4 "Remedies"). Nothing in
it is executed as shell.

The updater reads the policy **only from the `[kiri]` repo**: `pacman -Si --dbpath $S
kiri/kiri-update-policy`, and the parser checks that the `Repository` field is `kiri`. Arch's
`core`/`extra` databases are unsigned (`DatabaseOptional`), so a bad mirror or a tampered USB stick
could add a fake `kiri-update-policy` to them. Any `kiri-*` name found in `core` or `extra` is
ignored and logged as a warning ("a package list contains a kiriOS name it should not have"). For
`remedies.json`, check downloads the policy package itself (a few KB, signature-checked against
`kiri.db`, counted in the data total) and reads the file with `bsdtar` without installing it. To
publish a change, maintainers bump `pkgver` (`docs/UPDATES-MAINTAINERS.md`).

### 2.3 `kiri-cache-server` (new; preinstalled but switched off, §14 Q5)

`depends=(pacoloco avahi firewalld)`. pacoloco 1.9 is in extra [verified]; flexo is not.

| Path | Purpose |
|---|---|
| `/etc/kiri/pacoloco.yaml` (backup=) | `port: 9129`, `cache_dir: /var/cache/pacoloco` (on `@cache`; files land in `<cache_dir>/pkgs/<repo>/`; any other path must be writable by the `pacoloco` user), `purge_files_after: 5184000` (seconds, 60 days), no `prefetch:` section (leaving it out keeps prefetch off). Repos: `archlinux` (NZ/AU/SG URLs from the Pacific mirrorlist) and `kiri`. **The key is `cache_dir`, not `cache_prefix`:** pacoloco ignores unknown keys silently [verified 2026-12-09, pacoloco 1.9] |
| `/usr/lib/systemd/system/pacoloco.service.d/50-kiri.conf` | Points pacoloco at our config: an empty `ExecStart=` line, then `ExecStart=/usr/bin/pacoloco -config /etc/kiri/pacoloco.yaml`. pacoloco has a `-config` flag and no environment variable [verified 2026-12-09]. The upstream `/etc/pacoloco.yaml` is never edited |
| `/usr/lib/firewalld/services/kiri-cache.xml` | 9129/tcp |
| `/usr/lib/firewalld/zones/kiri-office.xml` | A **separate zone** (same rules as our default `kiri` zone, plus the `kiri-cache` service, with the source limited to the local subnet). Only the office connection the admin picks is put in this zone. The shipped `kiri` zone is never changed with `--permanent` |
| `/usr/lib/NetworkManager/dispatcher.d/50-kiri-cache-server` | Stops pacoloco while the server's own primary connection is metered, and starts it again when it isn't |
| `/usr/share/kiri-cache-server/kiri-cache.service` | Avahi `_kiri-cache._tcp` on 9129, TXT `uplink=unlimited` only if the admin ticked "This office's internet is unlimited". Copied into `/etc/avahi/services/` only while the server is on |

### 2.4 Small changes to existing project files

- `pkgs/kiri-meta`: add `kiri-update-policy` and `kiri-cache-server`.
- `pkgs/kiri-calamares-config/kiri-snapper`: nothing new for news (the policy package on the ISO
  carries the reviewed-through date, so news from before the install never blocks).
- `pkgs/kiri-calamares-config/grubcfg.conf`: `GRUB_BTRFS_SUBMENUNAME="kiriOS safety copies"` (`41_snapshots-btrfs` reads `/etc/default/grub` [verified; re-checked 2026-12-09 in grub-btrfs 4.14: it is sourced after `/etc/default/grub-btrfs/config`, so it wins]).
- `pkgs/kiri-hwdetect/kiri-hwdetect`: `--install` gives a plain message when there are no sync databases (fresh offline install: "Connect to the internet and install updates first"), refuses while `/run/kiri-update/lock` is held, and **refuses while the kiri-update journal is in any phase other than `done`/none** ("Finish or repair the last update first"). That closes the "new sync DBs, old local DB" window after an interrupted install.
- Docs: USER-GUIDE (updating, metered, going back, USB, office cache), `UPDATES-MAINTAINERS.md` (news triage, reviewed-through date, holds, remedies), BUILD (test script), UPSTREAM-DIFF (no upstream file is edited; note the grub.d file, the generator, the drop-ins and the hooks), PLAN §7 and §9, AI_README, HANDOFF.
- No change to `/etc/pacman.conf`, `kiri-desktop-defaults` or `kiri-live-overrides`.

---

## 3. User flow and UI text

**Translation rules.** All GUI strings go through `_()`; anything with a count uses `ngettext`
("37 updates", "12 of 37", "4 programs missing"). Dates, sizes and numbers are formatted by the GUI
with `QLocale`. **The root helper never builds sentences:** it returns codes, numbers, package names
and ISO dates in JSON (it runs with `LC_ALL=C`), and the GUI turns them into text. Strings outside
the GUI:

| String | How it is translated |
|---|---|
| `systemd-inhibit --why` (shown in Plasma's logout dialog) | The helper picks it with gettext under the locale from `/etc/locale.conf` (`LANG`), not `LC_ALL=C` |
| polkit action messages | `gettext-domain` annotation in `org.kirios.update.policy` (polkit translates at request time) |
| GRUB menu title "kiriOS safety copy (from before the update)" | Stays English on purpose (GRUB has no locale here; the boot menu must be readable before the system starts) |
| Tray notifications, the "Is this connection unlimited?" question | GUI side, normal gettext |

The tray icon appears only when something needs attention.

**Background check found updates** (notification and tray):
> **Updates are ready**
> 37 updates, about 450 MB to download. Click to see them.

**Updates window:**
```
Updates are ready                                   Connected to: Office Wi-Fi (unlimited) [Change]

[x] System updates (37)                about 412 MB     Needs a restart (new Linux kernel)
[x] App updates (2)                    about 38 MB
----------------------------------------------------
Total download: about 450 MB.  Updates used 1.1 GB this month.

[ Download and install ]  [ Download only ]  [ Not now ]          What will change?
```
- "System updates" is all-or-nothing. Apps can be unticked on their own, and Apps can be updated on
  their own (System unticked or held) through `kiri-update-apps.service`.
- "What will change?" lists `firefox 160.0 → 161.0.1  (63 MB)`, plus new packages, and **packages
  that will be removed or replaced** ("old-name will be replaced by new-name").
- A plan older than 3 days shows: "This list is from Tuesday. Check again (about 10 MB)?"

**Warnings, shown only when they apply:**
- Metered: "You are on mobile data or a hotspot. Downloading 450 MB could cost money." **[Download anyway] [Wait for a free connection]** ("Download anyway" starts `kiri-update-download@metered`.)
- Unknown connection, asked once: "Is this internet connection unlimited?" **[Unlimited data] [Prepaid / pay per MB]**
- Before a manual check on a metered link: "Checking for updates downloads about 10 MB." **[Check now] [Not now]** ("Check now" starts `kiri-update-check@metered`.)
- Battery: "Please plug in the charger. The battery is at 34 %. Installing needs the charger or more than 50 % battery." Install stays disabled until UPower reports a change.
- Disk: "There is not enough free space. The update needs 4.1 GB and only 2.0 GB is free." **[Free up space]** lists what it would remove and how much each frees: "Older update backups (these can't be brought back): 1.4 GB", "Older downloaded files: 0.6 GB". Removing backups needs the admin password.
- No btrfs (ext4 install): "This computer has no automatic backups. If the power goes off during the update, it may not start again." Install needs AC power and a second click (which starts `kiri-update-install@unprotected`).
- Clock wrong: "The computer's date and time are wrong, so updates cannot be checked safely." **[Open Date & Time settings]**

**Install confirmation:**
> Installing takes about 10–30 minutes. **Keep the computer switched on and don't close the lid.**
> If the power goes off, kiriOS will start the copy saved before the update. **[Install now] [Later]**

**Progress:** "Downloading – 212 of 450 MB" (**[Stop]**: "Stopped. Nothing on your computer was
changed. What was downloaded is kept for next time."), then "Making a safety copy", then "Installing
12 of 37. Do not switch off the computer.", then "Checking that everything works". Closing the window
doesn't stop anything; the tray tooltip keeps showing progress.

**Done:** "All updates are installed. Restart the computer to finish. Save your work first."
**[Restart now] [Later]**

**Download paused:** "Download paused: you are now on a different connection (Digicel 4G, pay per MB).
Continue on this connection?"

**Hold (news or fleet hold):**
> **This system update has to wait.** Arch Linux announced a change, or published updates, that the
> kiriOS team has not checked yet. Nothing was changed. Your apps can still be updated.
> **[Update apps only] [OK] [Read the notice]**

**Download failed:** "The updates could not be downloaded. Nothing on your computer was changed. The
internet connection stopped." **[Try again] [Close] [Details for IT support]**

**Office cache gave bad files** (Details for IT support / Settings page): "The office update cache gave
damaged files today. kiriOS downloaded them from the internet instead and will not use the cache until
tomorrow."

**Needs a maintainer** (conflict before commit): "This update needs a fix from the kiriOS team. Your
computer is safe. kiriOS will try again in a few days."

**Keys out of date:** "This computer has been offline for a long time and its security keys need
refreshing. Connect to the internet and press Try again. If it still fails, ask IT support."

**After a power cut (booted the safety copy):**
> **Your computer started from the safety copy.** The last update did not finish, probably because the
> power went off. Your computer is running as it was before the update (Tuesday 9 December, 10:14).
> Your documents are fine.
> **[Repair and restart (recommended)] [Not now]**
> *Until you repair, changes to programs and settings (for example new Wi-Fi passwords) are not kept.
> Documents are kept.*

After the restart: "Your computer is repaired. The update can be finished now with no download."
**[Finish the update] [Later]** (the normal flow, showing "0 MB to download").

**Check failed after install** (for example the NVIDIA driver didn't build for the new kernel):
> **The update did not finish properly. Do not restart yet.** kiriOS can put the computer back to how it
> was before the update. **[Put it back (recommended)] [Details for IT support]**

If the user restarts anyway, the recovery entry is still in place, so the safety copy starts.

**Normal system started by hand after an interrupted update:** "The last update did not finish. kiriOS
can put the computer back to how it was before the update." **[Put it back (recommended)]**

**Older snapshot picked by hand from "kiriOS safety copies":** "You started an older version of kiriOS
(from 2 December)." **[Keep using this version]** (admin) **[Restart normally]**

**Up to date / Settings** (menu entry "Updates"):
```
Your computer is up to date. Last checked: Tuesday 9 December.   [ Check now ]
… Undo the last update · Update from a USB stick · Make an update USB stick · Free up space · Settings
Settings (admin):
  Check for updates:  (•) Once a week  ( ) Every day  ( ) Only when I click "Check now"
                      Never checks by itself on mobile data or hotspots.
  This connection (Office Wi-Fi):  (•) Unlimited  ( ) Prepaid / pay per MB
  Office update cache: (•) Find automatically  ( ) Off  ( ) Use this address [________] [Test]
  [ ] This computer is the office update cache, on connection [Office LAN ▾]
      [ ] This office's internet is unlimited          Data used by the cache this month: 3.2 GB
  [ Find a faster download server ]  (uses about 1 MB)
```

---

## 4. Backend steps, in exact order

Throughout: `S=/var/cache/kiri-update/db` is the staging dbpath, on `@cache`, so no snapshot or
restore touches it. `G=/run/kiri-update/pacman.conf` is `/etc/pacman.conf`, plus CacheServer lines
when an office cache is in use (§6), plus `ParallelDownloads` from update.conf (§5). Every command
runs with `LC_ALL=C` and argument lists, plus `--noprogressbar --color never`. A `flock
/run/kiri-update/lock` is held by every stage (not by `kiri-update-mark-stale`).

**Locks.** pacman puts its lock at `<dbpath>/db.lck`, so runs with `--dbpath $S` lock `$S/db.lck`,
not the real one.
- `$S/db.lck`: only kiri-update uses `$S`. While holding our flock, any `$S/db.lck` is stale by
  definition and is removed at the start of check, download and import.
- **Real `/var/lib/pacman/db.lck`:** check and download read the real local DB (through the `$S/local`
  symlink) and write `/var/cache/pacman/pkg`, so they **also create the real `db.lck` themselves**
  (`O_CREAT|O_EXCL`, fd kept open, removed at the end, also from the SIGINT handler). This keeps
  IT staff's pacman and kiri-hwdetect out while we work; they get pacman's normal "unable to lock
  database" message for the length of the download.
- **Stale real lock rule** (preflight): the lock is stale when **no process has it open** (scan
  `/proc/*/fd`) **and** no `pacman` process is running, whatever its mtime. No `btime` comparison,
  because clocks on second-hand PCs with dead CMOS batteries jump after boot. libalpm keeps the lock
  fd open from `trans_init` until release, and the `DownloadUser=alpm` download child inherits it
  [verified 2026-12-09]. So an orphaned download child (left by a SIGTERM to the parent) still counts
  as a holder. "No `pacman` process" means a process named `pacman` owned by **any** user, including
  `alpm`.
- **At boot** (`kiri-update-boot`, before the display manager, when nothing can be running pacman):
  remove `/var/lib/pacman/db.lck` and `$S/db.lck` unconditionally, and remove leftover
  `download-*` dirs in `$S/sync`, `/var/lib/pacman/sync` and `/var/cache/pacman/pkg` [verified: the
  builder has 7 and more than 13 of these; a SIGTERM test left `download-174Bno`]. **Keep** top-level
  `*.pkg.tar.zst.part` files in `/var/cache/pacman/pkg`: after a SIGINT they are the resume state
  (§4.3 step 8) [verified 2026-12-09]. Even a successful `-Sw` leaves an empty `download-*` dir, so
  download also removes them at the start of every run.

**State.** `/var/lib/kiri-update/{state.json,plan.json,plan.stale,notify,connections.json,news/}`
live on `@` and are rolled back along with the system. `/var/log/kiri-update/journal.json` and
`kiri-update.log` live on `@log` and survive a rollback. `/run/kiri-update/progress.json` is on tmpfs.
Every write is tmp + fsync + rename + fsync of the directory.

### 4.1 Preflight (every stage)
1. **Our lock.** If it is held: "An update is already running".
2. **pacman's locks.** Remove `$S/db.lck`. For the real `db.lck`, apply the stale rule above. If it is
   really in use: "Another installation is running. Try again in a few minutes."
3. **Clock.** Refuse if the time is earlier than the newest `BuildDate` of the installed packages.
4. **Network** (check and download only). NetworkManager `Metered` and `Connectivity`, read with
   `busctl --json=short get-property`, combined with the saved answer for the connection UUID (§5).
   **The plain units refuse** (exit code `metered`, 0 bytes used) when the result is metered or
   unknown; only the `@metered` instances go ahead.
5. **Power** (install, apps and restore). UPower `OnBattery` false, or DisplayDevice `Percentage > 50`.
6. **Disk** (download and install; skipped on an overlay root, see 7).
   - A pre snapshot pins every old file, so **upgrading frees nothing until the snapshot is deleted**.
     `btrfs filesystem usage -b /` "Free (estimated)" must be at least: what is left to download,
     **plus the full installed size of every package that will be upgraded or newly installed (not
     the difference)**, plus 1.5 GiB, plus 1 GiB more if the plan includes a kernel (initramfs and
     fallback). Installed sizes come from `pacman --dbpath $S -Si` ("Installed Size") for the plan's
     packages. Compression only counts as a bonus, never in the check.
   - If not: offer Free up space (§4.8), which shows the size of each item against this number.
7. **Filesystem and boot mode.**
   - Boot mode comes from `/proc/cmdline` (`rootflags=subvol=@snapshots/N/snapshot`, `kiri.safe=1`),
     **not** from `findmnt`: a snapshot boot runs on an overlay root, where `FSROOT` is `/`.
   - On an overlay root (snapshot boot) only `restore` runs; the disk check is skipped and
     `btrfs`/`snapper` are run against the top-level mount, never against `/`.
   - If `/` is not btrfs or there is no snapper `root` config, the run is "unprotected": no snapshot,
     only `kiri-update-install@unprotected` may install, and the stricter warning applies.
8. **Kernel files GRUB can read** (install only, before the snapshot). For every `/boot/vmlinuz-*`:
   if it is sparse (`blocks × blocksize < size`; the GRUB 2.16 btrfs-hole issue from Phase 4),
   rewrite it with `cp --sparse=never` + rename, then `btrfs filesystem sync /`. This covers kernels
   that IT staff or kiri-hwdetect installed with plain pacman, so snapshot N always holds a kernel
   the recovery entry can boot.

### 4.2 `check` (as root; the system's pacman state is not changed)
```
install -d -m 0755 $S/sync; ln -sfn /var/lib/pacman/local $S/local
[first run] cp -p /var/lib/pacman/sync/*.db* $S/sync/          # kept mtimes → unchanged DBs not re-fetched [verified 2026-12-09]; -p is REQUIRED
pacman --config $G --dbpath $S --logfile /dev/null -Sy
pacman --config $G --dbpath $S -Sup --print-format '%r|%n|%v|%s|%l'   # full plan incl. new deps (%l = file location)
prepare-only pyalpm transaction on $S (sysupgrade + prepare + release, never commit)   # conflicts, see below
pacman --dbpath $S -Qu                                          # old → new versions
removals: local package set − (packages kept after the plan)    # see below
pacman --config $G --dbpath $S -Si kiri/kiri-update-policy       # Repository must be "kiri"
policy package download (few KB) → remedies.json
news gate (§4.6)
Flatpak plan (below)
```
- **Download size** is the sum of `%s`. pacman prints `0` and a `file://` URL for files already in
  the cache [verified], so the cache is already left out.
- **Installed size** of every planned package is read for the disk check (§4.1 step 6).
- **Database bytes** are measured from file sizes/sha256 before and after (or by counting
  `response code 200|304` in `--debug` output), and added to the month's data total. Never parse
  "is up to date": pacman prints it only with a TTY progress bar. Even when nothing changed, a check
  costs about 15 KB (304 replies plus two 404s per mirror for the missing `.db.sig` files)
  [verified 2026-12-09]. **`$S/sync` copies must keep mtimes (`cp -p`/`cp -a`):** pacman sends the
  file mtime as If-Modified-Since, so a copy made with plain `cp` (mtime = now) is never refreshed
  until upstream changes again [verified 2026-12-09].
- `keyrings_first = {archlinux-keyring, kiri-keyring} ∩ plan`.
- `restart_needed` is set when the plan touches `linux-lts*`, `*-ucode`, `linux-firmware*`, `systemd*`, `glibc`, `mesa`, `nvidia*`, `qt6-base`, `kwin`, `plasma-workspace` or `dbus*`.
- **Conflicts and questions.** With `--print`, pacman answers every question silently (replacements
  and ignored packages "yes", providers first), so nothing ever appears on stderr. **Neither `-Sup`
  nor `-Sw` checks conflicts at all:** both exit 0 with both conflicting packages in the list; only
  a real prepare does [verified 2026-12-09; this refutes the earlier "non-zero exit code" rule].
  So conflicts are found with a **prepare-only transaction** through `pyalpm` on `$S` (it locks only
  `$S/db.lck`): `trans_init`, `sysupgrade`, `prepare`, `release`, never `commit`. A conflict that
  prepare reports (and that pacman would not resolve by default, i.e. a "Remove X? [y/N]" question)
  gives `blocked: needs-maintainer` (unless a remedy in the policy covers it, §4.4). **[verify]** how
  pyalpm 0.12 answers the conflict question in a prepare-only run (callback or default). If it can't
  be made to work, conflicts still surface safely at install: `--noconfirm` answers "N", pacman stops
  before any change and §4.4 "pacman fails with nothing changed" applies; only the download was
  wasted. Provider choices are taken as pacman makes them.
- **Removals** (packages that `Replaces=` or conflict resolution will remove) are not in the `%n`
  list. They are found by running the same plan once more with `--debug` and parsing the lines
  `debug: adding '<name>' to remove list` (pacman 7.1 prints no `replacing`/`removing` line;
  replacements also show as `searching for replacements for <name>`) [verified 2026-12-09],
  cross-checked by comparing the local package set with the plan. pyalpm conflict removals produce
  the same line. They are shown under "What will change?".
- **Flatpak plan.** Computed with libflatpak's `FlatpakTransaction` through `python-gobject`, for the
  system installation (and by the GUI for `--user`): add an update for each installed app/runtime,
  connect to the `ready` signal, sum `op.get_download_size()` over **all** operations (this includes
  new runtime branches, new related refs such as Locale and GL extensions, and EOL rebases), then
  return `False` to abort before anything is pulled. Appstream is **not** refreshed during checks;
  the Discover Flatpak-only setup refreshes it on its own when the user opens Discover. Aborting in
  `ready` pulls nothing beyond remote metadata (a few MB on a fresh installation; counted in the data
  total, and it counts against metered links) [verified 2026-12-09]. `run()` then raises
  `FLATPAK_ERROR_ABORTED` (code 4), which means "check complete", not a failure.
  `get_download_size()` is a **maximum** (Locale ops overstate it a lot; existing objects and deltas
  reduce it), so Flatpak sizes are shown as **"up to X"**.
- Writes `plan.json` (with the sha256 of each staged DB and the Flatpak operation list) and touches
  `notify` if the result changed. Removes `plan.stale`.
- **Never writes to `/var/lib/pacman/sync`.**

### 4.3 `download` (the user can stop it; nothing on `@` changes)
1. Recompute `-Sup` against `$S`. The cache may have grown. Remove leftover `download-*` dirs in the
   cachedir.
2. **Staging keyring.** Downloads are checked against a keyring in `$S/gnupg`, never against
   `/etc/pacman.d/gnupg`, so the download step can't import keys into `@`:
   1. Copy `/etc/pacman.d/gnupg` to `$S/gnupg` (`rsync -a --exclude 'S.*'`; 0700 root; it holds the
      local master secret key, and `@cache` is deliberately not snapshotted). `auto-key-locate local`
      and `no-auto-key-retrieve` do **not** stop the lookup (libalpm asks gpgme for WKD/keyserver
      directly; dirmngr `disable-http` doesn't either) [refuted 2026-12-09]. Instead its `gpg.conf`
      gets **`no-autostart`**, and `gpgconf --homedir $S/gnupg --kill dirmngr` runs before every
      `-Sw`. Then a missing key fails with `required key missing from keyring` (exit 1) and no
      network fetch [verified 2026-12-09]. On that error the helper deletes (quarantines) the
      `.pkg.tar.zst`/`.sig` files of this run that were not verified, because pacman leaves them in
      the cache (the real install re-verifies anyway, so this is hygiene, not trust).
   2. `[keyrings_first]` `pacman --config $G --dbpath $S --gpgdir $S/gnupg -Sw --needed --noconfirm
      <only the members of keyrings_first>`.
   3. If a keyring was downloaded: extract its `/usr/share/pacman/keyrings/*` to `$S/keyrings`, then
      in a private mount namespace (`unshare -m sh -c 'mount --make-rprivate / && mount --bind …'`)
      bind-mount `$S/keyrings` over `/usr/share/pacman/keyrings` and run `pacman-key --gpgdir $S/gnupg
      --populate`. (pacman-key has no option for another keyring directory.) populate signs keys
      locally and needs gpg-agent, which `no-autostart` blocks: start it explicitly with `gpgconf
      --homedir $S/gnupg --launch gpg-agent` first, and kill the agent and dirmngr afterwards. The
      host's keyrings dir and `/etc/pacman.d/gnupg` stay unchanged [verified 2026-12-09].
3. `pacman --config $G --dbpath $S --gpgdir $S/gnupg -Suw --noconfirm --logfile /dev/null`. Up to 3
   tries, 30 s apart. This fills `/var/cache/pacman/pkg` with the packages and their `.sig` files and
   checks the signatures against the staging keyring.
   - pacman 7.1 `-Sw` verifies like a normal install. With `--noconfirm`, a package that still fails
     its check **is deleted** (the "corrupted, delete it? [Y/n]" default). With the staging keyring
     that can only happen to a file that is really damaged or forged (a bad mirror or a rogue office
     cache), so deleting it is correct; the helper logs the file name and its source, and the next try
     fetches it again (from the mirror, if it came from the cache; §6).
   - The keyring packages' own signatures are checked against the current keys. If they fail (the PC
     was offline for many months): `keyring-too-old` → "Keys out of date" screen. "Try again" (online,
     not metered unless the user chose `@metered`) runs `archlinux-keyring-wkd-sync` against
     `$S/gnupg` only (with `no-autostart` lifted for that step alone, since it needs dirmngr; then
     restored and dirmngr killed), then retries.
4. Apps (only if ticked): the same `FlatpakTransaction` as in check, set to **no-deploy**, with only
   the planned operations. The GUI does the same for `--user`.
5. Progress = bytes of the plan files in the cache, plus the top-level `<cachedir>/*.part` files
   being resumed, plus the growing files in the **current** run's `download-*` dir (older ones are
   ignored and removed).
6. Every 5 s, compare the primary connection's UUID with the one recorded at the click. If it changed
   and the new connection is metered or unknown: stop (SIGINT) → `paused-connection-changed`.
7. A 404 means the mirror has already replaced that version → `stale`. Offer to check again. Files
   already downloaded are kept.
8. **Resume after SIGINT** [the earlier "no resume" was refuted for SIGINT, 2026-12-09]: on SIGINT
   (to the whole process group/cgroup), pacman moves `<pkg>.part` from its `download-XXXXXX` dir to
   the cachedir root and removes the dir and `db.lck` (exit 130). The next run finds the `.part` and
   continues with an HTTP Range request (`response code 206`); the finished file passes the integrity
   check. After **SIGTERM** (or a power cut) the `.part` stays inside the random dir and is **not**
   reused: those files in flight start again from 0 (up to `ParallelDownloads`, 3 by default). So
   every stop kiri-update makes (Stop button, connection change, unit stop) uses SIGINT to the cgroup,
   and boot cleanup keeps top-level `.part` files (§4 "Locks"). On very poor links the admin can set
   `[download] parallel=1` (§5), so less is lost per power cut.
   **VM test 2026-12-09 (download-stop, kiri-update -11):** with the batched `-Sw` runs under the unit,
   a Stop left **no** `.part` in the cachedir root: pacman exited and its `download-XXXXXX` dir (with
   the batch's finished files and the `.part` in flight) was then deleted by the helper's cleanup, so
   up to one batch was fetched again. Since -12 the helper first moves this plan's finished files,
   their `.sig` and `.part` files from any `download-*` dir to the cachedir root
   (`download.salvage_download_dirs`: regular files only, plan names only, never over an existing
   file, a `.part` only when no finished file exists and it is longer), then removes the dirs.

### 4.4 `install` (no network; under the inhibitor)

The journal phases are written **before** the steps they describe, so after any power cut the journal
always names N whenever a recovery file or a changed system could exist.
```
preflight (incl. power, disk, sparse kernels); news gate again from cache; recomputed -Sup sum must be 0
grep -q kiri-recovery.cfg /boot/grub/grub.cfg || grub-mkconfig -o /boot/grub/grub.cfg
systemctl stop grub-btrfsd.service
journal: {id, phase: snapshotting, started, targets}                         (fsync)
N=$(snapper -c root create --type pre --print-number --cleanup-algorithm number \
      --description "Before update" --userdata "important=yes,kiri=update,kiri-id=<id>")
journal: phase=armed, pre=N                                                   (fsync)
[ -f /boot/grub/grub-btrfs.cfg ] && /etc/grub.d/41_snapshots-btrfs            # submenu now lists N
cp -a /var/lib/pacman/sync /var/lib/kiri-update/sync.bak                     (fsync)
cp -p $S/sync/*.db* /var/lib/pacman/sync/         (tmp + rename each; kiri.db.sig included)
write /boot/grub/kiri-recovery.cfg for N   (tmp, fsync, grub-script-check, rename, fsync dir — §8)
btrfs filesystem sync /                           # snapshot + recovery file are on disk before any change
journal: phase=installing, pacman_log_offset      (fsync)   # last step before pacman
systemd-inhibit --what=shutdown:sleep:idle:handle-power-key:handle-suspend-key:handle-hibernate-key:handle-lid-switch \
  --mode=block --who=kiriOS --why="<translated: Installing updates. Do not switch off the computer.>" sh -c '
    [keyrings_first] SNAP_PAC_SKIP=y pacman -S --needed --noconfirm <keyrings_first members>
    [remedies]       see below
    SNAP_PAC_SKIP=y pacman -Su --noconfirm [--overwrite <remedy globs>]'
journal: phase=installed, pacman_rc
os.execv(helper finish <id>)                       # fresh Python + fresh helper after Python/kiri-update upgrades
```
- **Why this order.** The snapshot comes before the recovery file, so the snapshot never contains the
  file. The recovery file is the last change before pacman, and `installing` is fsynced right before
  pacman starts. So:
  - journal `snapshotting`: maybe an orphan snapshot, nothing else changed;
  - journal `armed`: **pacman has provably not started** (the `installing` write never completed);
    the sync DBs and the recovery file may or may not be in place;
  - journal `installing`/`installed`: anything may have changed.
- The keyring transaction is separate from `-Su`. That is safe: `archlinux-keyring` depends only on
  unversioned `pacman` [verified].
- Progress: the `(n/m) upgrading x` lines from pacman's stdout. Hook lines are shown as "Preparing the system core…".
- **Remedies.** If a held news item has a remedy in `remedies.json` (§2.2) and the maintainers
  cleared it with that remedy, the helper applies it inside this protected window. Allowed, typed
  operations only:
  - `overwrite`: absolute globs (no bare `*`, no `..`, under `/usr`, `/etc` or `/opt`), passed as
    `--overwrite` to the `-Su` run;
  - `remove-then-install`: `pacman -Rdd --noconfirm <pkg>` immediately followed by the `-Su` run that
    installs its replacement (both must be in the plan or the local DB; names validated);
  - `restart-needed`: forces `restart_needed`.
  Nothing else; no shell, no paths outside the list. A remedy runs only when the news item it names
  is held and the policy marks it cleared-with-remedy.
- **pacman fails with nothing changed** (in-process, so `pacman.log` is reliable: no `[ALPM]
  transaction started` after the log offset, **and** `/var/lib/pacman/local` matches snapshot N's
  local DB, names and versions):
  1. Put `sync.bak` back.
  2. Delete `kiri-recovery.cfg` (+ `btrfs filesystem sync`), then snapshot N.
  3. Start `grub-btrfsd` again. Journal `aborted`.
  4. Show the "Needs a maintainer" or "Download failed" screen.

  `--noconfirm` answers conflict questions with their default ("N"), so pacman stops before making any change.
  **File conflicts** ("exists in filesystem") are not seen by the prepare-only check (libalpm checks
  files only at commit), so they always surface here. When the plan has `keyrings_first`, the keyring
  transaction has already run, so the whole-install test above says "changed". Since -12 (VM test
  remedy, 2026-12-09) the helper also remembers where each step started: if every earlier step was
  the keyring `-S` and the failed step itself changed nothing (no `transaction started` since it began,
  local DB as before it), it is treated as nothing changed (`keyrings_updated: true`, the newer
  keyring is kept: it depends only on `pacman`). After a `-Rdd` remedy step it stays "changed".
- **pacman fails after making changes:** the recovery file stays → screen "The update did not finish properly".

### 4.5 `finish` (checks; nothing is trusted from pacman's exit code alone)
1. `pacman -Qu` against the real sync DBs is empty, and `pacman -Dk` passes.
2. For each `/usr/lib/modules/*/pkgbase`:
   - `/boot/vmlinuz-<base>` exists and is **not sparse**. If it is sparse, rewrite it with `cp --sparse=never`.
   - Its version string matches the modules directory.
   - `/boot/initramfs-<base>.img` is newer than `started` whenever the kernel, mkinitcpio or firmware changed.
3. If DKMS modules are installed: `dkms status -k <kver>` shows `installed` for each one. If not, run `dkms autoinstall -k <kver>` once and check again.
4. `grub-script-check /boot/grub/grub.cfg`.
5. **Pass** (in this order, so no "After update" snapshot ever contains a recovery file):
   1. Journal `checks-passed` (fsync).
   2. Remove `kiri-recovery.cfg`, then `btrfs filesystem sync /`.
   3. `snapper -c root create --type post --pre-number N --cleanup-algorithm number --description "After update" --userdata "important=yes,kiri=update,kiri-id=<id>"`.
   4. Start `grub-btrfsd`.
   5. `rm -r sync.bak`.
   6. Journal `done`; record `last_full_update`.
   7. Apps: deploy the downloaded Flatpak operations (`FlatpakTransaction` with no-pull), then remove
      unused runtimes (ostree deploys are atomic).
   8. `paccache -rk2`, and `paccache -ruk0 --ignore <names in a pending plan>` (§4.8).
   9. Delete `@kiri-old-*` older than 7 days.
   10. Touch `notify` (restart needed?).
   - If the power goes off between 5.1 and 5.6, the boot service sees `checks-passed` and runs the
     remaining pass steps (5.2–5.6) again; each one is idempotent.
6. **Fail:** journal `failed-checks` with the reasons. **Keep `kiri-recovery.cfg`.** Screen "The update did not finish properly" → [Put it back] runs a restore of N (§8.3).
7. If a Flatpak step fails, the system part still counts as done. The done page says: "App updates could not be installed. Your system is up to date."

**`apps`** (`kiri-update-apps.service`): preflight (power, disk for the Flatpak sizes, metered rules
for any part still to download), then pull (if not yet downloaded) and deploy the planned Flatpak
operations. No snapshot is needed (ostree deploys are atomic). Allowed while the system part is held.

### 4.6 Arch news gate

**The signed policy is the authority; the feed only adds holds.** The Arch feed
(`https://archlinux.org/feeds/news/`) carries only the latest items (exactly 10 [verified
2026-12-09]: about 15 KB, `Last-Modified` but no ETag, 304 on If-Modified-Since; fields title, link,
description, pubDate, guid, dc:creator; no categories), so a PC that was offline for months could
otherwise miss an old item, and a USB stick's copy is unsigned.

The system update is **held** when any of these is true:
1. `kiri-hold-system` is in the policy's provides.
2. Any `kiri-news-hold-<slug>` is in the provides (unless the policy marks it cleared-with-remedy and
   the remedy applies, §4.4).
3. **Any** feed item (fresh, or a cached copy of any age) was published after the reviewed moment
   (full UTC timestamps, §2.2). Every
   item counts, not only ones that say "manual intervention": items such as "The sshd service needs
   a restart after upgrading to openssh-9.8p1" use other words. The regex
   `/manual intervention|intervention required|breaking change/i`, applied to the **title** (the
   phrase appears only in titles, never in descriptions [verified 2026-12-09]), plus a
   `<pkg> >= <ver>` title pattern matched against the plan's packages, is kept only to mark an item
   **urgent** for the maintainers. Seen-state is keyed by `guid`.
   **Gap rule:** if the oldest item in a freshly fetched feed is newer than the last successful feed
   fetch, items may have been missed (more than 10 published meanwhile); this holds the system update
   like rule 3 until the policy's `kiri-news-reviewed` covers the oldest item in the feed.
4. **The staged Arch databases are newer than the review:** the newest `BUILDDATE` in the staged
   `core.db`/`extra.db` is more than **7 days** after `kiri-news-reviewed` (grace, §14 Q6). This is
   the rule that protects offline PCs and USB updates, because it uses only signed `[kiri]` data and
   the databases being installed.

- Fetching the feed uses If-Modified-Since (the feed sends no ETag; about 15 KB, a 304 costs almost
  nothing; stdlib `urllib` + `xml.etree`).
  If it can't be fetched, rule 4 still applies, so there is no "unchecked" state.
- A USB stick's `news/arch-news.xml` can only **add** holds through rule 3; it never clears anything.
- A hold blocks only the system part. Apps can still be updated.
- Maintainer duty (48 h triage, §14 Q6) is described in `docs/UPDATES-MAINTAINERS.md`. When no new news
  items exist, Phase 8 CI bumps `kiri-news-reviewed` mechanically (the feed is checked online by CI);
  any new item opens an issue and stops the automatic bump until a maintainer reviews it.

### 4.7 `boot` (every boot)
1. Locks and leftovers: see "Locks" in §4 (unconditional at boot).
2. **Boot mode from `/proc/cmdline`** (not `findmnt`; overlay roots show `FSROOT` `/`):
   - `rootflags=subvol=@snapshots/N/snapshot` → a snapshot boot. Mask `snapper-cleanup.timer` and
     `kiri-update-autocheck.timer` for this boot (`--runtime`).
     `/run/kiri-update/boot.json` gets mode `safe` (with N) when the cmdline has `kiri.safe=1`,
     otherwise `older-snapshot`.
   - Otherwise normal `@`, continue below.
3. **Normal `@`, by journal phase:**
   - `snapshotting`: the snapper create may or may not have finished. Delete every `pre` snapshot with
     `kiri=update` and this journal's `kiri-id` that has no `post`. Journal `aborted`.
   - `armed`: pacman never started (§4.4). Put `sync.bak` back, delete `kiri-recovery.cfg` if present
     (+ `btrfs filesystem sync`), delete snapshot N, journal `aborted`. (This is the only place the
     boot service deletes a recovery file: in this phase nothing on `@` was changed by pacman.)
   - `installing`, `installed`, `failed-checks`: mode **`unfinished-normal`** (the user picked the normal
     entry by hand). **The recovery file and snapshot N are never removed here**, because pacman's
     changes and `pacman.log` live in different subvolumes and the log is not fsynced. Put `sync.bak`
     back if it exists (kiri-hwdetect is blocked anyway while the journal isn't `done`). The GUI shows
     "Put it back". The recovery file is removed only by a restore or by `finish`.
   - `checks-passed`: run the remaining pass steps of §4.5 (5.2–5.6).
   - **Orphan tidy (any phase):** delete `kiri=update` `pre` snapshots with no `post` that the
     journal does not reference (match by `kiri-id` and creation time), so they don't push real update
     backups out of `NUMBER_LIMIT_IMPORTANT=5`.
4. **`restored.json` in `@`:** mode `restored`. The GUI shows "Your computer is repaired" and acknowledges it.
5. Rename a leftover `@kiri-new` to `@kiri-old-*`.

### 4.8 Free up space (`kiri-update-admin free-space LEVEL`)
- `downloads`: `paccache -rk2` and `paccache -ruk0`, both with `--ignore` for every package name in a
  downloaded-but-not-installed plan, so nothing the user already paid for is deleted. `-rk2` keeps the
  2 versions that the `kiri-pacific-defaults` paccache override promises (roll back without
  re-downloading).
- `backups`: `snapper -c root delete` of the oldest kiri update pairs beyond the newest 2, and delete
  `@kiri-old-*`. The GUI says these can't be brought back.
- `aggressive` (explicit choice only): also `paccache -rk1`.
- polkit: `auth_admin_keep` for everyone (it deletes restore points), §9.

---

## 5. Metered connections and download size

- **Source:** NetworkManager `Metered` (0 unknown, 1 yes, 2 no, 3 guess-yes, 4 guess-no; NM 1.58 [verified]) and `PrimaryConnection`.
  An ordinary wired link reports **4** (`no (guessed)`), on the device and globally, and counts as
  unknown here, so the user is asked once per connection UUID [verified 2026-12-09 in the VM;
  `nmcli con modify … connection.metered yes|no` + `nmcli dev reapply` changes it live to 1/2].
- **Saved answers:** `/var/lib/kiri-update/connections.json`, keyed by connection UUID, written only
  by root (`kiri-update-admin set-connection-cost UUID unlimited|metered`). An explicit NM value (1 or 2)
  wins; otherwise the saved answer is used; otherwise the connection is **unknown**.
- **Effective cost** = unmetered (NM 2, or saved "unlimited"), metered (NM 1 or 3, or saved
  "metered"), or unknown. Unknown counts as metered for every rule below.
- **Enforced by root.** The plain `kiri-update-check` and `kiri-update-download` units refuse unless the
  effective cost is unmetered (exit `metered`, 0 bytes). The GUI's "Download anyway" / "Check now"
  start the `@metered` instances, which have their own polkit decision (§9).
- **`autocheck-allowed` passes only if all of these hold:**
  - the schedule interval has passed (weekly by default);
  - `Connectivity` is 4 (full);
  - the effective cost is unmetered, *or* `assume_unmetered_when_unsure=true` and Metered is 4.
  - An office cache answering does **not** count: databases always come from the internet mirrors
    (CacheServer is never used for them), and many offices sit behind a prepaid 4G router. Only a
    cache whose TXT record says `uplink=unlimited` (ticked by the admin on the server) counts, and
    only in `mode=auto` with the pinned server (§6).
- **Unknown or guessed connections:** the first time one is active, the tray asks once ("Is this
  internet connection unlimited?"). The answer is saved through `set-connection-cost` (polkit: any
  active local user, no password, and only for the **currently active** connection's UUID). NetworkManager
  settings are **not** written: Plasma creates Wi-Fi as system connections, and changing those needs
  `settings.modify.system`, which NM gives only to local wheel users [verified in the NM 1.58.1 rules
  by the review; networkmanager is not on the builder, so re-check on an installed VM].
- **No check for 14 days:** a passive reminder, with no network use: "Updates have not been checked for 2 weeks. Checking uses about 10 MB."
- **The size shown is the size used.** The plan is tied to one staged copy of the databases. Installing
  uses exactly those databases, so the package set can't change after consent. Flatpak sizes come from
  the full `FlatpakTransaction` operation list (§4.2), including new runtimes and related refs.
- **Flatpak sizes** are shown as "up to" (an upper bound: deltas, existing objects and partial Locale
  pulls make the real download smaller [verified 2026-12-09]).
- **Data use per month** is recorded in `state.json` and shown in the window.
- **Retries.** Finished downloads stay on `@cache` and survive a stop, a restore and a repair. Partial
  files are resumed after a SIGINT stop (HTTP Range) [verified 2026-12-09; corrects the earlier "not
  resumed"]; after a power cut or SIGTERM at most `ParallelDownloads` files in flight are lost (§4.3).
- **`/etc/kiri/update.conf`:**
  ```
  [check]    schedule=weekly   assume_unmetered_when_unsure=false   remind_after_days=14
  [download] parallel=3
  [install]  battery_min_percent=50   nonadmin_can_install=false
  [news]     feed=https://archlinux.org/feeds/news/
  [lan]      mode=auto|address|off   address=   pinned=
  [flatpak]  include_in_updates=true
  ```
  `battery_min_percent` has a hard floor of 50 in the helper (it can be raised, not lowered).

---

## 6. Office/school LAN cache

**Server** (Settings → "This computer is the office update cache"; admin; `kiri-update-admin
cache-server on <connection UUID>`):
1. `systemctl enable --now pacoloco.service` (with our drop-in config).
2. Put the chosen office connection in the `kiri-office` firewalld zone (`nmcli connection modify
   <UUID> connection.zone kiri-office`, as root). The shipped `kiri` zone is not modified, so the
   laptop does not serve on hotel or café Wi-Fi. Sources are limited to the connection's subnet.
3. Copy the Avahi service file (with `uplink=unlimited` in TXT only if the admin ticked it).

"Off" undoes all three. The page shows the server's address, its disk use and an **estimate of data
used by the cache this month**. pacoloco 1.9 has **no byte counters** [refuted 2026-12-09]: its
`/metrics` gives only hits, misses, requests, `downloaded_files_total`, `cache_packages_total` and
`cache_size_bytes`, all reset on restart, and cached files take the upstream Last-Modified as mtime.
So the estimate comes from the journal's `downloading <url>` lines, summing the sizes of those files in
`cache_dir` (by name; ctime, never mtime). It is labelled "about" and also shows "files downloaded". The NM dispatcher
script stops pacoloco while the server's own connection is metered. Prefetch (night-time download for
night data plans) stays off (§14 Q4).

**Accepted risk (§14 Q4):** pacoloco fetches any path in its configured repos on request, so any device
on the office subnet could make it download many packages. Limiting it to files in the current DBs needs
a small front end that pacoloco doesn't have; for v1 the zone + subnet limit + metered stop + usage
counter are the controls.

**Client** (at every check and download):
1. Find the cache:
   - `mode=auto`: `avahi-browse -rptk _kiri-cache._tcp` (3 s timeout) → the first result. The address
     must parse with `ipaddress.IPv4Address` and the port must be 1–65535, else it is ignored.
     **Pinning:** the first server found is saved in `pinned=` (name + address). If a different server
     later answers, it is not used, and the Settings page asks an admin "A different office update cache
     was found. Use it?".
   - `mode=address`: the address IT typed.
2. Test it: `HEAD http://h:9129/repo/archlinux/core/os/x86_64/core.db` (2 s timeout). This only shows that
   something answers; integrity comes from step 4.
3. If it answers, write `G` as a copy of `/etc/pacman.conf` with these lines added:
   ```
   [core]/[extra]:  CacheServer = http://h:9129/repo/archlinux/$repo/os/$arch
   [kiri]:          CacheServer = http://h:9129/repo/kiri
   ```
   Otherwise `G` is just `/etc/pacman.conf`, so a laptop away from the office never waits on a timeout.
4. **Bad files from the cache:** if a download run reports a signature/integrity failure (pacman
   deletes the file, §4.3), regenerate `G` **without** CacheServer, re-fetch only the failed files from
   the mirrors, record "cache gave bad files" with the date, and don't use that cache again until the
   next day. The note is shown on the Settings page and in "Details for IT support".

**Trust.** CacheServer is tried first, isn't dropped on a 404 and is never used for databases
[verified]. Packages are still signature-checked, so a rogue cache can't install anything; without
step 4 it could block updates by serving bad bytes, with step 4 it costs at most one extra download of
the affected files per day. **Known cost:** each PC still downloads about 9.3 MB of databases per check.
"Server mode" (databases served over the LAN, with a risk that someone holds updates back) is an owner
choice (§14 Q4).

**Writing `G` safely.** `G` is a pacman config read by root, so an injection (for example an
`XferCommand` line) would be root code execution. Typed addresses are validated with
`re.fullmatch(r'[A-Za-z0-9.-]{1,253}(:[0-9]{1,5})?', s)` (never `re.match` with `$`, which accepts a
trailing newline), the port must be 1–65535, and `G` is produced by a writer that builds each
`CacheServer` line itself and refuses any value containing whitespace or control characters. Unit tests
cover `'host\n'`, `'h:0'`, `'1.2.3.4:99999'` and a bad avahi result.

---

## 7. Update from a USB stick

**Export** ("Make an update USB stick", on an up-to-date PC; runs as the user, because the cache and
sync DBs are world-readable):
- Refuses if this PC's own `pacman -Qu` isn't empty: "Update this computer first."
- Writes `<stick>/kiriOS-updates/`:
  - `sync/{core,extra,kiri}.db` and `kiri.db.sig`;
  - `pkg/`: every cached `*.pkg.tar.zst` plus `.sig` matching an installed version on this PC.
    A `:` in a file name (packages with an epoch, e.g. `mesa-1:26.3.1-3-…`) is written as `%3A`,
    because FAT32 and exFAT sticks refuse `:` (VM test 2026-12-09, fixed in kiri-update -12);
  - `news/arch-news.xml`;
  - `manifest.json`, written **last** (date, arch, DB sha256s, file sha256s; no hostname).
- Before copying: "This needs 1.3 GB. The stick has 14 GB free."
- This suits offices with identical PCs. A per-PC "save this computer's list on the stick" request is §11.

**Import** ("Update from a USB stick"; also offered by a notification when a stick with
`kiriOS-updates/manifest.json` is mounted; pkexec `kiri-update-admin usb-import DIR`):
1. Validate the path:
   - its `realpath` is under `/run/media/<caller>/`, and no component is a symlink;
   - it is on a removable or hotplug device;
   - file names match the package-name pattern;
   - files are opened with `O_NOFOLLOW`;
   - nothing from the stick is executed.
2. Check the manifest and the sha256s. Refuse a stick that is older than this PC ("This computer is
   already newer than the updates on this stick").
3. Copy the stick's DBs into `$S/sync` (after removing `$S/db.lck`). **`kiri.db` must verify against
   `kiri.db.sig`**, else refuse. Copy every package file the manifest lists (`O_NOFOLLOW`, sha256
   checked again on the copy, `%3A` turned back into `:`) into the root-only `$S/usb-pkg/` (refused if
   the disk is too small), then run `pacman --dbpath $S --gpgdir $S/gnupg -Sup --cachedir
   /var/cache/pacman/pkg --cachedir $S/usb-pkg`. Nothing on the stick is read again after this step.
4. **Any `%s > 0` means a file is missing.** Refuse with the plain list, and nothing changes: "This USB stick doesn't have everything this computer needs (4 programs missing)." Never a partial upgrade.
5. The news gate runs with the stick's `kiri.db` (signed) as the authority (§4.6 rules 1, 2, 4). The
   stick's `arch-news.xml` can only add holds.
6. Move the needed files from `$S/usb-pkg/` into `/var/cache/pacman/pkg` and delete the rest: "You can remove the stick when this step is done."
7. Write `plan.json` with `download_bytes=0`. The normal install (§4.4) then runs with no network: keyrings first, battery check, snapshot, inhibitor.

**Trust.** Any user process, and every Flatpak app (the global `/run/media` override), can write to a
mounted stick. What decides is therefore only signed data: package signatures and the signed `kiri.db`
(policy, reviewed-through date, holds). The stick's `core.db`/`extra.db` are unsigned (Arch publishes
no DB signatures); a tampered one can only offer packages that must still pass their signatures, can't
downgrade (`-Su` doesn't), can't fake the policy (§2.2), and triggers a hold if it is newer than the
review (§4.6 rule 4). **The manifest hashes only catch accidents** (a stick pulled out too early), not
tampering. The same steps are written in USER-GUIDE as plain commands for IT staff. Flatpak on USB
(`flatpak create-usb`) is §11.

---

## 8. Rollback

### 8.1 Why snapshots are enough here
The installer layout [verified, mount.conf] is: `@` = `/`, which includes `/boot` (kernels and
initramfs) and `/var/lib/pacman`, plus `@home`, `@cache`, `@log` and `@snapshots`. The ESP is at
`/boot/efi`. So:
- each snapshot holds a matching kernel, initramfs, modules and package database;
- documents, downloaded packages and our journal are not rolled back.

### 8.2 The recovery entry (`/boot/grub/kiri-recovery.cfg`)
It is generated from the **main kiriOS menuentry in the current `grub.cfg`**, with these rewrites:
- `/@/boot/` → `/@snapshots/N/snapshot/boot/`
- `rootflags=subvol=@` (or `/@`) → `rootflags=subvol=@snapshots/N/snapshot`
- append `kiri.safe=1`

```
set timeout_style=menu
set timeout=10
set default=kiri-recovery
menuentry 'kiriOS safety copy (from before the update)' --id kiri-recovery { …rewritten lines… }
```
- `09_kiri_recovery` runs after `00_header`, so its default and timeout win.
- The normal entries stay in the menu.
- The read-only snapshot boots writable through the `grub-btrfs-overlayfs` initcpio hook that is
  already installed: it moves the snapshot to a lowerdir and mounts an overlay with a tmpfs upper on
  `/`. So on a safety boot `/` is `overlay`, `findmnt -no FSROOT /` is `/`, `btrfs filesystem usage /`
  and `snapper -c root` don't work on `/`, and `systemd-remount-fs` fails (masked by the §2.1
  generator). The helper identifies the snapshot from `/proc/cmdline` and does all btrfs work on a
  top-level mount. **[verified 2026-12-09, UEFI and BIOS]:** the generated entry boots snapshot N with
  no input in about 16 s, sourced from `09_kiri_recovery` (it lands after `00_header`), without
  `grub-btrfs.cfg`; the `rw` copied from the main entry is harmless. `@log` (`/var/log`) is mounted
  writable from btrfs and its writes persist into the normal system; writes to `/` go to the tmpfs
  upper and are lost, so the helper writes state only to `@log`, a top-level mount or the new
  subvolume. Optional: append `compress=zstd:1,noatime` to the recovery `rootflags` (without it the
  other btrfs mounts on the safety boot lack `compress`; cosmetic).
- Snapshot N's kernel is readable by GRUB because install preflight rewrote any sparse kernel before
  the snapshot (§4.1 step 8).
- Unit tests cover UEFI, BIOS and LUKS fixtures, and `grub-script-check` runs before the rename.

### 8.3 Restore (repair after a cut, "Put it back", "Undo the last update")

**When it may run** (`kiri-update-restore.service`, no arguments; anything else exits non-zero and
changes nothing):
- the journal phase is `armed`, `installing`, `installed` or `failed-checks`, **and**
- the boot mode is `safe` (with the same N), or `unfinished-normal`, or `finish` just failed its checks.
- **Fallback for the safety copy:** if the journal is missing or names no N (for example `@log` lost
  its last write), N is taken from `kiri.safe=1` + `rootflags=subvol=@snapshots/N/snapshot` in
  `/proc/cmdline`, and accepted only if N is a `pre` snapshot of config `root` with `kiri=update` and is
  the newest such snapshot without a `post`. So the safety copy can always repair itself.
- After a successful update (journal `done`) the restore unit refuses. Undoing a finished update is
  the separate admin verb `undo N` (password required, §9).

```
dev=$(findmnt -no SOURCE --target /.snapshots | sed 's/\[.*//'); T=/run/kiri-update/top
mount -o subvolid=5 "$dev" $T
check: $T/@snapshots/N/snapshot exists, read-only, info.xml <num>N</num>, config root
btrfs subvolume delete $T/@kiri-new 2>/dev/null                 # left over from an earlier attempt
btrfs subvolume snapshot $T/@snapshots/N/snapshot $T/@kiri-new   # WRITABLE copy, top level next to @
rm -f $T/@kiri-new/var/lib/pacman/db.lck                         # snapshots taken mid-transaction carry it
rm -f $T/@kiri-new/boot/grub/kiri-recovery.cfg
rmdir empty nested-subvolume stubs (var/lib/machines, var/lib/portables) so tmpfiles recreates them
write $T/@kiri-new/var/lib/kiri-update/restored.json; btrfs filesystem sync $T
check: btrfs property get $T/@kiri-new ro  == ro=false          # a ro subvolume would be swapped in silently
check: btrfs subvolume get-default $T  is ID 5                   # else set-default to @'s new ID after the swap
exch $T/@ $T/@kiri-new                                           # ATOMIC swap  [verified 2026-12-09]
[only if the default was not 5] btrfs subvolume set-default <ID of new $T/@> $T
mv $T/@kiri-new $T/@kiri-old-$(date +%Y%m%d-%H%M%S); btrfs filesystem sync $T; umount $T
journal: phase=restored → GUI restarts (org.kde.Shutdown.logoutAndReboot, fallback systemctl reboot)
```
- This works from the safety copy and from the running normal system.
- Every crash point is consistent. Before the swap, the old `@` and its recovery file are untouched, so the next boot starts the safety copy again. After the swap, `@` is the restored system.
- **`exch` works on subvolume roots** [verified 2026-12-09, builder and UEFI/BIOS VMs]: also while `@`
  is mounted as `/` or is a process's cwd, so restore stays enabled and there is no two-rename
  fallback. Rules from the tests: never `exch` against the read-only snapshot in place (a ro root
  can't move to another directory: EROFS), always against the writable `@kiri-new` in the same
  directory as `@`; a ro subvolume in the **same** directory swaps without error and would install a
  read-only `@`, hence the `ro=false` check; `mv` would need `-T --exchange`. `subvol=@` (fstab,
  `rootflags`, GRUB prefix `/@/boot/grub`) is path-based and follows the swap; the default subvolume
  and existing mounts are ID-based and stay with the old root, hence the get-default check. The
  running system keeps the old root until reboot, so the GUI reboots right after. **Never** switch
  fstab or `rootflags` to `subvolid=`.
- The helper needs `btrfs-progs` and `util-linux` (for `exch`) from the system (both in `depends`).
- Snapper's own `rollback` is not used, because `rootflags=subvol=@` ignores the default subvolume.
- No snapshot taken by kiri-update contains a live recovery file: the pre snapshot is taken before it is
  written, and the post snapshot after it is removed (§4.5). So copying or rolling back to any of them
  with other tools (btrfs-assistant) can't bring back a recovery entry.
- Old roots (`@kiri-old-*`) are kept for 7 days, then removed with `btrfs subvolume delete -R` [verified btrfs-progs 7.3].
- **Retention:** our pairs are `important=yes`. The installer's `NUMBER_LIMIT_IMPORTANT=5` keeps the last 5 updates (§14 Q9). Orphan pre snapshots are tidied at boot (§4.7).

---

## 9. Security and polkit

`allow_any` and `allow_inactive` are `no` everywhere. Only local, active sessions get anything.

| What | How it runs as root | Who (proposed) | Input root accepts |
|---|---|---|---|
| Check now, download, stop a download (unmetered connection) | `StartUnit`/`StopUnit` on `kiri-update-check` / `-download` | any active local user, no password | none. The helper itself refuses on a metered or unknown connection (0 bytes) |
| Check or download **on a metered/unknown connection** | `StartUnit kiri-update-check@metered` / `kiri-update-download@metered` | wheel: no password; others: `auth_admin_keep`. The polkit message names the cost ("This uses mobile data, which may cost money") | none |
| Install | `StartUnit kiri-update-install` | wheel: no password; others: `auth_admin_keep` (§14 Q2) | none. The helper reads only root-owned `plan.json` and re-verifies it. The battery and disk rules are enforced by the helper |
| Install on a system without snapshots | `StartUnit kiri-update-install@unprotected` | `auth_admin_keep` for everyone | none. The plain install unit refuses on such a system |
| Apps only | `StartUnit kiri-update-apps` | as Install | none |
| Repair after an interrupted update | `StartUnit kiri-update-restore` | any active local user, no password | none. Only in the states listed in §8.3; refuses after a successful update |
| Mark this connection unlimited/prepaid | `pkexec kiri-update-admin set-connection-cost UUID …` | any active local user, no password | UUID must be the currently active primary connection; value is an enum |
| Undo an older update, settings, cache server, LAN cache address, mirrors, USB import, free up space | `pkexec /usr/lib/kiri-update/kiri-update-admin …` | **`auth_admin_keep` for everyone, wheel included** (these can roll back to a vulnerable system, open a port, redirect updates or delete restore points; code running as the first user must not do them silently) | fixed verbs and enums, `N` must match `^[0-9]{1,6}$` and be a `pre`/`single` snapshot of config `root`, host rules as in §6, USB path rules as in §7. `set` accepts only an allow-list of keys (`check.schedule`, `check.remind_after_days`, `lan.mode`, `download.parallel`, `flatpak.include_in_updates`, `install.battery_min_percent` ≥ 50) |
| Change the news feed URL or `nonadmin_can_install` | `pkexec kiri-update-admin set-protected …` | `auth_admin` (no keep) for everyone | allow-listed keys; feed must be an `https://` URL |

`nonadmin_can_install` is read by the helper and by the rules file through a **separate marker file**
(`/etc/kiri/update-nonadmin-install`), because polkit JavaScript can't read `update.conf`. polkit
rules can't read files either, so the marker selects between two rules-file variants that the admin
verb swaps in (`/etc/polkit-1/rules.d/49-kiri-update-nonadmin.rules`, present or absent). **[verify]**
polkit reloads rules on file change.

**Password dialogs name the cost in plain English (2026-12-09 review).** A `StartUnit` that needs
the password goes through polkit's `org.freedesktop.systemd1.manage-units`, whose dialog says
"Authentication is required to start 'kiri-update-install@unprotected.service'" (systemd's text and
gettext domain, with the unit name). So the window uses `StartUnit` only when polkit says yes without
a password (wheel, or the non-admin marker for install/apps, or the no-password units). Otherwise it
runs `pkexec kiri-update-admin start-install system|apps`, `start-unprotected` or
`start-paid check|download|download-system|apps`, whose polkit actions carry our own translatable
messages ("This uses mobile data or a paid connection, which may cost money. Please enter the
administrator password."). Each verb maps a fixed enum to one fixed unit and only runs
`systemctl start --no-block` on it; the helper in the unit enforces every rule as before
(`uibackend.start_route`, `admin.START_UNITS`). The `manage-units` rules stay for other clients.
**[verify on a Plasma session]** the real dialog text for a non-wheel user.

```js
// 50-kiri-update.rules (sketch)
polkit.addRule(function (action, subject) {
  if (!subject.local || !subject.active) return polkit.Result.NOT_HANDLED;
  if (action.id == "org.freedesktop.systemd1.manage-units") {
    var unit = action.lookup("unit"), verb = action.lookup("verb");
    if ((verb == "start" || verb == "stop") &&
        (unit == "kiri-update-check.service" || unit == "kiri-update-download.service"))
      return polkit.Result.YES;
    if (verb == "stop" &&
        (unit == "kiri-update-check@metered.service" || unit == "kiri-update-download@metered.service"))
      return polkit.Result.YES;
    if (verb == "start" &&
        (unit == "kiri-update-check@metered.service" || unit == "kiri-update-download@metered.service" ||
         unit == "kiri-update-install.service" || unit == "kiri-update-apps.service"))
      return subject.isInGroup("wheel") ? polkit.Result.YES : polkit.Result.AUTH_ADMIN_KEEP;
    if (verb == "start" && unit == "kiri-update-install@unprotected.service")
      return polkit.Result.AUTH_ADMIN_KEEP;
    if (verb == "start" && unit == "kiri-update-restore.service") return polkit.Result.YES;
  }
  if (action.id == "org.kirios.update.set-connection-cost") return polkit.Result.YES;
  return polkit.Result.NOT_HANDLED;   // every other org.kirios.update.* action: its .policy default
});
```
- pkexec actions follow the `org.kirios.hwdetect.policy` pattern: one action per wrapper, each with an
  `exec.path` annotation, a plain-English message and a `gettext-domain`. Defaults: `auth_admin_keep`
  (`set-protected`: `auth_admin`).
- Nothing ever changes `SigLevel`.
- The news feed and the USB manifest are only data. Nothing from them is executed, and they can only add holds.
- `remedies.json` comes only from the signed `[kiri]` policy package and contains typed operations only (§4.4).

---

## 10. Failure cases

| Situation | Result | User sees |
|---|---|---|
| No network, server down, too slow | 3 tries, then stop. Nothing changed; downloaded files kept | "could not be downloaded" |
| Stopped, or power cut during check or download | Nothing changed, no recovery file; `$S/db.lck`, real `db.lck` and `download-*` cleaned at boot or next start; after a Stop (SIGINT) the partial files are resumed | none / "could not be downloaded" |
| Connection changes to a metered one during the download | Download stopped (SIGINT) | "Download paused…" |
| A process starts the plain download unit on a metered link | Helper refuses, 0 bytes | none |
| 404 (stale plan) | `stale`; files kept | "list is out of date, check again (about 10 MB)" |
| Damaged file from the office cache | File deleted by pacman, fetched from the mirror; cache skipped until tomorrow | note on Settings / IT details |
| Conflict before commit (no remedy) | `sync.bak` put back, recovery file and snapshot removed | "needs a fix from the kiriOS team" |
| Keyring too old (months offline) | Staging keyring can't verify; WKD sync into `$S/gnupg` and one retry if online | "security keys need refreshing" |
| News not yet reviewed, or fleet hold | No system change; apps allowed | "has to wait" |
| Power cut in phase `snapshotting` | Normal boot; orphan pre snapshot deleted | none |
| Power cut in phase `armed` (before pacman) | GRUB may start the safety copy (if the recovery file was written): Repair is offered and cheap. If the normal `@` is booted: sync DBs restored, recovery file and N removed | "started from the safety copy" or none |
| **Power cut during install, hooks, DKMS or `finish`** | GRUB starts the safety copy after 10 s with no key pressed | "started from the safety copy" → Repair → finish with 0 MB |
| Power cut after the checks passed, before `done` | Boot service completes the pass steps | none |
| Check failed (DKMS, initramfs, sparse kernel) | Recovery file kept | "did not finish properly" → Put it back |
| Power cut during a restore | Atomic swap: either the old or the new `@` exists | repair again |
| Normal entry picked by hand after a cut | Boot mode `unfinished-normal`; recovery file kept | "Put it back" |
| Restore started after a successful update | Refused, nothing changed | none |
| Stale `db.lck` | Removed at boot and in preflight (no holder) | none |
| Another pacman running (kiri-hwdetect) | Refused | "try again in a few minutes" |
| Battery ≤ 50 % on battery | Install button disabled; helper refuses too | battery text |
| Disk too small for the full new installed size | Refused before any change; Free up space offered | disk text |
| Clock wrong | Refused | clock text |
| GUI crash or logout | The unit carries on; the tray re-attaches at login | none |
| Flatpak deploy fails | System part counts as done | note on the done page |
| `grub-btrfs.cfg` damaged by a cut | The recovery entry doesn't depend on it (tested, §12 K-g) | none |
| ext4 install | No snapshot or recovery entry; AC power and the admin-only `@unprotected` install | ext4 text |

---

## 11. What is NOT done this phase

- An "Only security & drivers" button (it would be a partial upgrade; §14 Q1).
- Repairing a half-updated system in place (`--overwrite '*'`). Recovery is always via the snapshot.
  (Narrow, signed `overwrite` remedies for a reviewed news item, applied **before** a protected
  install, are in scope: §4.4.)
- Flatpak over the LAN cache or on USB sticks (`flatpak create-usb`). Apps update the next time the PC is online.
- Per-PC USB "requests" (saving an offline PC's package list on the stick, then filling the stick to match). That is Phase 6b.
- Serving databases through the LAN cache ("Server mode"), an allow-list front end for pacoloco, and pacoloco night prefetch (owner choices).
- Arch security-tracker badges (`arch-audit`).
- The welcome app (Phase 7). It will open `kiri-update --page=…`.
- Phase 8 CI watching Arch news and bumping `kiri-news-reviewed`.
- Real power-pull tests on hardware (Phase 9; QEMU `kill -9` doesn't lose a drive's write cache).
- Cook Islands Māori translation.

---

## 12. Test plan

**Unit tests** (`pkgs/kiri-update/tests/`, run in `check()` like kiri-hwdetect):
- parsing of `-Sup`/`-Qu` output, including the `file://` cache case, and removals from a fixture with a `Replaces=`;
- size, installed-size (disk), restart and keyring rules;
- the metered decision table (NM values × saved answers × unit instance) and battery table (fake D-Bus values; `python-dbusmock` for UPower);
- the news gate (reviewed, newer feed item, DBs newer than review + grace, hold, unreachable feed, stick news only adding holds);
- policy parsing, including a **forged `extra.db` containing `kiri-update-policy`** (must be ignored and warned about) and `remedies.json` validation (rejects bare `*`, `..`, unknown op types);
- grub.cfg → recovery entry rewrite (UEFI, BIOS and LUKS fixtures, then `grub-script-check`);
- state-machine transitions for every journal phase × boot mode, including restore refusals;
- validators for hosts (`'host\n'`, `'h:0'`, `'1.2.3.4:99999'`), avahi results, paths and file names, and the USB manifest checks;
- the `G` writer (refuses whitespace/control characters);
- every GUI page rendered offscreen (`QT_QPA_PLATFORM=offscreen`) to PNG, in English and a fake locale to catch missing `ngettext`.

**QEMU harness, `scripts/test-update-vm.sh`** (on the builder, files in `~/kirios-vm/p6/`):

*Setup:*
1. Install the Phase 6 ISO offline on a UEFI disk and a BIOS disk. These are the base images.
2. Using `qemu-nbd` + `arch-chroot`, inject test-only pieces: `qemu-guest-agent`; `nvidia-580xx-dkms`
   (no GPU needed, the DKMS build still runs); a second local user **not** in wheel; a serial observer
   unit that prints `KIRI-BOOT-OK <subvol from /proc/cmdline> <lowerdir from findmnt -no OPTIONS / if overlay> <uname -r>`
   to ttyS0 after graphical.target and mirrors `journalctl -t kiri-update -t pacman`.
3. **Fixed update source:** pacoloco on the builder at `10.0.2.2:9129` points at an Arch Linux Archive
   date D1, a few weeks after the ISO's date and including `linux-lts`, `glibc`, `systemd`, `mesa` and
   Plasma. The guest's mirrorlist points at it, so each file is downloaded only once. darkhttpd serves
   the test `[kiri]` repo and a news fixture at `10.0.2.2:PORT`, through a test `kiri-mirrorlist`
   (the shipped one is `Server = http://127.0.0.1:8080`, which the guest can't reach, so a plain
   `pacman -Sy` fails there [verified 2026-12-09]). (Still Arch-only: the archive is archlinux.org.)
4. Each run uses a fresh qcow2 overlay with `cache=none`.

*Kill:* `kill -9` the QEMU process the moment the serial log shows the trigger. Test-only pause
points (`KIRI_UPDATE_TEST_PAUSE`, set by a test drop-in) widen short windows. Then boot again with
**no key pressed**. Optional, if the builder kernel has `dm-log-writes`: a variant that replays the
guest disk at each flush point, which is closer to a real power loss than `kill -9` with `cache=none`.

| # | Kill point | Expected first boot | Then |
|---|---|---|---|
| K1 | Download at 30 % | Normal `@`; versions and the real sync DB unchanged; no recovery file; no `db.lck`, no `download-*` dirs | install again → done, only missing bytes fetched |
| K2a | Journal `snapshotting`, during `snapper create` (pause) | Normal `@`; orphan pre snapshot deleted; journal `aborted` | — |
| K2b | Journal `armed`, after copying the staged DBs, before the recovery file (pause) | Normal `@`; real sync DBs equal `sync.bak`; N deleted; journal `aborted` | — |
| K-g | Inside `41_snapshots-btrfs` writing `grub-btrfs.cfg` (pause, then truncate the file); variant: cut while the cfg is renamed to `.bkp` during the scan (no `grub-btrfs.cfg` at all) | Normal `@` (no recovery file yet) and GRUB menu still parses (submenu hidden by grub.cfg's existence guard in the variant) | — |
| K3a | After the recovery file, before journal `installing` (pause) | Safety copy chosen by itself; `KIRI-BOOT-OK subvol=@snapshots/N/snapshot` | Repair works with N from the journal (`armed`) → `@` at old versions |
| K3b | As K3a, plus `@log`'s journal deleted before boot | as K3a | Repair works with N from `/proc/cmdline` |
| K3 | After journal `installing`, before pacman (pause) | as K3a | Repair → `@` at old versions → install again **with `-nic none`**, 0 bytes → done |
| K4 | `(5/…) upgrading` | as K3a | as K3 |
| K5 | About 80 % of packages | as K3a | as K3 |
| K6 | `upgrading linux-lts` | as K3a | as K3; afterwards `uname -r` is the new kernel |
| K7 | `running '…dkms…hook'` | as K3a | as K3; `modinfo -k <new> nvidia` OK |
| K8 | `running '90-mkinitcpio-install.hook'` | as K3a | as K3 |
| K9 | After pacman, before `finish` (pause) | as K3a | as K3 |
| K9b | In `finish`'s `dkms autoinstall` (pause) | as K3a | as K3 |
| K9c | `finish` between journal `checks-passed` and the post snapshot (pause) | Normal `@`; boot service completes the pass; post snapshot exists and has no `kiri-recovery.cfg` | — |
| K10 | Restore, before and after `exch` (pauses) | old or restored `@`, both bootable | restore again completes |
| K11 | Random 0–T after "transaction started", ×10 UEFI, ×5 BIOS | `KIRI-BOOT-OK` with no input | on 3 samples: Repair → finish → done |
| K12 | Kill during pacman, then pick the **normal** entry by hand | `unfinished-normal`; `kiri-recovery.cfg` still present; kiri-hwdetect `--install` refuses | Put it back → old versions |

K3, K5, K8 and K10 also run on BIOS. The safety boots also check that `systemd-remount-fs` is
`masked-runtime` (the §2.1 generator is needed, verified 2026-12-09) and `systemctl --failed` is empty.
The tests key on the observer's `subvol=` field; the overlay `lowerdir` is a random `/tmp.XXXX` path.
**Harness rule:** guest shell text containing `$` is never passed inline through `wsl.exe` (the
builder's bash expands it); it goes in a file that `test-update-vm.sh exec VM -- "$(cat file)"`
reads on the builder. Reboots use poweroff then `boot --keep` (rotates `serial.log`).

**Pass** (the done-when):
- `KIRI-BOOT-OK` within 5 minutes, with no input;
- after the recovery action: root is `@`, `pacman -Dk` is clean, `pacman -Qkk` shows no errors for the targets, `systemctl --failed` is empty, there is no `kiri-recovery.cfg` and no `db.lck`, and a canary file in `/home` is unchanged;
- after "finish the update": `pacman --dbpath $S -Qu` is empty.

**Other VM tests:**
- **Metered:** `nmcli … connection.metered yes` + the timer → **0 bytes** in the pacoloco/darkhttpd logs, and the GUI shows the metered box. Repeat with `no`: a check happens.
- **Metered, bypassing the GUI:** on a metered connection, `busctl call org.freedesktop.systemd1 … StartUnit kiri-update-download.service` (and `-check`) as the test users → **0 bytes**, helper exit `metered`. Starting `@metered` as the non-wheel user → auth required (run with no polkit agent: refused).
- **Security boundary** (non-wheel user, no polkit agent, `pkttyagent` disabled): StartUnit install, apps, `@unprotected` → refused; restore after a successful update → refused, nothing changed; each pkexec verb → refused. As the wheel user: `undo`, `cache-server`, `lan-cache`, `set`, `free-space` → auth required (no silent YES).
- **pkexec input fuzzing:** USB paths outside `/run/media/<uid>`, a symlinked stick directory, `..` components; `undo` with a non-number, a missing N, a `post` snapshot; `set` with a non-allow-listed key → all refused.
- **Keyring first:** a test package signed by a key that exists only in a newer test `kiri-keyring` → download verifies against `$S/gnupg`, `/etc/pacman.d/gnupg` is unchanged after the download, install installs the keyring first and then the package.
- **Size accuracy:** `download_bytes` equals the package bytes served, and pre-seeding 5 packages reduces it by exactly their sizes. Flatpak: a fixture app that moves to a new runtime branch → the shown size includes the new runtime.
- **Disk:** a small disk where the delta fits but the full installed size doesn't → refused before any change.
- **Connection change during download:** a second NIC marked metered → stopped within 10 s, no `$S/db.lck` left.
- **Download stop:** Stop button → pacman (parent and `alpm` child) got SIGINT, no lock files left, the `.part` is in the cachedir root, and the next download resumes it (`response code 206`, only the missing bytes served).
- **News:** a feed item after `kiri-news-reviewed` → hold, apps allowed; policy bump → proceeds; `kiri-news-hold-<slug>` → hold; staged DBs newer than review + 7 days with no feed → hold; `kiri-hold-system` → hold; a forged `kiri-update-policy` in the test `extra.db` → ignored.
- **Remedy:** a file-conflict fixture (two packages owning one file across an upgrade) with an `overwrite` remedy in the test policy → install succeeds inside the snapshot window; without the remedy → "needs a fix", nothing changed.
- **DKMS failure:** a test package whose DKMS build fails → "did not finish properly" → Put it back → old system.
- **USB:** export from an updated VM to a `usb-storage` image, then import on a fresh base overlay with `-nic none` → done. With one file removed: refused with the list, and nothing changed. With the stick's news file edited to drop an item: no effect on the decision.
- **LAN cache:** a **separate** test cache on `10.0.2.2:9130` (second pacoloco or darkhttpd), distinct from the fixed mirror on 9129. Stop it mid-download → the rest comes from the mirror. A **rogue cache** returning corrupted bytes of the right size → files re-fetched from the mirror, cache skipped for the day, note shown. Avahi discovery and pinning use two VMs on a socket network (optional).
- **Cache server:** with the server on, port 9129 is open only in the `kiri-office` zone on the chosen connection; another connection (default `kiri` zone) doesn't serve it.
- **GUI:** keyboard-only walkthrough with screendumps of every page in §3.

Evidence goes to `docs/test-results/phase6/`. Battery and real power pulls go on the Phase 9 rows in
`HARDWARE-TESTED.md`.

---

## 13. Implementation order

1. **Throwaway-VM checks of the critical facts** (done 2026-12-09, results in "Verification results"
   below; still open: the pyalpm prepare-only conflict check, polkit reloading rules on file change,
   and NM `settings.modify.system` on an installed VM):
   - `exch`/`mv --exchange` on btrfs subvolume roots;
   - booting the generated recovery entry into an overlay snapshot (UEFI and BIOS), and whether `systemd-remount-fs` fails there;
   - whether `pacman -Sy` with kept mtimes is conditional;
   - pacoloco's config flag and byte counters;
   - the staging keyring: `--gpgdir $S/gnupg` with lookups disabled fails instead of fetching, and `pacman-key --populate` through the bind mount works;
   - pacman 7.1 `--debug` strings for replacements/removals;
   - libalpm keeping the `db.lck` fd open;
   - `FlatpakTransaction` abort in `ready` (bytes used) and the typelib;
   - the Arch news feed length.
2. Helper: locks, preflight, check, download, install, finish, apps, boot, restore, the recovery file, units, polkit, unit tests.
3. The K-test harness. This proves the done-when before any GUI work.
4. PyQt6 GUI, tray, metered prompt and gettext.
5. News gate, `kiri-update-policy` and remedies.
6. Mirrors, LAN cache (`kiri-cache-server`), USB.
7. Changes to existing packages (§2.4), docs, AI_README (PyQt6 is the GUI stack; the sync-DB rule; kiri-hwdetect blocked while an update is unfinished), HANDOFF.

---

## Verification results (2026-12-09)

The §13 step 1 checks were run on the `kirios-build` builder (Arch repos only; nothing installed, the
pacman cache only read, `/etc/pacman.conf` and the keyring unchanged; scratch work in
`/home/builder/p6-scratch/`, all loop devices and mounts removed) and in throwaway UEFI and BIOS VMs
(`scripts/test-update-vm.sh`, fresh overlays, base images unmodified). Results: **C** confirmed,
**P** partly true, **R** refuted. "Design change" says what this document now says.

**btrfs subvolume swap (builder, 1 GiB loop btrfs, btrfs-progs 7.3 extracted from cache, util-linux 2.42.4, coreutils 9.12)**

| Fact | Result | Evidence (summary) | Design change |
|---|---|---|---|
| Test environment matches the target | P | WSL kernel `6.18.58.1-microsoft-standard-WSL2`, same series as `linux-lts` 6.18 but a Microsoft build | None; the same swap was also confirmed in the VMs on real `linux-lts` 6.18.67 (below). `btrfs-progs` and `util-linux` stay in `depends` (§8.3) |
| 1a. `exch` swaps two subvolume roots in the same directory, also while one is mounted as `subvol=@` | C | `exch $T/@ $T/@kiri-new` rc=0; IDs 256/260 swapped, markers swapped; also rc=0 with a process cwd inside `@` | None; restore stays enabled; `@kiri-new` stays at top level next to `@` (§8.3) |
| 1b. `exch` of `@` directly with the read-only snapshot at `@snapshots/1/snapshot` | R | "Read-only file system", rc=1. A ro root can't move to another directory (EROFS); cross-directory/cross-parent swaps work when both are rw | Never swap against the snapshot in place; the writable copy to `@kiri-new` (already in the design) is required and leaves snapper's snapshot untouched (§8.3) |
| 1c. Same-directory `exch` with a ro subvolume succeeds and makes `@` read-only | C (hazard) | `exch $T/@ $T/@ro-same` rc=0; `@` was then ro | New check before `exch`: `btrfs property get $T/@kiri-new ro` must be `ro=false` (§8.3) |
| 1d. `mv --exchange` needs `-T` | C | without `-T`: "cannot exchange … '@rw1/@'"; `mv -T --exchange` rc=0 | Use `exch`; `mv` only as `mv -T --exchange` (§1 table, §8.3) |
| 2. After the swap, `subvol=@` follows the new `@`; default subvolume and existing mounts stay with the old ID | C | `get-default` after swap: ID 256 path `@kiri-new`; old mount shows `subvol=/@kiri-new`; fresh `subvol=@` mount shows restored content; default mount shows old content; renaming the mounted old root rc=0 | New check: `get-default` must be 5, otherwise `set-default` to the new `@` ID after the swap, so nothing boots the old root and deleting `@kiri-old-*` never removes the default. Reboot right after the swap (§8.3) |
| 3. `btrfs property set <snapper snapshot> ro false` works | C | rc=0, flags `-`; back to ro works; received snapshots need `-f` | Not used: it changes snapper's snapshot and still can't move cross-directory unless `@` is rw. The writable copy is kept |
| Cleanup and rules | C | `losetup -a` and `findmnt -t btrfs` empty; scratch dirs removed except the extracted btrfs-progs | None |

**pacman 7.1.0 / libalpm 16.0.1 (builder; scratch dbpaths bind-mounted under `/run/p6-pacman`, bytes from `eth0` rx)**

| Fact | Result | Evidence (summary) | Design change |
|---|---|---|---|
| 1. `-Sy --dbpath X` is conditional; a second `-Sy` costs ~0 | C | 1st run 9 400 004 B; 2nd 15 418 B with `response code 304` / "file met time condition". pacman stores the server's Last-Modified as mtime. `cp -p` seed: 304 for unchanged core, 200 for changed extra. **Hazard:** a copy without `-p` also got 304 for both, so a stale copy is never refreshed. "is up to date" appears only with a TTY | `cp -p`/`cp -a` required for every DB copy; DB bytes measured from size/sha256 or `--debug` response codes, never from "is up to date"; ~15 KB per no-change check (§1, §4.2) |
| 2. A partial package download (`.part`) resumes after SIGINT | P (corrects "no resume") | SIGINT to the process group: `.part` (48 037 888 B) moved to the cachedir root, exit 130; rerun: "attempting continuation", `response code 206`, only 112 MB fetched, file passes checks. SIGINT to the root parent only: ignored. SIGTERM: `.part` left in `download-XXXX`, rerun starts from 0; SIGTERM to the parent only leaves an orphan child downloading | Stop = SIGINT to the cgroup (`KillSignal=SIGINT`, `KillMode=control-group`, `TimeoutStopSec`); boot cleanup keeps top-level `*.part`; progress counts them; §4.3 step 8 and §5 "Retries" rewritten (§2.1, §4, §4.3, §5, §10, §12) |
| 3. `--debug` strings for replacements/removals; `--print` reports conflicts | P / R | Removals print `debug: adding '<name>' to remove list`; no `replacing`/`removing` lines. `-Sup` and `-Sw` **never check conflicts** (exit 0, both packages listed); only a real `-Su` prepare reports "are in conflict. Remove X? [y/N]", and "n" gives `unresolvable package conflicts detected`, exit 1. pyalpm 0.12.1-1 is in extra | Removals parsed from "adding '…' to remove list". The "non-zero `-Sup` exit = needs-maintainer" rule is removed; conflicts come from a prepare-only pyalpm transaction on `$S` (new `pyalpm` dependency; its question handling still **[verify]**). If that fails, install-time conflicts still abort with nothing changed (§2.1, §4.2) |
| 4. libalpm keeps `db.lck` open as an fd | C | `/proc/<pid>/fd/6 -> …/db.lck` in the root parent and the inherited alpm child | Stale-lock rule kept; "pacman process" now means any user including `alpm` (§4) |
| 5. SIGTERM vs SIGINT and leftover `db.lck` | C | SIGINT: lock and `download-*` removed. SIGTERM: `db.lck` and `download-*/…part` left; next run "unable to lock database". A successful `-Sw` also leaves an empty `download-*` | Boot-time lock removal kept; `download-*` removed at the start of every download run (§4, §4.3) |
| 6. `-Sw --gpgdir <copy>` with key retrieval disabled fails without a network fetch | P / R | `auto-key-locate local` + `no-auto-key-retrieve` (and dirmngr `disable-http`/`disable-ldap`): the key was still fetched over WKD and imported, exit 0. With `no-autostart` and no dirmngr: exit 1, "required key missing from keyring", nothing imported; the unverified `.pkg.tar.zst` + `.sig` stay in the cache. Real keyring unchanged | `$S/gnupg/gpg.conf` uses `no-autostart`, dirmngr killed before each `-Sw`; the helper quarantines unverified files from the failed run; `$S/gnupg` 0700 root (holds the local master secret key); the WKD-sync retry lifts `no-autostart` for that step only (§4.3) |
| 7. `pacman-key --populate --gpgdir <scratch>` incl. the `unshare -m` bind mount | C | exit 0, key restored; host keyrings dir and `/etc/pacman.d/gnupg` unchanged. With `no-autostart` populate fails ("no secret key available to sign with") until `gpgconf --launch gpg-agent` | Add `mount --make-rprivate /` in the namespace; launch gpg-agent explicitly; kill agent and dirmngr afterwards (§4.3 step 2.3) |
| 8. `checkupdates` behaviour and bytes | C | pacman-contrib 1.13.1: default DB in `/tmp/checkup-db-$UID`, not seeded from `/var/lib/pacman/sync`; run 1 9 489 900 B, run 2 15 550 B; lists only upgrades of installed packages | None: kiri-update keeps its own staging `-Sy` + `-Sup`. If `checkupdates` is ever used, set a persistent `CHECKUPDATES_DB` (a tmpfs default re-downloads ~9.5 MB per boot) |

**pacoloco 1.9, Flatpak, news feed, packages (builder)**

| Fact | Result | Evidence (summary) | Design change |
|---|---|---|---|
| pacoloco config-path flag/env, unit, keys | P | `-config` flag (default `/etc/pacoloco.yaml`), no env var; shipped unit `User=pacoloco`, `ExecStart=/usr/bin/pacoloco`; keys include `cache_dir`, `purge_files_after`, `prefetch{…}`; **no `cache_prefix`** (silently ignored) | Drop-in: empty `ExecStart=` then `ExecStart=/usr/bin/pacoloco -config /etc/kiri/pacoloco.yaml`; `cache_prefix:` → `cache_dir:`; no `prefetch:` section; 5184000 s = 60 days valid (§2.3) |
| pacoloco byte/usage counters | P / R | `/metrics`: hits, misses, requests, `downloaded_files_total`, `cache_packages_total`, `cache_size_bytes`; no byte counters; reset on restart; logs give file names, no sizes; cached files take upstream mtime | "Data used this month" becomes an estimate from the journal's `downloading <url>` lines and file sizes in `cache_dir` (ctime), labelled "about", plus "files downloaded" (§6) |
| pacoloco purge and prefetch | C | purge routine runs at start; prefetch only with a `prefetch:` section; layout `<cache_dir>/pkgs/<repo>/` | None (layout noted in §2.3) |
| `flatpak` ships `Flatpak-1.0.typelib` | C | flatpak 1:1.18.6-1 contains the typelib and GIR, depends on python-gobject; `gi.require_version('Flatpak','1.0')` loads | None (§2.1) |
| `FlatpakTransaction` sizes in `ready` and abort | C | 7 ops summed to 1 147 502 453 B (incl. runtimes, GL, Locale); returning False → `flatpak-error-quark 4 Aborted by user`, nothing installed; scratch dir 7.7 MB of metadata | Sizes shown as "up to"; error code 4 = "check complete"; metadata MB counted against metered links (§4.2, §5) |
| Arch news RSS feed | C | exactly 10 items, 14 975 B, Last-Modified, no ETag, 304 on If-Modified-Since; "manual intervention" only in titles; other attention items use other words | Title-based urgent regex extended (breaking change, `<pkg> >= <ver>`); guid as seen-state; If-Modified-Since only; new gap rule for PCs offline across more than 10 items (§4.6) |
| python-pyqt6 / -sip sizes, QtDBus | C | 4.08 MiB + 60.95 KiB download, 26.31 + 0.15 MiB installed; `QtDBus.abi3.so` present | None |
| snap-pac honours `SNAP_PAC_SKIP` | C | snap-pac 3.0.1 `check_skip()` quits before pre and post with a warning | Note: the "snapper snapshots skipped" warning is expected (§1 table) |
| grub-btrfs reads `GRUB_BTRFS_SUBMENUNAME` from `/etc/default/grub` | C | grub-btrfs 4.14 sources it after its own config, so it wins | None |
| grub-btrfs writes `grub-btrfs.cfg` atomically | R (as the design assumed) | cfg renamed to `.bkp` for the whole scan, then `cat > grub-btrfs.cfg` in place; not restored when no snapshots are found | Recovery entry stays independent of it; K-g gets a variant for the `.bkp` window (§12) |

**Throwaway VMs (UEFI and BIOS; grub 2:2.16-1, grub-btrfs 4.14-1, snapper 0.13.2-2, snap-pac 3.0.1-3, linux-lts 6.18.67-1, networkmanager 1.58.1-3)**

| Fact | Result | Evidence (summary) | Design change |
|---|---|---|---|
| 1a. Generated recovery entry boots snapshot N with no input onto an overlay root | C | `KIRI-BOOT-OK subvol=@snapshots/2/snapshot … 6.18.67-1-lts` after 17 s (UEFI) / 16 s (BIOS); `/` is overlay with tmpfs upper; canary shows the pre-snapshot state; `btrfs filesystem usage /` and `snapper -c root list` fail on `/` as expected | None to §8.2; K-tests key on `subvol=`, not the random `lowerdir` (§8.2, §12) |
| 1b. `systemd-remount-fs` fails on the safety boot | C | "overlay: No changes allowed in reconfigure", exit 32; `degraded`. With the `kiri.safe=1` generator: `masked-runtime`, `running`, `--failed` empty; normal boots unaffected | The §2.1 generator is required (no longer conditional). Optional: `compress=zstd:1,noatime` in the recovery `rootflags` (cosmetic) |
| 1c. `/var/log` (`@log`) is writable on the safety boot and persists | C | `@log` mounted rw from btrfs; a file written there exists after returning to `@`; writes to `/` are lost | State written only to `@log`, a top-level mount or the new subvolume (§8.2) |
| 2. `exch` restore from the safety boot; GRUB boots the restored `@` | C | `exch $T/@ $T/@kiri-new` exit 0, IDs 256↔265; after reboot `KIRI-BOOT-OK subvol=@` on UEFI and BIOS (12 s), restored markers present, `running`; fstab uses `subvol=/@` | Restore enabled, no fallback; never switch fstab/`rootflags` to `subvolid=` (§8.3) |
| 3. NetworkManager `Metered` for a wired link | C | default `no (guessed)` / D-Bus `u 4`; `yes` → 1, `no` → 2, `unknown` → 4, live with `dev reapply` | None: 4 counts as unknown, asked once per UUID; VM tests toggle with `nmcli` (§5) |
| 4. `pacman -Sy` with the installed default config | P | core/extra sync from NZ mirrors; `[kiri]` fails: shipped `kiri-mirrorlist` is `Server = http://127.0.0.1:8080` → "failed to synchronize all databases", exit 1. Without `[kiri]`: `-Sy` 16 587 B, `-Syy` 9 652 175 B | The check treats an unreachable `[kiri]` as a repo error until `kiri-repo.conf` points at the real hosting; K-tests serve `[kiri]` at `10.0.2.2:PORT` via a test mirrorlist (§12 setup 3) |
| Harness: inline guest commands through `wsl.exe` | C | `$VAR`/`$(…)` expanded on the builder (harmless here) | Guest scripts go in files read on the builder; poweroff + `boot --keep` between boots (§12) |

**Still to verify:** pyalpm's handling of the conflict question in a prepare-only transaction (§4.2),
polkit reloading rules on file change (§9), and NM's `settings.modify.system` rule on an installed VM (§5).

---

## GUI results (2026-12-09, §13 step 4 and the GUI parts of steps 5–7)

`kiri-update` 2026.12.09-10 adds the PyQt6 window and tray (`uitext.py` texts and formats,
`uimodel.py` page choice, `uibackend.py` D-Bus/pkexec/busctl, `uiwindow.py` the 40 pages,
`uitray.py`, `uimain.py`; `/usr/bin/kiri-update` starts it, `--tray-if-needed` for autostart
and the user notify unit, `--page=` for direct links).

- **Root only through units and the admin helper.** The window starts and stops the units
  with systemd's `StartUnit`/`StopUnit` (polkit asks for a password where §9 says so) and
  runs `pkexec kiri-update-admin VERB` for settings, undo, LAN cache, cache server, mirrors,
  USB import and free-space. It reads `status.json`, `progress.json`, `plan.json`, the
  journal, `state.json` and `boot.json`. It never runs pacman (a test checks this).
- **New unit instances**, because the tick boxes and the metered question needed them:
  `kiri-update-download@system` / `@metered-system` (system only, no app pull) and
  `kiri-update-apps@metered` (apps only on a metered link). polkit: `download@system` like
  `download`; the metered ones and `apps@metered` like `install` (wheel yes, others admin).
- **Backups list** comes from `status.json` (`backups`, written by root), because `/.snapshots`
  is 0750. **USB export** no longer runs pacman as the user: `usb.outdated_packages()` compares
  the local DB with the sync DBs in Python (pyalpm `vercmp`).
- **Texts:** every result code in `codes.py` and every GUI-only code (`auth-cancelled`,
  `not-allowed`, `auth-failed`, `start-failed`, `no-answer`, `ok-saved`) has a plain-English
  title and message; counts use `ngettext`; sizes are decimal MB/GB, dates use the locale.
  Template: `pkgs/kiri-update/po/kiri-update.pot` (344 entries, including the polkit
  messages), regenerated by `po/update-pot.sh`. No translations yet (a native speaker
  translates Cook Islands Maori later; never machine translation).
- **Tests:** `tests/test_gui.py`, 48 tests, part of the 261 tests in `check()`
  (`KIRI_REQUIRE_GUI_TESTS=1`, offscreen). Every page and 10 variants are rendered in English
  and in a fake locale (markers, macrons, 3 plural forms) and every visible text must be
  translated; every result code renders; flows against a fake backend check which unit or
  admin verb each button uses (download+install, metered download-only, wait for a free
  connection, system-only, apps-only, hold → apps only on metered, battery, ext4 install,
  unknown connection question, Stop, polkit refusal, Repair, Put it back, Finish after
  repair, settings, password dismissed, Undo, LAN cache, mirrors, USB import, free space).
  PNGs: `docs/test-results/phase6/gui/` (100 files, `en-*.png` and `pseudo-*.png`).

**Real Plasma session (2026-12-09, kiri-update -12 → -14):** done; all checks pass
(docs/test-results/phase6/gui-plasma.md). It found 8 GUI bugs, fixed with tests: the
"do not switch off" warning showed behind a still-open password dialog; pkexec actions gave
no "Please wait…"; tray tooltip without size; notification sender "kiri-update"; two tray icons
after session restore (now an flock single-instance lock); "Look again" silent about a stick
without updates; Back from office cache/mirrors went to the plan; and PyQt6's
`QDBusPendingCallWatcher` has no `isError()`, so no StartUnit/StopUnit answer or error ever
reached the window (now read through `QDBusPendingReply`).

**Not done yet (GUI):** "Keep using this
version" on an older snapshot (admin `undo` refuses on a snapshot boot, so the page tells the
user to restart normally and use Undo); the cache server's data-use counter and backup sizes
in the Undo list; compiled `.mo` files (no translations exist yet).

### Second review fixes (2026-12-09, kiri-update 2026.12.09-11, kiri-cache-server -2)

- **Flows:** a download counts as done only when it ends "ok" (a paused or refused download
  is started again by "Continue on this connection" / "Download anyway", with the paid-data
  unit); sizes always come from the freshly read plan and the user's tick boxes. An unknown
  connection is asked about ("Is this internet connection unlimited?") before a download too,
  and is never called "mobile data" (window, metered pages, mirrors page, tray). "Finish the
  update" after a repair and "See the updates" after a USB import open the plan page (sizes and
  tick boxes; apps ticked only when already downloaded) instead of downloading silently. The Done
  page warns about apps only when they failed, not when they were left unticked.
- **Pages:** an unprotected (ext4) install that ended in failed checks offers "Finish the update"
  (restore has nothing to go back to); a new page `finish-pending` ("The update is almost
  finished") starts the install unit, which completes `finish` (restore refuses that state).
- **Robustness:** callbacks from threads do nothing once their page is gone (`Window.guarded`),
  and `uimain` installs `sys.excepthook` so an exception shows "Something went wrong" instead of
  aborting the process; the 90 s "did not answer" clock starts when systemd accepts the job (a
  password dialog may take longer), and a unit that runs after all replaces that message; the
  office-cache page reads connections and the pacoloco switch in a thread; restart uses
  asynchronous D-Bus calls.
- **Texts:** whole sentences only (no translated pieces glued together), counts on the tick
  boxes through `ngettext`, apps by their name (from the exported `.desktop` file) with runtimes
  and extensions as one "Shared app parts" line, "Already downloaded" instead of a bare
  "downloaded", and one word for the snapshots everywhere: **safety copy** (window, polkit, GRUB
  entry "kiriOS safety copy (from before the update)", submenu "kiriOS safety copies"). Settings:
  the connection answer is saved with "Save changes", not on click. Password dialogs: see §9
  (`start-*` admin verbs). Template: 377 entries.
- **Office cache:** only the chosen connection is in the `kiri-office` zone (switching to another
  connection clears the old one; "off" clears all), the chosen UUID is stored root-side and the
  firewall rule uses only its subnet; "on" checks every step (active, non-VPN connection,
  firewalld running, zone, enable, start) and puts everything back on failure (new codes
  `cache-server-failed`, `firewall-off`); the tick box shows the switch, not whether pacoloco runs
  right now ("paused while this computer is on mobile data"); pacoloco never starts without
  firewalld (`check-firewall`); the hourly timer and `set-connection-cost` re-check the metered
  rule; a path unit restarts a running cache when the mirrorlists change; the lists are written
  into a root-owned directory with `O_EXCL`/`fchmod`; database revalidations no longer inflate the
  data-use estimate.
- **Tests:** kiri-update 289 tests (59 in `test_gui.py`, 15 in the new `test_review2.py`),
  kiri-cache-server 31. PNGs re-rendered (102 files, new `finish-pending`).

---

## 14. Open questions for the owner

**Owner answers (2026-12-09):** build the **full design** (not the lean alternative); Q1 **yes**
(drop "Only security & drivers"; System / Apps tick boxes plus "Download now, install later");
Q2 **as proposed** (wheel users install without a password, others type the admin password).
All other questions use the **proposed** answer for now; the owner reviews them at the end of the phase.

**Owner approval (2026-12-09):** Phase 6 approved. Q3–Q14 keep the proposed answers (as listed in HANDOFF). Discover's "See Available Updates" action stays. The UEFI firmware entries (EFI BootNext, UEFI Firmware Settings) are hidden from the GRUB menu through our installer config.

1. **Drop "Only security & drivers"** (a partial upgrade on Arch) and use System / Apps tick boxes plus "Download only" instead?
2. **Who may install without a password?** Proposed: wheel users (the first user, per D10) without a password, other users with the admin password. Alternative: any local user, like Windows Update; it is only the fixed full upgrade. Repair after a power cut needs no password for anyone (it is refused once an update has finished). **Everything else** (undo an older update, settings, cache server, USB import, free up space) now asks for the admin password even for wheel users. Is that OK?
3. **After an interrupted update**, should GRUB start the safety copy automatically after 10 s (proposed), or only show it first in the menu?
4. **LAN cache:** CacheServer only (proposed; each PC still downloads about 9.3 MB of databases per check), or also serve the databases (saves data, but the LAN could hold updates back)? Allow night-time prefetch for night data plans? Accept for v1 that any device on the office subnet can make the cache download packages (controls: office-only firewall zone, subnet limit, stop on metered, usage shown), or require an allow-list front end first?
5. **Ship `kiri-cache-server` (pacoloco, 4.4 MB) on every PC**, switched off (proposed, works offline), or install it only on request?
6. **Arch news triage:** every news item now holds system updates until a maintainer bumps `kiri-news-reviewed` (CI bumps it automatically when there are no new items). Who reviews, and how fast (48 h proposed)? Is a **7-day grace** right for the rule "hold when the Arch databases are newer than the last review" (this needs the policy bumped at least weekly)? Until the real `[kiri]` key and hosting exist, the test key is used.
7. **Skip Arch's weekly keyring refresh on metered links** with a drop-in (proposed)? kiri-update still refreshes keys when they are needed.
8. **Toolkit:** PyQt6 for kiri-update and the Phase 7 welcome app (proposed), or PySide6?
9. **Backups kept:** the last 5 updates (installer setting) or 3 on small disks? Keep the replaced system for 7 days after a restore?
10. **Automatic checks:** weekly and only on connections marked unlimited (proposed), or daily, or also on connections NetworkManager *guesses* are unlimited? May any user answer "Is this connection unlimited?" (proposed: yes, for the active connection only)?
11. **ext4 installs:** keep them with a warning and an admin-only install (proposed), or remove ext4 from the installer?
12. **Optional extras:** a "Switch off when finished" tick box for end-of-day office updates? Flatpak apps on USB sticks in v1?
13. **LibreOffice:** `libreoffice-fresh` brings large monthly updates. Keep it, or consider `libreoffice-still` (an Arch package) for prepaid users?
14. **Remedies:** allow the signed policy to carry the small typed fixes in §4.4 (`overwrite` globs, remove-then-install, restart-needed), applied inside the snapshot-protected install? Without them, some Arch news items would hold updates for the whole fleet until a manual fix on each PC.

**Housekeeping noticed on the builder (not part of this phase):**
- `/var/lib/pacman/sync` still holds `cachyos.db`/`.files`.
- `pacman -Q` warns `unknown key '%INSTALLED_DB%'` for 10 packages, which suggests they were installed by a CachyOS-patched pacman. Re-installing those packages from Arch would make the Arch-only guardrail clean.

---

## Review notes (2026-12-08 revision)

37 review findings were checked against this design and the verified facts. Duplicates were merged
(record-transaction/INVOCATION_ID ×2, NetworkManager `modify.system` ×2, staging lock ×2, "nothing
changed" detection ×2). All were accepted, except the parts below:

- **"Never pass `--noconfirm` where pacman can answer 'delete corrupted file'" (keyring finding):
  rejected in part.** The staging keyring ($S/gnupg, built from the planned keyring packages, with key
  lookups disabled) removes the real problem: key imports into `@` and legitimate files being deleted
  for an unknown key. A file that still fails against the newest keyring is damaged or forged; deleting
  it is the right result and is needed so the next try (from the mirror, §6 step 4) can fetch it again.
  The deletion is logged. Downloading with `SigLevel = Never` was also rejected: it changes `SigLevel`,
  which this design never does, and it would hide a rogue cache until install time.
- **"Never delete the recovery file on the boot-time 'nothing changed' path": accepted with one
  narrow exception.** In journal phase `armed`, pacman has provably not started (the `installing`
  entry is fsynced to `@log` immediately before pacman is executed), so the boot service may tidy the
  recovery file and N there. In every later phase it never does. This relies on fsync being honoured
  by the disk; real-drive behaviour is a Phase 9 test.
- **"Treat `[ALPM] transaction started` as changed" (one of two fixes offered): used only in-process.**
  At boot, `pacman.log` is not trusted at all (it is not fsynced and lives on `@log`); the journal phase
  decides instead.
- **Overlay root: "mask `systemd-remount-fs` in safety mode" is not done unconditionally.** It can't
  be masked at runtime from a normal unit (it runs before them), and it may not even fail. It is
  verified first; if it fails, a tiny generator masks it only when `kiri.safe=1` (§2.1).
- **Real `db.lck`: "or accept the race" was not chosen.** Check and download now hold the real lock
  (the stronger option).
- **LAN cache allow-list front end: deferred, not adopted.** pacoloco can't restrict paths; a front end
  is extra code to maintain. The risk is listed for the owner (§14 Q4) with the controls that are in
  v1 (office-only zone, subnet limit, stop on metered, usage counter).
- **NetworkManager policy facts:** one finding reports them verified from NM 1.58.1's shipped files,
  the other could not check (networkmanager is not on the builder). The design no longer depends on
  them, because the answer is kept by kiri-update and NM settings are never written; re-checking on an
  installed VM is still listed.
- **Arch feed length (~10 items):** not fetched from the builder; marked [verify] in §4.6 (since
  verified 2026-12-09: exactly 10). The design no
  longer depends on it (rule 4 uses only signed data).
