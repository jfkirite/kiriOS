# Updates: maintainer guide

> **Changed 2026-12-10 (owner decision):** installed systems have **no `[kiri]` repo** and update
> only from Arch (`core`, `extra`, `multilib`). **The Arch news no longer holds updates**: nobody
> reviews it, `kiri-update-policy` is no longer bumped, and remedies are not read. `news.gate()`
> only reports the latest headline, shown on the Updates page as "Arch Linux news: <title>" with a
> link to https://archlinux.org/news/ (fetched only on connections that are not metered, as
> before). Sections 1–4 below describe the retired review process and are kept for the record;
> section 5 (K-tests) still applies. The office cache serves `core`, `extra` and `multilib` only.

How the kiriOS team keeps installed machines updating safely: reviewing Arch news, bumping
`kiri-update-policy`, releasing it to `[kiri]`, running the power-cut K-tests, and what to check
before a release. The design is docs/PHASE6-DESIGN.md (§2.2, §4.4, §4.6, §12); the code is
`pkgs/kiri-update/` (`news.py`, `policy.py`, `check.py`, `install.py`).

**Status (2026-12-09):** only the throwaway **test** key exists. The real signing key, the
`[kiri]` hosting and the Phase 8 CI job that bumps the policy automatically are not set up.
Publishing anything needs the owner's OK first (CLAUDE.md rule 5).

---

## 1. What the policy package does

Every kiriOS machine **holds system updates** (apps are never held) until the kiriOS team says
the Arch updates are safe. The team says so with one tiny package, `kiri-update-policy`
(`pkgs/kiri-update-policy/`). It installs nothing but `/usr/share/kiri-update-policy/remedies.json`;
its decisions are in its `provides=`:

| provides | Meaning |
|---|---|
| `kiri-news-reviewed-at=YYYYMMDD.HHMM` | Every Arch news item **published up to this UTC moment** has been reviewed (kiri-update -15 and newer). |
| `kiri-news-reviewed=YYYYMMDD` | The same review as a bare UTC date, derived from `_reviewed_at` in the PKGBUILD. kiri-update -14 and older read only this. kiri-update -15 reads a bare date as **00:00 UTC** of that day, so an item published later that day still holds; when both are present the later moment wins. |
| `kiri-news-hold-<slug>` | Hold system updates because of this news item. `<slug>` is the last part of the news URL (`https://archlinux.org/news/<slug>/`), lowercase letters, digits and `-`. |
| `kiri-hold-system` | Hold system updates on **every** kiriOS machine (a brake for a bad Arch push). |

The updater reads the policy **only from the signed `[kiri]` database** (`pacman -Si
kiri/kiri-update-policy`, `Repository` must be `kiri`). A `kiri-*` name found in `core` or
`extra` is ignored and logged as `forged-name` / `forged-policy`: those databases are unsigned. If
`[kiri]` can't be read, the installed policy package is used instead.

### When a machine holds system updates

Each check (and each install, and each USB import) runs the news gate (`news.gate`). The system
part is held when **any** of these is true. The code in brackets is what "Details for IT
support" and `plan.json` show:

1. No policy, or no valid `kiri-news-reviewed-at` / `kiri-news-reviewed` value (`policy-missing`).
2. `kiri-hold-system` is in provides (`hold-system`).
3. A `kiri-news-hold-<slug>` is in provides and no valid remedy for that slug applies to this
   machine's plan (`news-hold`).
4. An Arch news item was **published after** the reviewed moment (`news-unreviewed`); the
   `pubDate` is compared as a full UTC timestamp, not as a date. Every item
   counts, not only "manual intervention" ones. The items come from the live feed
   (`https://archlinux.org/feeds/news/`, the latest 10), from every earlier fetch cached on the
   machine, and from a USB stick's `news/arch-news.xml` (a stick can only add holds).
5. **Gap rule** (`news-gap`): the feed's oldest item is newer than the machine's last successful
   fetch, so the machine may have missed items. Held until the reviewed moment covers that oldest
   item's timestamp.
6. **Stale review** (`dbs-newer-than-review`): the newest `BUILDDATE` in the Arch `core`/`extra`
   databases being installed is more than **7 days** after the reviewed UTC date. This rule needs
   no feed, so it protects offline machines and USB updates.

Rule 6 means **the policy must be bumped at least once a week**, even when Arch published no
news. Otherwise every machine holds system updates about a week after the last bump.

Items whose title matches `manual intervention|intervention required|breaking change`, or names
a package in the plan as `<pkg> >= <version>`, are marked **urgent** in `plan.json`
(`hold.urgent`). That only helps triage; every item holds.

---

## 2. Reviewing Arch news (the routine)

