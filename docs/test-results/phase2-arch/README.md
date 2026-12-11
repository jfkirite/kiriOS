# Phase 2 result on Arch: the [kiri] repository (2026-12-08)

| Item | Result |
|---|---|
| Packages | `kiri-keyring` 2026.12.08-1, `kiri-mirrorlist` 2026.12.08-1, `kiri-update` 2026.12.08-1 (placeholder), `kiri-office` 2026.12.08-2, `kiri-meta` 2026.12.08-3, all rebuilt from scratch in a **new, Arch-only** devtools chroot (no `-debug` packages). The old CachyOS-chroot builds were discarded (both the work copy and `repo/test`). |
| Signing | Throwaway test key `DD22D44534E70F48039B7FCC35355E5291CCA0FB` (ed25519). Every package and the database are signed and verified against `kiri.asc` before publishing. |
| End-to-end test | `./scripts/test-repo.sh`: **19/19 PASS** on a fresh **Arch** root (`test-repo.log`) |
| Build guard test | `./scripts/test-build-guards.sh`: **34/34 PASS** (`test-build-guards.log`) |
| Build log | `build-packages.log` |

## What changed from the CachyOS run (`../phase2/`)

- The test root is a fresh `pacstrap -K base` from Arch's repos with Arch's stock
  `/etc/pacman.conf`. Trust comes only from `archlinux-keyring` until kiri's key is added.
- The install and tamper checks use the small `kiri-update` package instead of `kiri-meta`:
  the test is about signatures and trust, and `kiri-meta` now pulls in the whole desktop
  (kernel, firmware, LibreOffice). Installing the full `kiri-meta` is a Phase 3 test.
- Three new guard checks: a `pkgs/aur/` package may not reuse an Arch package's name; a
  package name must equal its folder; **a version older than the published one is
  refused** (new guard in `build-packages.sh`: before it, a lower `pkgrel` was accepted
  and would have published a downgrade that machines never install).
- The "rebuilds nothing" check counts the packages in `pkgs/` instead of assuming 3.

## Review and hardening (same day)

An independent review of the rewritten scripts (2 reviewers, every finding checked by a
skeptic; 12 confirmed, 3 rejected) led to these fixes, each with a guard test:

| Problem found | Fix | Tests |
|---|---|---|
| A package file left by a run that died before `repo-add` could be indexed **over a newer version** (a downgrade) | Leftovers are indexed only if newer and correctly signed, stale ones deleted; `repo-add -p` | 14 |
| "Dependency exists" and "doesn't shadow Arch" read the host's package lists, never refreshed | Both read the build chroot's lists, refreshed every run | (all builds) |
| `replaces=`, or `provides=`/`conflicts=` on an Arch package, could override Arch from the last repo | `replaces=` refused; overlap only via `pkgs/upstream-overlap.allow` | 12 |
| Sources of programs we build were not checked (CLAUDE.md rule 10) | Checksums required, git pinned to `#commit=`, no http/ftp/git:// | 13 |
| "Arch only" was a grep for two names, blind to `Include` files and SigLevel | `scripts/lib/arch-only.sh` via `pacman-conf`, used by every script and on the ISO profile | 10 |
| An old chroot (e.g. CachyOS-era) would be reused | Chroot config must pass the Arch-only check; CachyOS-built packages refused | 11 |
| A lost release folder would silently start a new repo | Release build needs `--first-release` when no repo exists | 15 |
| IPv6 or `.local` release servers slipped through | Proper host parsing | 15 |
| `build-iso.sh --keep` didn't keep the work dir; free-space check ran before cleanup | Fixed | (ISO rebuild) |
| Signature-verify loop split paths on spaces | Fixed; work dir may not contain spaces | |

After the fixes everything was re-run: package build (all 5 skipped, nothing changed),
`test-repo.sh` 19/19, `test-build-guards.sh` 34/34, ISO rebuilt and booted UEFI + BIOS.

The check groups (setup, install, keyring, tamper, revoke) are the same as in
`../phase2/README.md`.
