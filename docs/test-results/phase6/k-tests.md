# Phase 6 power-cut K-tests (2026-12-09)

These are the K-tests from docs/PHASE6-DESIGN.md section 12. Each one ran on a fresh overlay of
the aged bases (`aged-uefi`, `aged-bios`). The setup is in [ENVIRONMENT.md](ENVIRONMENT.md).
Every update is the same D0 → D1 update: 385 packages, 2.15 GB download, linux-lts
6.18.63 → 6.18.67, plus the nvidia-580xx DKMS rebuild.

- **Runner:** `scripts/test-update-k.sh` (one function per test), with the guest parts in
  `scripts/lib/p6-k/`.
- **Power cut:** QEMU `kill -9`. It happens when the trigger line shows on the serial console
  (`KIRI-TRIG … KIRI-END` from the guest watcher) or at a `KIRI_UPDATE_TEST_PAUSE` point. For
  cuts inside pacman, the install unit is frozen first (`systemctl freeze`) so the cut lands
  exactly at the trigger.
- **After the cut:** `boot --keep` with **no input**, then `wait-boot`, then checks over the
  guest agent.
- **"Repair" and "finish":** these run the real systemd units (`kiri-update-restore.service`,
  `kiri-update-install.service`). "Finish" runs with the VM **offline** (`-nic none`).
- **Logs:** `logs/k/TEST-fw.log` has every guest check line, and `logs/k/TEST-fw/serial.log*`
  has the serial console of every boot. The machine-readable results are in
  `logs/k/results.tsv`. Runs made before a fix are in `logs/k/superseded/`.

**Pass criteria (all tests):**

- After the cut: `KIRI-BOOT-OK` within 300 s with no input, on the expected subvolume.
- After Repair:
  - root is `@` at the old versions
  - `pacman -Dk` clean, and `pacman -Qkk` shows nothing new
  - `systemctl --failed` empty
  - no `kiri-recovery.cfg`, no `db.lck`
  - the `/home` canary is unchanged, and the canary written just before the cut is v2
- Offline finish:
  - 0 bytes left to download
  - journal `done`
  - `pacman --dbpath $S -Qu` empty and pending plan count 0
  - the next boot runs 6.18.67, `modinfo -k 6.18.67-1-lts nvidia` works, and
    `systemctl --failed` is empty

## Results

kiri-update **2026.12.09-7** is pkgrel 7. **-8** adds one `btrfs filesystem sync` in restore
(bug 8). **-9** adds `stdbuf -oL` in front of pacman (bug 9).

