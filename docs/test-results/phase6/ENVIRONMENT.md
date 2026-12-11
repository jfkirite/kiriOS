# Phase 6 K-test environment (2026-12-09)

The environment the power-cut K-tests run in (docs/PHASE6-DESIGN.md section 12, "Setup").
Everything runs on the builder (`kirios-build`, Arch WSL2) as user `builder`. Files are in
`~/kirios-vm/p6/`. The Phase 5 disks `~/kirios-vm/disk-*.qcow2` are only read, never changed.

## Dates

| | Arch Linux Archive date | linux-lts | glibc | mesa | plasma-workspace |
|---|---|---|---|---|---|
| **D0** (aged guests) | `2026/11/14` | 6.18.63-2 | 2.44+r50 | 26.2.7-1 | 6.8.2-1 |
| **D1** (what guests update to; the ISO's date) | `2026/12/08` | 6.18.67-1 | 2.44+r78 | 26.3.1-3 | 6.8.4-1 |

systemd is 262.2 on both dates. No archive date in the 4 weeks before D1 has a different
systemd, so glibc is the core library in the plan. Override the dates with `KIRI_P6_D0` and `KIRI_P6_D1`.
After a change, run `serve stop`, then `serve start`, then `prepare-aged --force`.

## Update sources (`serve`)

```
./scripts/test-update-vm.sh serve start|stop|status
```

- **pacoloco** on `127.0.0.1:9129` (the guest reaches it as `10.0.2.2:9129`):
  - repo `d1` = `https://archive.archlinux.org/repos/<D1>`, which the guests use;
  - repo `d0` = the D0 archive, used only by `prepare-aged`.
  - The cache is in `~/kirios-vm/p6/pacoloco-cache/`, so each file is fetched from the archive
    only once. Purging is effectively off (10 years) because archive files keep old mtimes.
  - The log is `serve/pacoloco.log`. Every `downloading https://…` line is one upstream fetch.
- **darkhttpd** on `127.0.0.1:8090` serves `www/`. `www/kiri` is a symlink to
  `<project>/repo/test`, so a rebuilt test package is served right away. The log is `serve/darkhttpd.log`.
- Both binaries come from Arch's own packages (darkhttpd 1.17-1 and pacoloco 1.9-1, downloaded
  from the D1 archive with signature checks). They are extracted into `tools/root/` and not
  installed on the builder. The builder's `pacman.conf`, keyring and package DB are not changed.
- Both listen on loopback only. The processes keep running after the wsl.exe call ends.
  `prepare-aged` starts them if they are not running.

## Aged bases (`prepare-aged`)

```
./scripts/build-packages.sh --test-key --only kiri-hwdetect    # first: packages current in repo/test
./scripts/test-update-vm.sh prepare uefi|bios|all              # Phase 6 bases (once; already done)
./scripts/test-update-vm.sh prepare-aged [uefi|bios|all] [--force]
```

`prepare-aged` copies `base-FW.qcow2` to `base-aged-FW.qcow2` (and `base-uefi.vars.fd` to
`base-aged-uefi.vars.fd`). It then runs `scripts/lib/p6-age.sh` as root on the copy, using
qemu-nbd and arch-chroot. Logs: `~/kirios-vm/p6/prepare-aged-FW.log`.

1. The image's own `pacman.conf` is used with the Arch mirrorlist replaced by pacoloco `d0` and
   `[kiri]` replaced by `file://` on the bind-mounted `repo/test` (signatures required; checked
   with `check_iso_build_conf`). Then it runs `SNAP_PAC_SKIP=y pacman -Syyuu`. The
   transaction had 403 packages (2103 MiB, 390 of them downgrades). It also upgraded the kiri
   packages to the test repo versions, and kiri-meta 2026.12.08-5 pulled in kiri-update and
   kiri-update-policy.
2. `--needed -S kiri-update kiri-update-policy kiri-hwdetect nvidia-580xx-dkms`. DKMS built
   `nvidia` 580.196.11 for `6.18.63-2-lts` in the chroot, and the script verifies that with `modinfo`.
3. Creates `/etc/kiri/update-test-mode`, so `KIRI_UPDATE_TEST_PAUSE` pause points work.
4. Points the guest mirrorlists at the test sources. The originals are kept as `*.kiri-p6-orig`.
   - `/etc/pacman.d/mirrorlist` becomes `Server = http://10.0.2.2:9129/repo/d1/$repo/os/$arch`.
   - `/etc/pacman.d/kiri-mirrorlist` becomes `Server = http://10.0.2.2:8090/kiri`.
5. Removes `/var/lib/pacman/sync`, `/var/cache/kiri-update/db` and the kiri-update plan/state
   files. The image is again "installed, no sync DBs".
6. Snapper: deletes the install-time snapshot 1, which held the newer D1 system, and creates
   **snapshot 2, "kiriOS installed (aged test base, Arch 2026/11/14)"** (`important=yes`). That
   is the only snapshot.
7. Rewrites any sparse `/boot/vmlinuz-*` and `/boot/*.img` (GRUB 2.16 hole issue; none were
   sparse). Runs `grub-mkconfig` with os-prober switched off for the run, so the builder's disks are
   never probed, then `grub-script-check`. The new grub.cfg has the `09_kiri_recovery` snippet and
   the snapshot submenu. The initrd line now includes `amd-ucode.img`: the Phase 5 image had lost that
   file and the D0 `amd-ucode` package put it back.