Proposed duty (design §14 Q6, the owner reviews it at the end of Phase 6): triage every new item
within **48 hours**, and bump the policy at least weekly. Until Phase 8 CI exists, this is done
by hand.

For each new item on https://archlinux.org/news/:

1. Read it. Decide whether a kiriOS machine needs anything beyond a normal `pacman -Syu`.
2. **Nothing needed** (most items): it is simply covered by the next reviewed-through date.
3. **Needs a fix that a `[kiri]` package can provide** (for example a changed default in one of
   our defaults packages): add a hold for the slug, release the fixed `[kiri]` package, then
   remove the hold.
4. **Needs a fix on every machine** that pacman would not do by itself (a file conflict, a
   package swap): add a hold, and a remedy if one of the allowed remedy types fits (§3).
5. **Arch pushed something broken:** add `kiri-hold-system` until it is fixed upstream.

**Choosing the reviewed moment.** Note the UTC time (`date -u +%Y%m%d.%H%M`) **before** you
load the news list, then read it, and set `_reviewed_at` to the time you noted (not the time you
finished: an item published while you were reading is not on the page you read, and must still
hold). Set `pkgver` to that UTC date. The gate
compares each item's full `pubDate` timestamp with this moment, so an item published later the
same day is **not** covered and holds until the next bump (this closed the "same-day gap" of
kiri-update -14, which compared dates only; `news.gate`, tests in
`tests/test_news_policy.py::TestReviewedMoment`). Machines still on kiri-update -14 read only the
bare date and keep the old same-day behaviour until they install -15. Rarotonga is UTC−10: the
UTC date changes at 14:00 local time.

---

## 3. Remedies (`remedies.json`)

A remedy is a small, typed fix that the updater applies **inside the snapshot-protected install**
(design §4.4). Nothing in the file is run as shell. Only three operations exist:

| op | Fields | What the updater does |
|---|---|---|
| `overwrite` | `globs`: 1–50 absolute globs | passes them as `--overwrite` to the `pacman -Su` run |
| `remove-then-install` | `remove`, `install`: package names (different) | runs `pacman -Rdd --noconfirm <remove>` right before `pacman -Su`, which installs `<install>` |
| `restart-needed` | none | forces "needs a restart" |

**A remedy only works together with a hold.** The updater reads `remedies.json` only when the
policy has at least one `kiri-news-hold-<slug>`, and applies an entry only for a slug that is held.
So, to clear a news item with a remedy, keep `kiri-news-hold-<slug>` in `provides=` **and** add
the remedy. A remedy for a slug that is not held is never used. (Step 4 of the comment in
`pkgs/kiri-update-policy/PKGBUILD` says the same since policy 2026.12.09-2.)

**When `overwrite` is right** (VM test 2026-12-09, `docs/test-results/phase6/vm-tests.md` test 10):
use it for files that **no package owns** (left behind by a script or by hand), or for files whose
current owner drops them in the **same** update. If a package that stays installed keeps owning the
file, `--overwrite` gives the file two owners. `finish` then fails `pacman -Dk`, and the PC shows
"The update did not finish properly" (put it back). For that case use `remove-then-install`.

A remedy applies per machine. `remove-then-install` applies only when `<remove>` is installed (or
in the plan) and `<install>` is in the plan. On a machine where it does not apply, the hold stays.

### Format

A JSON list (or an object `{"remedies": [...]}`). The shipped file is `[]`. Each entry:

```json
[
  {
    "news": "valkey-replaces-redis",
    "status": "cleared-with-remedy",
    "ops": [
      {"op": "remove-then-install", "remove": "redis", "install": "valkey"},
      {"op": "restart-needed"}
    ]
  },
  {
    "news": "example-file-moved-between-packages",
    "status": "cleared-with-remedy",
    "ops": [
      {"op": "overwrite", "globs": ["/usr/lib/example/*", "/etc/example.conf"]}
    ]
  }
]
```

(The slugs above are examples, not real news items.) The matching `provides=` would be
`kiri-news-hold-valkey-replaces-redis` and `kiri-news-hold-example-file-moved-between-packages`.

Rules (`policy.validate_remedies`; an entry with any invalid part is dropped **as a whole**, a
warning `remedies` is logged, and the hold stays):

- `news`: `[a-z0-9][a-z0-9-]{0,99}`; `status`: exactly `cleared-with-remedy`; `ops`: a non-empty
  list.
- Globs: start with `/usr/`, `/etc/` or `/opt/`; at most 200 characters from
  `A-Z a-z 0-9 / _ . + * ? [ ] @ , : -`; no `.` or `..` path parts; the first part after the
  prefix must contain a literal character (so `/usr/*` is refused).
- Package names must be valid pacman names.