| Test | Cut point (as hit) | Boot after the cut (no input) | Follow-up | UEFI | BIOS |
|---|---|---|---|---|---|
| K0 | none (baseline install) | — | install → done, new kernel, nvidia module, no failed units; T = 133 s (-7), 178 s (-9, with a second VM running) | PASS (-7, -9) | — |
| K1 | download at 30 % (663 MB of 2154 MB on disk; guest limited to 80 Mbit/s) | normal `@` 6.18.63; versions, sync DBs unchanged; no recovery file, `db.lck`, `download-*` | 594 MB kept; 2nd download fetched exactly the remaining 1 560 083 164 B; install → done | PASS (-7) | — |
| K2a | pause `snapshotting` (+ variant with a manual pre snapshot) | normal `@`; orphan pre deleted; journal `aborted` | — | PASS (-7) | — |
| K2b | pause `armed-dbs` | normal `@`; sync DBs = sync.bak; N deleted; `aborted` | — | PASS (-7) | — |
| K-g | pause `grub-btrfs`, grub-btrfs.cfg truncated; variant: cfg renamed to `.bkp` | normal `@`; `grub-script-check` OK, menu works | — | PASS (-7) | — |
| K3a | pause `recovery-written` (journal `armed`) | safety copy `@snapshots/3/snapshot` | Repair (N from journal) → `@` old versions → offline finish → done | PASS (-7) | — |
| K3b | as K3a, plus `@log` journal deleted | safety copy | Repair (N from `/proc/cmdline`) → finish → done | PASS (-7) | — |
| K3 | pause `installing` (before pacman) | safety copy | Repair → offline finish (0 B) → done | PASS (-7) | PASS (-8) |
| K4 | `(5/384) upgrading glib2` | safety copy | Repair → finish → done | PASS (-7, -9) | — |
| K5 | `(321/384)` / `(325/384)` ≈ 80 % | safety copy | Repair → finish → done | PASS (-7) | PASS (-8) |
| K6 | `(253/384) upgrading linux-lts` | safety copy | Repair → finish → done, `uname -r` 6.18.67-1-lts | PASS (-7) | — |
| K7 | `running '70-dkms-install.hook'` | safety copy | Repair → finish → done, `modinfo -k 6.18.67-1-lts nvidia` 580.196.11 | PASS (-7) | — |
| K8 | `running '90-mkinitcpio-install.hook'` | safety copy | Repair → finish → done | PASS (-7) | PASS (-8) |
| K9 | pause `after-pacman` | safety copy | Repair → finish → done | PASS (-7) | — |
| K9b | in finish's DKMS step (module uninstalled first, pause `finish-dkms`) | safety copy | Repair → finish → done, nvidia module built | PASS (-7) | — |
| K9c | pause `checks-passed` | normal `@` 6.18.67; boot service completes the pass; journal `done` | — | PASS (-7) | — |
| K10 | 50 % cut; then restore cut before `exch`; then after `exch` | safety → safety again → **`@` restored** (journal `restored`, reason `restore-finished-at-boot`) | finish → done | PASS (-8) | PASS (-8) |
| K11 | random 0–T after "transaction started", ×10 UEFI (+2 on -9), ×3 BIOS (table below) | safety copy every time | 4 UEFI + 1 BIOS samples: Repair → finish → done | 12/12 PASS (10 on -8, 2 on -9) | 3/3 PASS (-8) |
| K12 | part 1: 40 % `(154/384)`, then the normal entry picked by hand | GRUB: `/@/boot/vmlinuz-linux-lts not found`, back to the menu; the safety entry is still the default and boots | Repair → finish → done | PASS (-8), see finding A | — |
| K12 | part 2: pause `installing`, then the normal entry picked by hand | normal `@`; `unfinished-normal`; recovery file kept; `kiri-hwdetect --install` refuses ("The last update did not finish … Nothing was changed.") | Put it back → old versions → finish → done | PASS (-8) | — |

Safety boots took 16–20 s from power-on to `KIRI-BOOT-OK`. Normal boots took 12–17 s.

### K11 samples

| Sample | FW | Delay | Where the cut landed (progress.json at the cut) | Repair + finish |
|---|---|---|---|---|
| 052718 | UEFI | 37.2 s | (94/384) upgrading | yes, PASS |
| 053440 | UEFI | 91.1 s | hooks | yes, PASS |
| 054340 | UEFI | 3.2 s | pre-transaction hooks | yes, PASS |
| 054436 | UEFI | 83.8 s | hooks | — PASS |
| 054723 | UEFI | 60.1 s | (253/384) linux-lts | — PASS |
| 055002 | UEFI | 71.9 s | (295/384) | — PASS |
| 055033 | UEFI | 31.0 s | "hooks"* | — PASS |
| 055240 | UEFI | 124.5 s | hooks | — PASS |
| 055244 | UEFI | 43.3 s | (114/384) | — PASS |
| 055457 | UEFI | 16.7 s | "hooks"* | — PASS |
| 055659 | BIOS | 73.9 s | (384/384) | yes, PASS |
| 060508 | BIOS | 24.5 s | (13/384) | — PASS |
| 060651 | BIOS | 0.7 s | (1/1) archlinux-keyring (keyring step) | — PASS |
| 063537 (-9) | UEFI | 46.5 s | (39/384), live (line-buffered) | yes, PASS |
| 064251 (-9) | UEFI | 167.7 s | post-transaction hooks | — PASS |

