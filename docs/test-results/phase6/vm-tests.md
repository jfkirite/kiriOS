# Phase 6: the other VM tests (design §12), 2026-12-09

These are the §12 tests that are not power-cut K-tests (those are in [k-tests.md](k-tests.md)).
All of them ran in QEMU on the builder (`kirios-build`), on overlays of the aged bases
`~/kirios-vm/p6/base-aged-{uefi,bios}.qcow2` (setup: [ENVIRONMENT.md](ENVIRONMENT.md)). The bases
had kiri-update **2026.12.09-11** (`prepare-aged --update-kiri`). Every package was signed with
the throwaway **test** key. Nothing was published or pushed.

The tests found **four kiri-update bugs**, all fixed in **2026.12.09-12** (table below). The fixed
code was first tested from a separate fixture repo (`www2/kiri12`, a quick `makepkg` of the same
tree, also test-key signed). That kept `repo/test` unchanged while the K-test regression ran on it.
The `-kiri12` logs installed that build in the guest (`pacman -U`) before the test. The official
`build-packages.sh --test-key` build of -12 came afterwards (see "After the tests").

## Results

| # | Test (§12) | Result | Evidence (`logs/vm/`) | What was checked |
|---|---|---|---|---|
| 1 | Metered, both directions | **PASS** (-11) | `metered.log`, `metered/gui-metered-*.png` | `metered=yes` and `unknown`: the autocheck timer's service is skipped by `ExecCondition`; the plain check and download units exit `metered`. The Updates window ("Check for updates" pressed as `testu`) shows the metered page (`metered-check`) or the unknown-connection page (`ask-connection`) and starts nothing. Each case made **0 requests** in the pacoloco and darkhttpd logs; guest rx was about 0.7–0.9 kB. `metered=no`: the autocheck ran (8 mirror requests). A download with a plan on a metered connection exits `metered` with 0 requests |
| 2 | Metered without the GUI (`busctl StartUnit` as the test users) | **PASS** (-11) | `security.log` | `StartUnit` of check/download as `testu` and `student`: polkit allows it, the helper refuses (`metered`), 0 requests. `student` starting `@metered` units: polkit says `auth`, there is no agent, so it is refused and the units never ran |
| 3 | Security boundary as `student`, no polkit agent | **PASS** (-11) | `security.log` | `student` (not wheel): install, apps, `install@unprotected` and `apps@metered` refused by polkit, never ran. All 13 `pkexec kiri-update-admin` verbs refused (exit 127, no agent). Wheel `testu`: undo, cache-server, lan-cache, set and free-space are `auth` (password), never a silent yes. Restore after a finished update: refused for both, fingerprint unchanged. Measured polkit answers match the design (student: check/restore yes, install/@metered/@unprotected auth; wheel: install, check@metered and restore yes, @unprotected and admin actions auth; set-connection-cost yes for the active connection only) |
| 4 | pkexec input fuzzing | **PASS** (-11) | `pkexec-fuzz.log` | 60 hostile inputs (path tricks under `/run/media`, symlinks, `..`, other users' media, bad UUIDs, bad keys and values, control characters, long strings, unknown or empty verbs) were all refused with a stated reason. A fingerprint of config, connections, rules, snapshots, units, firewalld zone and cache was unchanged afterwards |
| 5 | Size accuracy | **PASS** (-11) | `size-disk.log`, `size-disk/` | Seeding the 5 largest packages lowered `download_bytes` by exactly their sizes (797 263 789 B). The download then served exactly `download_bytes` (1 365 993 566 B of package files), each file once, none missing, none unwanted (`served.py` over the pacoloco and darkhttpd logs) |
| 6 | Disk (small disk) | **PASS** (-11) | `size-disk.log` | The disk was filled with `fallocate` to just under the rule's need. The install was refused with `disk` before any change (snapshots, packages, journal, `/boot/grub` unchanged). After the file was removed, the real install used 3.39 GB with 7.18 GB free at the refusal, so the rule is conservative, as designed (download + full installed size + 1.5 GiB + 1 GiB for a kernel) |
| 7 | Download stop and resume | **PASS** (-12) / FAIL (-11) | `download-stop.log` (-11), `download-stop-kiri12.log` | Stop: `systemctl stop` after 40 s at 40 Mbit/s. pacman (the parent and the `alpm` child) was gone, no `db.lck` in staging or real, result `stopped`. **-11: no `.part` was kept (bug 2).** -12: 3 `.part` files (8.1 MB) were in the cachedir root and no `download-*` dir. A direct probe (`pacman -Sw --debug` for the largest one) printed "tempfile found, attempting continuation from 2822144 bytes" and "response code 206". The resumed download received the missing bytes plus 41‰ framing overhead and completed |
| 8 | Connection turns metered during a download | **PASS** (-12) | `download-stop-kiri12.log`, `stopdbg.log` | `connection.metered yes` plus `nmcli device reapply` at 20 Mbit/s: the download stopped after 5.5 s with `paused-connection-changed` and no `$S/db.lck` (the 5 s watch). The first two FAILs were a harness bug: `systemctl is-active -q` is false while a oneshot unit is "activating" |
| 9 | News gate (local feed fixture) | **PASS** (-11) | `news.log` | Signed fixture repos changed only the policy. Control (shipped policy, empty feed): not held. A feed item after `kiri-news-reviewed`: held (`news-unreviewed`); the apps unit still ran and the system download was refused (`hold`). Bumped `kiri-news-reviewed`: released. `kiri-news-hold-<slug>`: held. `kiri-hold-system`: held. Review date older than the staged DBs with the feed down: held (`dbs-newer-than-review`). The first run's control FAIL was fixture order: pacman keeps a staged `kiri.db` when the server copy is older (If-Modified-Since), and `repo/test` was older than the fixture repos. The control now runs first |
| 10 | Remedy (file-conflict fixture) | **PASS** (-12) / FAIL (-11) | `remedy.log` (-11), `remedy-owned-file-kiri12.log`, `remedy-unowned-kiri12.log` | Fixture: `kiri-test-b` 1-1 → 1-2 now ships `/usr/share/kiri-test/conflict.txt`, which exists on disk and is owned by no package (the usual Arch news case). Without a remedy: the prepare-only check does not see a *file* conflict (libalpm checks files only at commit; design §4.2 accepts this). The install stops at "exists in filesystem" with `needs-maintainer`, `changed: false`, journal `aborted`, no recovery file, snapshot removed, packages unchanged. **-11 reported `pacman-failed`, `changed: true`, journal `failed-checks` (bug 3).** With the signed `overwrite` remedy (policy -7): not held, the plan carries the remedy, the install runs `-Su --overwrite /usr/share/kiri-test/conflict.txt` inside the snapshot window, journal `done`, and the file is owned by `kiri-test-b` 1-2. Extra case (`remedy-owned-file-kiri12.log`): when the file belongs to another installed package, `--overwrite` leaves it owned by two packages. `finish` catches this with `pacman -Dk` → `failed-checks`. The safety net works, but an `overwrite` remedy is only right for files no package owns (note for maintainers below) |
| 11 | DKMS failure | **PASS** (-11) | `dkms-failure.log`, `dkms-failure/gui-failed-checks.png` | Test-only DKMS module whose build always fails (`MAKE="…; false"`). The update ends `failed-checks` (`dkms`) and keeps the recovery entry. The window shows "The update did not finish properly". "Put it back" (restore unit) gives `ok`. After restart: `@`, linux-lts 6.18.63-2, no failed units, no recovery file |
| 12 | USB export/import, `-nic none`, tampered stick | **PASS** (-12) / FAIL (-11) | `usb.log` (-11), `usb-kiri12.log` | 8 GB **FAT32** image (`usb-storage`), mounted by udisks as `testu`. **-11: export failed with `[Errno 22] Invalid argument` on `alsa-card-profiles-1:1.6.12-1-…` (bug 1).** -12: export of 784 files (2.17 GB). Import on a second VM with **no network card**: accepted (778 files copied, 389 packages). The offline install finished (`done`, linux-lts 6.18.67). Tampered sticks (each on a fresh VM, offline): a package file deleted → refused `usb-bad` checksum, file listed, nothing changed; a package missing from both the stick and the manifest → refused with the list (`missing: ["glibc"]`), nothing changed; stick news edited to drop an item → same decision as the untouched stick; stick news with an extra item after the review → adds a hold (`news-unreviewed`). The first -12 run's 3 FAILs were a harness race (udisks mount before the new session was active); `g-mount.sh` now retries |
| 13 | LAN cache: second cache, stop mid-download, rogue cache | **PASS** (-12) / FAIL (-11) | `lan-cache.log` (-11), `lan-cache-kiri12.log`, `lan-cache-kiri12/` | `lan.mode=address`, `10.0.2.2:9130` (pacoloco chained to the test mirror). G gets `CacheServer` lines. The office cache was killed after it had served 132 files: the rest (644 files) came from the mirror and the download completed. Rogue cache (right sizes, corrupted bytes): the damaged files were fetched again from the mirror, the download completed, `lan_bad_date` was set to today, and the same day the cache is skipped (no `CacheServer`, no requests). The settings page says so (`gui-lan-settings.png`). **-12 run: the rogue cache's first damaged file was the `archlinux-keyring` of the keyrings-first step, and -11 stopped there with `download-failed` (bug 4).** The -11 run passed the rogue case only because the keyring was already cached |
| 14 | Cache server firewall zone | **PASS** (-11, kiri-cache-server -2) | `cache-server-firewall.log` | Two NICs (10.0.2.0/24 and 10.0.3.0/24, host ports 19129/19130 → guest 9129). Before `on`: closed on both. `kiri-update-admin cache-server on <NIC1 uuid>` (pkexec as `testu`; a test-only rule stood in for the admin password): `ok`, NIC1 in `kiri-office` and pacoloco answers on NIC1 (HTTP 200) but **not** on NIC2. After `off`: closed again |
| 15 | Keyring first (key only in a newer test keyring) | NOT RUN | – | Needs a second test signing key and a test `kiri-keyring` that adds it. The keyring step itself ran in every update above (`pacman -S --needed archlinux-keyring` before `-Su`) and in the rogue-cache case |
| 16 | Forged policy in another repo (`extra.db`) | NOT RUN | – | Needs a re-signed copy of the Arch archive's `extra.db` with a forged `kiri-update-policy`. Only the signed `[kiri]` DB is read (unit tests `test_news_policy.py`) |
| 17 | Flatpak size accuracy | NOT RUN | – | No offline Flathub fixture (an OSTree repo with a known delta). Apps were not part of these plans (`"apps": null`) |
| 18 | Avahi discovery between two VMs | NOT RUN | – | QEMU user networking has no multicast between guests. Needs a bridge or socket network. The cache server's firewall part (14) and the address mode (13) were tested |
| 19 | Real GUI walkthrough in a Plasma session (polkit dialogs, tray) | **PASS** (-14), run separately | see [gui-plasma.md](gui-plasma.md) | Not run in this block (no graphical session in these test VMs; the window was driven offscreen as the user with `g-guishot.py` for 1, 11 and 13). It was done afterwards in a real Plasma 6 session on kiri-update -12 to -14: all checks PASS, 8 GUI bugs fixed in -13/-14 (gui-plasma.md) |

## kiri-update bugs found and fixed (2026.12.09-12)

| # | Bug | Found by | Fix | Unit tests |
|---|---|---|---|---|
| 1 | **USB export failed on FAT32/exFAT sticks.** These refuse `:` in file names, and every package with an epoch has one (`mesa-1:26.3.1-3-…`). The export stopped with `EINVAL` on the first such file | test 12 | `usb.py`: on the stick, `:` is written as `%3A` (file and manifest keys). The import copies every manifest file (no symlinks, `O_NOFOLLOW`, sha256 checked again on the copy, disk space checked first) into the root-only `$S/usb-pkg/` under the real name. pacman reads from there only, the needed files are moved into the pacman cache, and the dir is removed | `tests/test_usb_fat.py` (6) |
| 2 | **Stop threw away what was downloaded.** pacman exits on SIGINT and leaves its `download-XXXXXX` dir with the batch's finished files and the `.part` in flight. The helper's cleanup deleted that dir, so up to a 64 MB batch plus every partial file was fetched again (design §4.3 step 8 said `.part` files are kept) | test 7 | `download.py`: `salvage_download_dirs()` before every removal of the dirs. It moves this plan's finished files, `.sig` and `.part` to the cachedir root: regular files with plan names only, never over an existing file, a `.part` only if no finished file exists and it is longer | `tests/test_download_salvage.py` (6) |
| 3 | **A file conflict after the keyring step counted as "changed".** The keyrings-first `pacman -S` is its own transaction. When the following `-Su` stopped at "exists in filesystem" (nothing changed), the whole-install check saw the keyring transaction, so the PC went to `failed-checks` ("did not finish properly", put it back) instead of "needs a fix, nothing changed" | test 10 | `install.py`: `run_pacman(..., on_step)` records where each step starts. If every earlier step was the keyring `-S` and the failed step itself changed nothing (no `transaction started` since it began, local DB as before it), the result is `aborted` with `changed: false, keyrings_updated: true`. After a `-Rdd` remedy step it stays "changed" | `tests/test_install_keyring_step.py` (4) |
| 4 | **A damaged keyring file from the office cache stopped the download.** The keyrings-first `-Sw` raised `download-failed` at once. It had neither the office-cache fallback nor the network retries of the main batches | test 13 | `download.py`: the keyring step now marks a cache that gave a damaged file as bad for today, rewrites G without the cache and tries again. Network errors get the same 3 tries | `tests/test_download_keyring_cache.py` (3) |

Unit tests: 308 on the builder host, all pass apart from the GUI module, which needs PyQt6 (not
installed there). The full suite, GUI included, ran in the clean chroot's `check()` during the
official -12 build (`build-packages.sh --test-key --only kiri-update`), and the package built.

## Notes for maintainers

- **`overwrite` remedies are for files that no package owns**, or whose owner drops them in the
  same update. If a package that stays installed keeps owning the file, `--overwrite` gives it two
  owners. `finish` then fails `pacman -Dk` and the PC goes to "did not finish properly" (put it
  back). In that case use `remove-then-install`. This is now in docs/UPDATES-MAINTAINERS.md §3.
- **File conflicts are found only at install.** The prepare-only check sees package conflicts,
  not file conflicts. A file conflict without a remedy therefore costs one download, then
  "needs a fix" with nothing changed (now also when the keyring was updated first).

## Harness

The scripts are in `logs/vm/harness/`. They are TEST ONLY and not shipped.

- `t-<name>.sh`: the host side of each test. Run them with `t-run.sh name…`.
- `g-*.sh` / `g-*.py`: guest helpers, pushed over the guest agent.
- `xlib.sh`: host helpers. `KU=kiri12` installs the fixture build first.
- `xserve.sh`: the extra sources:
  - `mirror2`: pacoloco on :9131, chained to the D1 mirror;
  - `www2`: darkhttpd on :8091;
  - the LAN cache on :9130;
  - `rogue.py`: the rogue cache, which serves corrupted bytes of the right size.
- `mkrepo.sh` / `fixrem.sh`: the signed policy and remedy fixture repos.
- `tmpbuild.sh`: the quick fixture build.
- `vmx.sh`: `scripts/test-update-vm.sh` plus `KIRI_X_QEMU_EXTRA`, used for the USB stick and the second NIC.

Users in the guest:

- `testu` (uid 1000, wheel) and `student` (uid 1001) each get a logind session on seat0 on their own VT, without a polkit agent. That is what polkit sees for a desktop user whose agent is not running.
- `pkcheck` runs as root against the user's process.

`stopdbg.log`, `remdbg.log` and `remdbg2.log` are the diagnostic runs behind bugs 2 and 3. Another
diagnostic showed that the first remedy fixture rebuilt `kiri-test-b-1-2` under the same file name
in two repos, which pacman correctly reported as corrupted; `fixrem.sh` fixed the fixture.

## After the tests

See the end of [README.md](README.md) for the official -12 build and the K-test re-check on it.
