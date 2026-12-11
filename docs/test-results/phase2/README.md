# Phase 2 result: the [kiri] repository (2026-12-08)

> **Superseded 2026-12-08:** these results are from the CachyOS base. kiriOS is now based on
> plain Arch Linux; the current results are in `../phase2-arch/`. Kept for the record.

| Item | Result |
|---|---|
| Packages | `kiri-keyring`, `kiri-mirrorlist`, `kiri-meta` (stub), version 2026.12.08-1, built in a clean devtools chroot (CachyOS + Arch repos) |
| Signing | Throwaway test key `DD22D44534E70F48039B7FCC35355E5291CCA0FB` (ed25519). Every package and the database are signed; all signatures are verified against `kiri.asc` before publishing. |
| Output | `repo/test/`: flat folder, real files (no symlinks), plus `kiri.asc` and `kiri.fpr` |
| End-to-end test | `./scripts/test-repo.sh`: **19/19 PASS** (`test-repo.log`) |
| Build guard test | `./scripts/test-build-guards.sh`: **11/11 PASS** (`test-build-guards.log`) |

## test-repo.sh: on a fresh CachyOS root

The root is a fresh `pacstrap -K` (`base cachyos-keyring cachyos-mirrorlist`) with its own
new keyring and the `/etc/pacman.conf` CachyOS's installer writes (upstream
`pacman-more.conf`). The repo is served over HTTP on 127.0.0.1. Key lookups on public
keyservers are switched off in the test root, so results don't depend on the internet.
Each refusal must show the **specific** pacman error for that case; any other error,
including a failed connection to the test server, counts as FAIL.

| Group | Check |
|---|---|
| Setup | wrong fingerprint refused before any change; a failure half-way restores pacman.conf (`pacman -Sy` still works); correct setup verifies the DB signature, trusts the key, adds `[kiri]`, installs keyring + mirrorlist; running it again is a no-op; `[kiri]` is last; it uses the mirrorlist; the mirrorlist lists exactly `KIRI_REPO_SERVERS` |
| Install | `pacman -S kiri-meta` with signature checks; all three installed; `pacman -Syu` works |
| Keyring | with the key deleted, the DB is refused (`key ... is unknown`); installing **only** the `kiri-keyring` package restores full trust (validity `f`) and the DB is accepted again |
| Tamper | another package's signature: `signature from "kiriOS TEST key" is invalid`. One byte changed in the package (same size): `is corrupted (invalid or corrupted package)`. DB without signature: `kiri.db.sig` 404 under `SigLevel = Required`. DB signed by an attacker key: `key "<attacker fpr>" is unknown` |
| Revoke | a key listed in `kiri-revoked` is disabled by `pacman-key --populate kiri`, and the DB it signed is refused: `key "kiriOS TEST key" is disabled` |

## test-build-guards.sh: build-packages.sh refuses mistakes

Runs on a scratch copy, so the real repo is untouched. It checks:
- An empty work dir is seeded from the published repo, and nothing is rebuilt.
- `--only` on a new repo is refused.
- A server change without a version bump is refused.
- A different signing key is refused.
- A release build is refused when it points at 127.0.0.1, has no pinned subkey, or uses `--force`.
- A name without the `kiri-` prefix is refused.
- A `pkgrel` bump publishes the new version with its `.sig` and removes the old one from the folder and the database.

## Problems found and fixed along the way

- **Independent review (3 reviewers, each finding refute-checked): 13 confirmed, all fixed.**
  - Key rotation would have cut off installed machines: an unpinned subkey, and `kiri.asc` drifting away from the actual signatures.
  - An interrupted build could leave unindexed packages.
  - An empty work dir combined with `rsync --delete` could wipe the published repo.
  - Release builds accepted the localhost server.
  - A failed `add-kiri-repo.sh` left pacman.conf broken.
  - Copying package files stripped CR bytes from every file, which would corrupt images.
  - Tests could pass for the wrong reasons.
- **Found by the stricter tests:**
  - An unknown key makes pacman try public keyservers, which made the test hang.
  - `pacman -U kiri-keyring` fails while a cached `[kiri]` database can't be verified. The recovery steps are now in `docs/SIGNING-KEY.md`.
  - pacman 7.1 doesn't embed package signatures in the database, so the `.sig` files must be published.

## Deviation from CLAUDE.md

"A test CachyOS **VM**" was done as a fresh CachyOS root (chroot). It exercises the same
pacman, keyring and pacman.conf, but not systemd boot. A VM test comes with the kiriOS ISO
in Phase 4.