\* These cuts happened during package upgrades, but progress.json still said "hooks" from the
pre-transaction hooks. pacman's output was block-buffered (bug 9). Every first boot was the
safety copy with journal `installing`, pre = 3.

## Bugs found and fixed in kiri-update

Every fix has a regression test in `pkgs/kiri-update/tests/test_ktest_fixes.py` (213 unit tests
pass). The package was rebuilt with the test key, the aged bases were updated
(`prepare-aged all --update-kiri`), and the affected tests were rerun.

| # | Found by | Bug | Fix | pkgrel |
|---|---|---|---|---|
| 1 | K0 | `finish` ran `pacman --noprogressbar -Dk`. pacman 7.1 rejects transaction options on query operations ("invalid option"), so **every update ended in `failed-checks`** and kept the recovery entry. `-Qu` (finish) and `-Qi`/`-Qu` (check) also failed without any error. | `PACMAN_Q` (no `--noprogressbar`) for `-Q/-D/-T/-F`. A failing `-Qu` is now a check failure (`pacman-qu`). | 4 |
| 2 | K0 safety copy | `systemctl mask --runtime --now` on running timers left `kiri-update-autocheck.timer` and `snapper-cleanup.timer` "failed (resources)", so the safety copy was "degraded". | Stop, then mask, then reset-failed. | 4 |
| 3 | K1 (first run) | A cut soon after check and download lost the staged DBs and the 2.15 GB in the cache (btrfs had not committed them yet; pacman never fsyncs), but `plan.json` survived, so the result was `plan-changed`. | `sync -f` after `-Sy` and after every download run. | 4 |
| 4 | K4 | Under the units (no TTY, `--noprogressbar`), pacman 7.1 prints `upgrading x...` without `(n/m)`, so install progress **never moved**. The hook phase was never shown either: `running '…'` only appears in pacman.log. | Parse both forms; `ProgressCounter` counts with the plan's package total; `:: Running …hooks` marks the hook stage. | 5 |
| 5 | K4 journal | `RefuseManualStop=yes` was in `[Service]`. systemd ignored it ("Unknown key"), so the install and restore units **could be stopped** by hand. | Moved to `[Unit]` (3 units); a test checks the section of every Unit-only key. | 5 |
| 6 | K1 (rerun) | pacman 7.1 keeps every finished file of a `-Sw` run in its `download-XXXXXX` dir until the whole run ends. Boot then removes that dir. A cut at 30 % (662 MB) kept **1.3 MB**, so the user pays for the data twice. | Download the plan in batches of about 64 MB (`-Sw repo/name…`). Each batch is synced before the next starts. A cut now loses at most one batch: the K1 rerun kept 594 of 663 MB. | 6 |
| 7 | K6–K9 (regression from fix 6) | A batch is not a complete transaction, so `-Sw` failed dependency resolution: `poppler 26.11 breaks poppler=26.10 required by poppler-glib`. | `-Sw --nodeps --nodeps`; `-Sup` has already resolved the whole plan. | 7 |
| 8 | K10 | A cut right after `exch @ @kiri-new` booted the **old** `@` again: the swap was not committed yet. `@kiri-new` was left behind, and the user had to Repair a second time. | `btrfs filesystem sync` right after `exch`. The rerun boots the restored `@`, and boot completes the restore (`restore-finished-at-boot`). | 8 |
| 9 | K11 | pacman's stdout into a pipe is block-buffered, so progress lagged about 100 packages (31 s into the transaction it still said "hooks"). | `stdbuf -oL pacman …` in install. | 9 |

## Finding A: decided 2026-12-09, option (a), documented (no Arch change)