8. Adds `aged=` lines to `/etc/kiri-test-image`.

The base images are read-only (`chmod a-w`) and about 14 GB each (qcow2, not compacted).

## Using them

```
./scripts/test-update-vm.sh boot aged-uefi-K3        # base from the name prefix: aged-uefi-*, aged-bios-*
./scripts/test-update-vm.sh wait-boot aged-uefi-K3 300
./scripts/test-update-vm.sh exec aged-uefi-K3 --timeout 1800 -- "$(cat guest-script.sh)"
```

**The plain check/download units refuse on a wired link** that NetworkManager only guesses
is unmetered (`Metered` = 4, "unknown", which counts as metered). The aged bases keep the
NetworkManager default so the metered tests start from the real situation. Before a K-test, do
one of these in the overlay:

- `nmcli connection modify <uuid> connection.metered no` and `nmcli device reapply <dev>`
  (D-Bus `Metered` becomes 2); or
- use `kiri-update-check@metered.service` / `kiri-update-download@metered.service`.

The news gate uses the live Arch feed. `news.feed` must be https, so darkhttpd can't serve a
fixture for it. The guest's user-mode network reaches archlinux.org. The shipped
`kiri-update-policy` 2026.12.09-1 (`kiri-news-reviewed=20261209`) does not hold the D0→D1
update: no feed item is newer than 2026-12-09, and the newest D1 BUILDDATE is within 7 days of the
review. **No test policy package was needed.** If a new Arch news item appears after
2026-12-09, the check returns `held` with reason `news-unreviewed`. Then build a test
`kiri-update-policy` with a later `_reviewed` (test key only) and serve it from `repo/test`.

## Verified (2026-12-09)

| | UEFI (`aged-uefi`) | BIOS (`aged-bios`) |
|---|---|---|
| Boot, no input | `KIRI-BOOT-OK subvol=@ - 6.18.63-2-lts` after 21 s | same after 13 s |
| `systemctl --failed` | empty | empty |
| `systemctl start kiri-update-check.service` (after `metered no`) | exit 0, 15 s | exit 0, 9 s |
| Plan | **385 packages, download 2 154 301 069 B (2154.3 MB), installed 5 237 221 271 B** | identical |
| | `kernel_in_plan` true, `restart_needed` true, `keyrings_first` [archlinux-keyring], no removals, not blocked, **not held** | identical |
| Check data used | 9 258 652 B (sync DBs through pacoloco) | identical |

Plan contents include linux-lts and linux-lts-headers 6.18.63-2 → 6.18.67-1, glibc r50 → r78,
mesa 26.2.7 → 26.3.1, kwin and plasma-workspace 6.8.2 → 6.8.4, qt6-base 6.12.0-5 → 6.12.1-1,
linux-firmware 20261019 → 20261124, and archlinux-keyring 20260909 → 20261204. nvidia-580xx-dkms
is not in the plan because it is the same version, but its DKMS hook runs when linux-lts-headers is
updated.

At the time of writing, pacoloco has cached only the D0 packages and the D1 databases. The
first download test fetches about 2.15 GB of D1 packages from the archive once. Later runs come
from the cache.

## Known quirks

- The installer's grub.cfg had `EFI BootNext` entries. grub-mkconfig in a chroot can't see the
  VM's EFI variables, so the aged UEFI grub.cfg doesn't have them. The kiriOS entry, the snapshot
  submenu and the recovery snippet are present.
- `pacman` in the guest prints "database file for 'core' does not exist" until the first
  `-Sy`. That is expected: the image has no sync DBs.
- Guest commands with `$` must go in a file passed as `"$(cat file)"` from a builder-side
  script, never inline through wsl.exe (the builder's shell expands them).

## Running the K-tests (`scripts/test-update-k.sh`)

```
./scripts/test-update-vm.sh prepare-aged all --update-kiri   # after rebuilding kiri-update (no VMs running)
./scripts/test-update-k.sh --fw uefi K0 K1 K3                 # one function per test, in order
KIRI_K_SLOT=1 KIRI_K11_FULL=1 ./scripts/test-update-k.sh --fw uefi K11   # random cut; FULL = Repair + finish too
```

- VM names are `aged-FW-TEST`. K11 uses `aged-FW-K11-SLOT`, so two K11 runs can go side by side.
  K12 part 2 uses `aged-FW-K12-b`. Run at most 2 VMs at once (11 GB RAM).
- The guest parts are `scripts/lib/p6-k/guest-k.sh` (verbs) and `kwatch.py` (the trigger
  watcher: it freezes the install unit if asked, writes canary v2 with fsync, and prints
  `KIRI-TRIG canary=… KIRI-END` on ttyS0). `grubmenu.py` was the old way to find the GRUB menu
  on a screendump. K12 now waits for GRUB's countdown on the serial console instead.
- Output goes to `docs/test-results/phase6/logs/k/`: `TEST-fw.log`, `TEST-fw/serial.log*`, and
  `results.tsv`. `T-uefi` holds the measured install time that K11 uses to pick its random delay.
- The guest is throttled with `tc` ingress police (8 MB burst) for K1. Without the throttle, the
  pacoloco download is too fast to cut at 30 %.