**Trust.** The updater downloads the policy package itself (a few KB), uses it only if its
sha256 matches the signed `kiri.db`, and reads `remedies.json` with `bsdtar` without installing
it. A file from a mirror cache or a USB stick that does not match is ignored (`policy-checksum`).

Unit tests: `pkgs/kiri-update/tests/test_news_policy.py`. Run them after editing the rules, and
check a new `remedies.json` against `policy.load_remedies_text` before releasing it.

---

## 4. Bumping and releasing `kiri-update-policy`

Edit `pkgs/kiri-update-policy/PKGBUILD`:

```bash
_reviewed_at=20261214.0230         # UTC time noted just before loading the news list (section 2)
pkgver=2026.12.14                  # the same UTC date
pkgrel=1                           # back to 1 for a new pkgver; 2, 3, ... for another change the same day
provides=("kiri-news-reviewed=${_reviewed_at%.*}"
          "kiri-news-reviewed-at=${_reviewed_at}"
          # 'kiri-news-hold-<slug>'      # hold one news item
          # 'kiri-hold-system'           # hold everything
         )
```

If `remedies.json` changed, update `sha256sums` (`sha256sum pkgs/kiri-update-policy/remedies.json`
on the builder, then replace the value; `updpkgsums` from pacman-contrib does the same, if
installed). The build stops on a wrong
checksum.

Version rules (docs/REPO.md): a version already in the repo is never rebuilt, and versions only
go up. Every change, including removing a hold, needs a new `pkgver` or `pkgrel`.

Build (on the builder, in the project folder):

```bash
./scripts/build-packages.sh --test-key --only kiri-update-policy   # test channel -> repo/test/
./scripts/build-packages.sh --only kiri-update-policy              # release channel -> repo/release/
                                                                   #   (needs KIRI_RELEASE_KEY; not created yet)
```

Then upload the changed files of `repo/release/` (`kiri.db*`, `kiri.files*`, the new
`.pkg.tar.zst` and `.sig`) to the `[kiri]` host. The host is not decided yet (docs/REPO.md
"Hosting"); **ask the owner before publishing**. Machines pick the new policy up at their next
check; the policy is not even installed for this, the check reads it from `kiri.db`. It also
gets installed with the next system update (`kiri-meta` depends on it).

### Testing a policy change in a VM

Use the Phase 6 harness (section 5 and docs/test-results/phase6/ENVIRONMENT.md):

1. Build with `--test-key` (above). `test-update-vm.sh serve` already serves `repo/test` as the
   guest's `[kiri]`.
2. `./scripts/test-update-vm.sh boot aged-uefi-policy` and `wait-boot aged-uefi-policy 300`.
3. In the guest, start `kiri-update-check@metered.service` (or mark the wired link unmetered
   first, see ENVIRONMENT.md), then read `/var/lib/kiri-update/plan.json`: `hold.held`,
   `hold.reasons`, `hold.remedies`. Put guest commands that contain `$` in a file and pass it as
   `exec NAME -- "$(cat file)"` from a builder-side script.
4. `./scripts/test-update-vm.sh kill aged-uefi-policy`, then `clean aged-uefi-policy`.

The news gate uses the live Arch feed, so the result depends on today's news.

---

## 5. The power-cut K-tests

The K-tests prove the Phase 6 done-when: kill the VM in the middle of an update and it still
boots, directly or from the safety copy, and can be repaired and finished. Full description and
results: docs/test-results/phase6/k-tests.md. Environment: docs/test-results/phase6/ENVIRONMENT.md.

All commands run on the builder (`kirios-build`) as `builder`, from the project folder. From
Windows, put the commands in a script file and run
`MSYS_NO_PATHCONV=1 wsl.exe -d kirios-build -u builder -- bash /mnt/c/.../script.sh`. Never pass
shell text containing `$` inline through `wsl.exe`. Start long runs with `nohup` in the background
and follow their logs.

### Setup (once, or after changing kiri-update)

```bash
./scripts/build-packages.sh --test-key --only kiri-update       # (and any other changed package)
./scripts/test-update-vm.sh serve start                          # pacoloco :9129 (Arch Archive D1), darkhttpd :8090 (repo/test)
./scripts/test-update-vm.sh prepare-aged all --update-kiri       # NO VMs running; deletes overlays of the aged bases
```

`prepare` / `prepare-aged` without `--update-kiri` are only needed for new bases (already done;
see ENVIRONMENT.md). The Phase 5 disks `~/kirios-vm/disk-*.qcow2` are only read, never changed.

### Running