**Owner decision (2026-12-09):** accept and document it. GRUB's "file not found" error
returns to the menu, where the safety entry is still the default, so pressing Enter (or
waiting) starts the safety copy and the Repair page. No change to Arch's mkinitcpio hooks.
The user guide (docs/USER-GUIDE.md, Phase 9, "How to roll back") must say: "If the computer
shows an error after a power cut during an update, press any key. The start menu comes back
with the first entry, **kiriOS safety copy (from before the update)**, already selected:
press Enter and the computer starts the safety copy." That is the exact
GRUB title (`grubrecovery.TITLE`, renamed on 2026-12-09 from "kiriOS as it was before the
update (safe)" so that GRUB, the Updates window and the guide all say "safety copy"; the
snapshot submenu is now "kiriOS safety copies"). The window's "Ready to install" page says
the same in one line: "If it shows an error after a power cut, press any key: the safety
copy is already chosen in the menu." K12 is reported as "met for cuts before pacman or
after the kernel hooks; for cuts in between, GRUB error, then the safety copy (Finding A)".

**During any update that upgrades the kernel, the normal GRUB entry cannot boot.** Arch's
`60-mkinitcpio-remove.hook` deletes `/boot/vmlinuz-linux-lts` and the initramfs at the
**start** of the transaction. A cut anywhere in pacman therefore leaves `@` with no kernel until
`90-mkinitcpio-install.hook` runs. If the user picks the normal entry, GRUB prints:

```
error: fs/btrfs.c:find_path:2011:file `/@/boot/vmlinuz-linux-lts' not found.
error: loader/i386/linux.c:grub_cmd_initrd:1081:you need to load the kernel first.
Press any key to continue...
```

GRUB then returns to the menu, where the safety entry is still highlighted, and Enter boots it.
The design's K12 ("pick the normal entry → `unfinished-normal`") is therefore only possible
when the cut comes before pacman or after the kernel hooks. K12 part 2 tests that case, and it
passes.

Possible ways forward for the owner:

- (a) Accept it and document it ("if you chose the other entry, press a key and pick the first
  one").
- (b) Have the recovery cfg hide the normal entry while the update runs.
- (c) Override the mkinitcpio remove hook. This changes Arch's behaviour, which CLAUDE.md rule
  2 says needs the owner's OK first.

Nothing in the K-tests depends on the choice: with no input, the safety copy always boots.

## Not a bug: test adjusted

`kiri-hwdetect --install` consults `kiri-update-busy` only when it would change packages. The
VM's virtio GPU needs no change, so it printed "Nothing to change" and returned 0. The K12 check
now gives kiri-hwdetect a fake RTX 3070 sysfs (`10de:2484` → nvidia-open-lts), and it refuses
with exit code 4 and installs nothing.

## Harness problems found and fixed (not kiri-update)

- **K1 trigger:** at first it fired at 99.9 %, because the pacoloco download is too fast. The
  guest now uses a `tc` ingress police at 80 Mbit/s. A 256 KB burst crushed TCP to about
  0.2 MB/s, so it is now 8 MB.
- **K7 canary:** it was parsed from a half-written serial line. kwatch now writes the canary
  first and ends the line with `KIRI-END`, and the host waits for `KIRI-TRIG.*KIRI-END`.
- **K9b:** `dkms remove` asked a question. It is now `dkms uninstall -k <new kernel>`.
- **K12 keys:** the screendump detector pressed Down + Enter about 1 s after power-on, and Enter
  was lost. The test now waits for GRUB's countdown on the serial console, and it recognises the
  GRUB error above.
- **Runner:** an `[[ … ]] && …` as the last command of `run_test` stopped multi-test runs under
  `set -e` after the first PASS. It is now an `if`. BIOS K5/K8 were rerun.

## Key outputs (excerpts)

K3a safety boot and Repair (`logs/k/K3a-uefi.log`):

```
[04:25:02] POWER CUT at pause recovery-written
[04:25:19] booted: KIRI-BOOT-OK subvol=@snapshots/3/snapshot /tmp.wF7MqR 6.18.63-2-lts (17s after start)
    | K: journal=phase=armed pre=3 id=2026-12-09T142502Z-8db062
    | K: boot-json={  "mode": "safe",  "phase": "armed",  "snapshot": 3, ...}
[04:25:43] booted: KIRI-BOOT-OK subvol=@ - 6.18.63-2-lts (13s after start)
    | K: qkk-summary=384 packages checked, 1 with altered files, 8 warnings   (same as before the update)
[04:26:54] guest: finish        (no network card)
    | PASS: nothing left to download (0 bytes)
    | PASS: journal done
    | PASS: pending plan empty (count 0)
[04:30:38] booted: KIRI-BOOT-OK subvol=@ - 6.18.67-1-lts (13s after start)
```

K10 after-exch cut (`logs/k/K10-uefi.log`, pkgrel 8):

```
[05:09:08] POWER CUT at pause restore-after-exch
[05:09:21] booted: KIRI-BOOT-OK subvol=@ - 6.18.63-2-lts (13s after start)
    | K: journal=phase=restored pre=3 ... reasons=["restore-finished-at-boot"]
```

K1 (`logs/k/K1-uefi.log`, pkgrel 7):

```
[04:02:01] POWER CUT at: KIRI-TRIG canary=5a9a3e626ec11f69 dlpct:30 download 663362481/2154301069 bytes KIRI-END
[04:02:19] NOTE: on disk at the cut 663362481 B; kept after the reboot 594217905 B
[04:02:40] NOTE: second download fetched 1560083164 B (expected exactly the remaining 1560083164 B)
```

Before fix 6, the same cut (`superseded/pkgrel5/K1-uefi.log`) left 2 153 027 563 of
2 154 301 069 B still to fetch.

## Not run, and limits

- Pkgrel coverage: K1–K9c ran on kiri-update -7. -8 adds only a sync after `exch` in restore,
  and -9 adds only `stdbuf`. Repair was exercised on -8 by K10, K11 (4 full samples) and K12,
  and the install path on -9 by K0, K4 and K11 (see below).
- K11 BIOS: 3 samples, as the task asked. The design table says ×5.
- NVIDIA on real hardware, a real power cut on a real disk (write cache), and slow eMMC/HDD
  timings were not covered: QEMU `kill -9` with a qcow2 overlay is the only "power cut" here.
- The extra files in the offline finish (`cache-files before=770 after=772`) are not data use:
  0 bytes were left to download, and the VM had no network card.

## Independent re-run (2026-12-09, second agent)

A second agent checked the report above against the logs and code, then re-ran some tests
with `scripts/test-update-k.sh` on kiri-update **2026.12.09-9**. The aged bases were not
changed. Output went to a separate folder, so the first agent's logs were not overwritten:
`logs/k/independent-rerun/` (`TEST-fw.log`, `TEST-fw/serial.log*`, `results.tsv`).
`KIRI_K_OUT` was set to that folder and `KIRI_K_T=178` (the value in `logs/k/T-uefi`).
Every K11 run used `KIRI_K11_FULL=1`, except the `K11:150` probe.
The unit tests were also re-run on the builder (`tests/run-tests.sh`): **213 tests, OK**.

### Results

| Test | FW | Cut (as hit) | First boot, no input | Follow-up | Result |
|---|---|---|---|---|---|
| K6 | UEFI | `(253/384) upgrading linux-lts [frozen]` | safety copy `@snapshots/3/snapshot`, 19 s | Repair → `@` at the old versions, `-Dk` clean, canary unchanged → offline finish 0 B → done → `uname -r` 6.18.67-1-lts, nvidia 580.196.11 | PASS, 31 checks |
| K11 065005 | UEFI | 143.1 s, post-transaction hooks | safety copy | Repair → finish → done | PASS |
| K11 065926 | UEFI | 166.9 s, post-transaction hooks | safety copy | Repair → finish → done | PASS |
| K11 070826 | UEFI | 151.9 s, **after the update had finished** (journal `done` at about 140 s) | normal `@` 6.18.67, post snapshot 4 present | new kernel, nvidia module, no failed units | PASS, but it **tests no cut** (see D6) |
| K11 072431 (replacement, `KIRI_K_T=140`) | UEFI | 21.8 s, progress `hooks` (early in `-Su`, after the keyring step) | safety copy | Repair → finish → done | PASS |
| K11 065717 | BIOS | 101.1 s, post-transaction hooks | safety copy | Repair → finish → done | PASS |
| K11:150 (extra probe, 2 VMs running) | UEFI | 150 s, hooks | safety copy | not run (probe only) | PASS |
| K12 part 1 | UEFI | `pct:40 (154/384) upgrading gst-plugins-good` | the normal entry is picked by hand. GRUB shows `file '/@/boot/vmlinuz-linux-lts' not found`, then Enter boots the safety copy | Repair → finish → done | same as the first run. **Finding A is reproduced.** |
| K12 part 2 | UEFI | pause `installing` | normal entry picked by hand: `unfinished-normal`, recovery cfg kept, `kiri-hwdetect --install` returns rc 4 with "Nothing was changed" | Put it back → old versions → finish → done | PASS |

Totals: 0 failed checks in 8 runs. Phase 5 disks after the runs:
`disk-uefi.qcow2` 2026-12-08 23:05 and `disk-bios.qcow2` 2026-12-08 23:17, both unchanged.
No QEMU processes are left and `~/kirios-vm/p6/run/` is empty.

The random K11 draws used T = 178 s. That value was measured with a second VM running. Most
draws landed in the post-transaction hooks, and one landed after `done`. The run therefore
added one sample with T = 140 s, the length of a single-VM transaction. Across all of the
re-run's K11 samples, only 072431 cut early inside pacman.

### Discrepancies and pass criteria that were not really checked

- **D1. Cut positions on pkgrel 7 and 8 are not where the table says.** Bug 9
  (block-buffered pacman stdout, fixed in -9) affects every trigger based on progress.json
  before -9. `progress.json` lagged up to about 100 packages behind pacman, so a cut "at
  `upgrading linux-lts`" (the first K6, -7) or "at 80 %" (K5 UEFI -7, K5 BIOS -8), K10's
  `pct:50` and K12 part 1's `pct:40` (-8) actually landed later in the transaction. All of those
  still cut inside pacman, so the outcomes stay valid. The labels are not. The K6 re-run here
  (-9, line-buffered) is the first evidence that a cut lands **during** the linux-lts
  upgrade, and it passes. K7 and K8 trigger on pacman.log, so they are not affected. K4 was
  already re-run on -9.
- **D2. Evidence for K0 and K4 on -7 was overwritten.** The -9 re-runs used the same file
  names (`K0-uefi.log`, `K4-uefi.log`), so only the `results.tsv` lines remain for -7. The
  table's "PASS (-7, -9)" for K0 and K4 is backed by logs only for -9.
- **D3. K12 as the design states it is not met.** The design says: kill during pacman, pick
  the normal entry, get `unfinished-normal`. For any update that includes the kernel, this
  cannot happen (Finding A, reproduced here). Part 1 really tests "GRUB error, then the safety
  copy still boots". Listing K12 as PASS hides this. It should be shown as **"K12: not met as
  specified; owner decision pending (Finding A)"**.
- **D4. "`pacman -Qkk` shows nothing new" is not checked.** `verify-repaired` fails only on
  `error:` or missing-file lines for the targets. That matches the design's wording ("no
  errors"). No baseline is recorded at setup, so the excerpt's "(same as before the update)"
  is not something the script checks. The numbers are the same in every run (1 altered,
  8 warnings), which suggests nothing changed, but that is not tested.
- **D5. Weak checks in the harness (not kiri-update bugs):**
  - `finish` and `install` treat `pacman --dbpath $S -Qu` as clean when it prints nothing, and
    they ignore its exit status (`2>/dev/null`). A pacman error, which was bug 1's failure mode,
    would count as a PASS.
  - After Repair, `db.lck` is checked only for the real DB, not the staging DB. The
    aborted-path checks do cover the staging DB.
  - K1's "only the missing bytes fetched" uses kiri-update's own `system_bytes` and the
    guest's `-Sup`. It does not use the bytes pacoloco served.
- **D6. The K11 window is too wide.** `T` comes from the last K0 run (178 s, measured with
  a second VM running). A single-VM transaction finishes at about 140 s, so some random draws
  land after `done`. When that happens, K11 accepts `wait_boot … any` and checks only the new
  kernel, so the sample tests nothing (070826 here). The first agent's 064251 at 167.7 s is
  close to that edge.
- **D7. The design asks for ×5 BIOS K11 samples.** The first run did 3 and this re-run adds 1,
  so 4 in total.
- **D8. Freeze-mode cuts.** K4–K8, K10 and K12 use `systemctl freeze` before the kill, so
  the cut never lands in the middle of a write. Only K11 (no freeze) covers that case. This is
  documented, but it adds to the limits listed above (no `dm-log-writes` variant, no real
  write cache).

Checked and found correct: the bug fixes are in the code (`PACMAN_Q`, `-Sw --nodeps --nodeps`,
`btrfs filesystem sync` after `exch`, `stdbuf -oL`, `RefuseManualStop=` in `[Unit]`, pkgrel 9).
The installed pkgrel in each log matches the table. The K11 cut positions in the table match
the trigger lines. The K1 byte counts match `results.tsv`.

### kiri-update bugs

None found in this re-run. One suspected bug turned out to be a mistake in reading the logs: a
post snapshot seemed to be missing after a cut that came after `done`, but a truncated log
line had hidden it. Snapshot 4 (`post` of 3) is present in the 070826 sample.

## Harness changes after the re-run (2026-12-09, D4–D6)

`scripts/test-update-k.sh` and `scripts/lib/p6-k/guest-k.sh` were tightened. kiri-update
itself was not changed. The long K-tests were **not** re-run with these changes; only a quick
K2a run checked that the harness still works (output in `logs/k/harness-v2-check/`).

| Discrepancy | Change |
|---|---|
| D4: "`pacman -Qkk` shows nothing new" was not checked | `setup` saves the sorted `warning:`/`error:` lines of a full `pacman -Qkk` to `/home/kiri-k/qkk-before.txt` (on `@home`). `verify-repaired` runs it again and fails on any line that was not in the baseline. `setup` now has a 1200 s limit, because a full `-Qkk` reads every file. |
| D5: `-Qu` checks ignored pacman's exit status | New `qu_check`: clean only when pacman exits 1 with no output and no `error:` line. Exit 0 with output is "pending", and anything else is "pacman failed". Used for `pacman --dbpath $S -Qu` (install, finish) and the real `pacman -Qu` (K9c). |
| D5: `db.lck` not checked in the staging DB after Repair | `verify-repaired` also checks `/var/cache/kiri-update/db/db.lck`. |
| D5: K1 used kiri-update's own byte count | Before the second download, the guest lists every file `-Sup` still needs (`remaining-files`). The host then reads the new lines of `serve/pacoloco.log` (`serving cached file …`, `downloading …`) and `serve/darkhttpd.log` (`GET /kiri/…` 200/206). It fails if the servers handed out a file that was already kept, missed a needed file, served a file twice, or if the served package bytes (file sizes in the pacoloco cache / `repo/test`) differ from what was needed. The logs can't tell VMs apart, so with another VM running these become notes. **Run K1 alone.** |
| D6: the K11 window was too wide | K0 now records `pacman-secs` (first `transaction started` to the last pacman.log line of the run, which is pacman plus its hooks) and the number of running VMs: `T-FW` = `PACMAN_SECS UNIT_SECS vms=N`. K11 draws in `[0, PACMAN_SECS − 2]` and refuses a T measured with more than one VM (or an old single-number `T-uefi` file) unless `KIRI_K_T` is set. **Rerun K0 alone before the next K11.** |
| D6: a draw after `done` counted as a PASS | If the first boot is the normal `@` with journal `done`, the sample is noted as NOT COUNTED and a new delay is drawn on a fresh overlay (up to `KIRI_K11_REDRAWS`, default 3; three in a row is a FAIL). A fixed `K11:SECONDS` that lands there gets the outcome `NOT-COUNTED` in `results.tsv`. |

**Note for the next K-test run:** `repo/test` now also has `kiri-meta` 2026.12.08-6 and the new
`kiri-cache-server` 2026.12.09-1. The aged guests therefore update these too (plus `pacoloco` from
the D1 archive), so the plan is a few packages larger than the 385 above.

## Regression on 2026.12.09-11 (2026-12-09)

The power-cut subset was run again on kiri-update **2026.12.09-11**, with kiri-update-policy -1
and kiri-hwdetect -3. The aged bases were updated with `prepare-aged all --update-kiri`. The
harness was `scripts/test-update-k.sh` with the D4–D6 changes (the tightened K11 window).
Evidence: `logs/k/regression-11/` (`results.tsv`, `T-uefi`, one `.log` plus serial logs per run).
The plan was **389 packages, 2 163 257 355 B**: the 385 of the baseline plus the newer kiri
packages in `repo/test`.

| Test | UEFI | BIOS | Notes |
|---|---|---|---|
| K0 | PASS | – | T measured with **1 VM** running: pacman + hooks 140 s, `transaction started` → install unit end 142 s (`T-uefi` = `140 142 vms=1`) |
| K1 | PASS | – | Cut at 30 %: 679 532 631 B on disk at the cut, 585 869 399 B kept after the reboot. The second download fetched exactly the remaining 1 577 387 956 B, and the servers handed out exactly that many package bytes |
| K2b | PASS | – | |
| K3 | PASS | PASS | |
| K6 | PASS | – | |
| K9c | PASS | – | |
| K10 | PASS | PASS | |
| K12 part 1 (cut at 40 %, normal entry chosen) | PASS | – | GRUB refused the normal entry ("file not found", Finding A), the menu came back, the safety copy (snapshot 3) booted, Repair, then finish → linux-lts 6.18.67 |
| K12 part 2 (cut at the `installing` pause, before pacman) | PASS | – | The normal entry booted the old system, the unfinished update was shown, kiri-hwdetect refused, Put it back |
| K11 (random cut, no freeze) | 5 × PASS | 2 × PASS | Window 0–138 s (T − 2). Cuts at 9.6, 113.4, 26.1, 45.2 and 44.7 s (UEFI) and at 30.4 and 101.5 s (BIOS). Every first boot was the safety copy `@snapshots/3/snapshot` with journal `installing`. The first two UEFI samples and the first BIOS sample ran the full Repair → verify → finish; the others checked the safe boot only. No draw landed after `done`, so there were no re-draws |

**All passed. No kiri-update bug was found by the K-tests on -11.**

The VM tests run alongside ([vm-tests.md](vm-tests.md)) found four bugs: the USB stick on FAT,
kept downloads after Stop, file conflicts after the keyring step, and a damaged keyring from the
office cache. They were fixed in -12. Fixes 2–4 touch the download and install paths, so K0 and K3
were checked again on -12 (see README.md, "After the VM tests").

Note: K1 ran while other VMs were using separate sources (mirror2 :9131 and www2 :8091, not the
K-test pacoloco on :9129 or darkhttpd on :8090), so its byte accounting was not disturbed.

**Check on -12.** After the official -12 build and `prepare-aged all --update-kiri`: K0 UEFI
(T = 131 s pacman + hooks, 133 s to the install unit's end, 1 VM), K3 UEFI and K3 BIOS all PASS
(`logs/k/regression-12/`).