```bash
./scripts/test-update-k.sh list
./scripts/test-update-k.sh --fw uefi K0                    # ALONE first: baseline install, measures T for K11
./scripts/test-update-k.sh --fw uefi K1                    # ALONE: byte checks read the shared server logs
./scripts/test-update-k.sh --fw uefi K2a K2b K-g K3a K3b K3 K4 K5 K6 K7 K8 K9 K9b K9c K10 K12
./scripts/test-update-k.sh --fw bios K3 K5 K8 K10
KIRI_K_SLOT=1 KIRI_K11_FULL=1 ./scripts/test-update-k.sh --fw uefi K11   # random cut; FULL = also Repair + finish
./scripts/test-update-k.sh --fw uefi K11:45                # one K11 sample at a fixed delay
```

- Each test uses a fresh overlay `aged-FW-TEST` and drives only the real units
  (`kiri-update-check`, `-download`, `-install`, `-restore`), like the window does.
- Run at most **2 VMs** at once (11 GB RAM). K0 must run alone, or K11 refuses its T (unless
  `KIRI_K_T` is set). Two K11 runs can go side by side with different `KIRI_K_SLOT`.
- Useful variables: `KIRI_K_OUT` (output folder, default `docs/test-results/phase6/logs/k/`),
  `KIRI_K_T` (K11 window in seconds), `KIRI_K11_REDRAWS` (default 3), `KIRI_K_KEEP=1` (keep
  overlays of passed tests).
- Use a new `KIRI_K_OUT` folder for a re-run you want to keep apart from earlier evidence
  (the independent re-run used `logs/k/independent-rerun/`).

### Pass criteria (every test)

- After the cut: `KIRI-BOOT-OK` on the expected subvolume within 300 s, with no key pressed.
- After Repair: root is `@` at the old versions; `pacman -Dk` clean; `pacman -Qkk` shows nothing
  that was not in the baseline; `systemctl --failed` empty; no `kiri-recovery.cfg`; no `db.lck`
  (real and staging); the `/home` canary unchanged.
- Offline finish (`-nic none`): 0 bytes to download; journal `done`; `pacman --dbpath
  /var/cache/kiri-update/db -Qu` clean; next boot runs the new kernel, the nvidia DKMS module
  loads with `modinfo`, `systemctl --failed` empty.

### Evidence and clean-up

- `logs/k/TEST-fw.log`, `logs/k/TEST-fw/serial.log*`, `logs/k/results.tsv`; summarise new runs in
  `docs/test-results/phase6/k-tests.md`, naming the kiri-update pkgrel each result ran on.
- At the end: `./scripts/test-update-vm.sh status` shows no running VM, and
  `~/kirios-vm/p6/run/` holds no leftovers you don't need.

### Known limits

- QEMU `kill -9` on a qcow2 overlay is the only "power cut"; real drives with a write cache are a
  Phase 9 hardware test.
- Finding A: during a kernel update, the normal GRUB entry (**kiriOS Linux, with Linux
  linux-lts**) can't boot (Arch's mkinitcpio hook removes the kernel at the start of the
  transaction). GRUB shows `file '/@/boot/vmlinuz-linux-lts' not found`, a key press returns to
  the menu with **kiriOS safety copy (from before the update)** still selected. The owner chose to
  document this (docs/USER-GUIDE.md §3.8), not to change Arch's hooks. K12 part 1 checks this path.

---

## 6. Before a release

Updater packages (`kiri-update`, `kiri-update-policy`, `kiri-cache-server`):

- [ ] `check()` passes in the clean chroot for each package (kiri-update: all unit tests including
      the offscreen GUI tests; kiri-cache-server: its own tests).
- [ ] If any GUI text changed: `pkgs/kiri-update/po/update-pot.sh` re-run, and the page PNGs
      re-rendered into `docs/test-results/phase6/gui/` (`KIRI_GUI_PNG_DIR`).
- [ ] K-tests re-run on the **exact pkgrel being released** (at least K0, K1, K3, K6, K10, K11
      with `KIRI_K11_FULL=1`, K12 on UEFI; K3, K5, K8, K10 on BIOS), results added to
      k-tests.md.
- [ ] If install, restore, the recovery entry or the units changed: the full K list.
- [ ] `./scripts/test-repo.sh` and `./scripts/test-build-guards.sh` pass.

Policy:

- [ ] `_reviewed_at` covers every Arch news item published so far, and is less than 5 days old.
- [ ] Holds in `provides=` are still needed; every remedy has its matching hold, passes
      `policy.load_remedies_text`, and was tested on a VM.
- [ ] `sha256sums` matches `remedies.json`.

Repository and publishing:

- [ ] Built for the **release** channel with the real key (not `--test-key`); `repo/test`
      packages are never uploaded.
- [ ] `kiri-mirrorlist` points at the real host (`kiri-repo.conf`), not `http://127.0.0.1:8080`.
- [ ] The owner has approved publishing.
