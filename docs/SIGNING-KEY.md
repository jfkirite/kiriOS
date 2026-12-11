# kiriOS signing key plan

Every package in `[kiri]` and the repository database are signed with GnuPG. pacman
refuses anything unsigned or signed by a key it doesn't trust (tested: see
`docs/test-results/phase2-arch/`). This file is the plan for the **real** release key.
**The real key has not been created yet.** Per CLAUDE.md, it is made only with
the project owner's explicit OK.

## Test key (exists now; throwaway)

- Fingerprint (this build PC): `DD22D44534E70F48039B7FCC35355E5291CCA0FB`.
- Created automatically by `./scripts/build-packages.sh --test-key` in
  `~/kirios-work/test-gnupg` inside the WSL build distro. It has no passphrase.
- Name: `kiriOS TEST key - not for release <test@kirios.invalid>`, ed25519, expires after 1 year.
- It signs only `repo/test/`. Never publish `repo/test/` for real machines.
- To throw it away, delete `~/kirios-work/test-gnupg` and `~/kirios-work/repo-test`. The next
  `--test-key` run makes a new one.

## Release key (to create with the owner)

| Item | Plan |
|---|---|
| Algorithm | ed25519 primary key (certify only) + ed25519 **signing subkey**. Supported by pacman's GnuPG. |
| Identity | `kiriOS Repository Signing Key <...>`, using an address the project controls (to decide) |
| Expiry | Subkey: 2 years, extended before it lapses. Primary: 5 years. |
| Where the primary key lives | **Offline only**: an encrypted USB stick (plus a second copy) kept by the owner. Never on the build PC or in CI. |
| Where the signing subkey lives | The build machine's `~/.gnupg` (passphrase-protected). If CI is added later (Phase 8), a GitHub Actions secret holding only the subkey. |
| Revocation certificate | Made at creation time and stored offline with the primary key. |
| Publishing the fingerprint | In `kiri-repo.conf` (`KIRI_RELEASE_KEY`), the website/docs and the user guide. Users check it when running `add-kiri-repo.sh`. |
| Never | Commit any private key or the revocation certificate; put the passphrase in a script; reuse the test key. |

### Creating it (when approved)

```bash
gpg --quick-gen-key "kiriOS Repository Signing Key <ADDRESS>" ed25519 cert 5y
gpg --quick-add-key <PRIMARY_FPR> ed25519 sign 2y
gpg --output kiri-revoke.asc --gen-revoke <PRIMARY_FPR>      # store offline
gpg --armor --export-secret-keys <PRIMARY_FPR> > primary.asc  # store offline
gpg --armor --export-secret-subkeys <PRIMARY_FPR> > subkeys.asc
gpg --delete-secret-keys <PRIMARY_FPR>                        # remove the primary from the build PC...
gpg --import subkeys.asc                                      # ...keeping only the signing subkey
shred -u subkeys.asc                                          # primary.asc goes to the offline USB, then shred it too
```

`gpg -K` should now show `sec#` (primary key not present) with a usable `ssb` signing subkey.

Then set `KIRI_RELEASE_KEY="<PRIMARY_FPR>"` in `kiri-repo.conf`, bump `pkgver` of
`kiri-keyring`, and run `./scripts/build-packages.sh --first-release` (without `--test-key`;
`--first-release` only this once, when no release repo exists yet).

## How trust reaches a machine

1. **New kiriOS installs (Phase 4):** the installer adds `[kiri]` and installs
   `kiri-keyring`. Its install script runs `pacman-key --populate kiri`, which
   imports and locally signs every fingerprint in `kiri-trusted`.
2. **Existing Arch Linux machines:** `add-kiri-repo.sh --server URL --fingerprint FPR`
   downloads `kiri.asc`, refuses it unless its primary-key fingerprint equals the
   one the user typed, then `pacman-key --add` + `--lsign-key`. This is the
   usual method for adding a signed third-party pacman repo.

## Rotating or revoking

Machines can only verify signatures from keys that their installed `kiri-keyring`
already contains. A new key must therefore **reach machines before it signs
anything**. `build-packages.sh` enforces this: it refuses to sign with a key that
is missing from the currently published `kiri-keyring`.

Settings in `kiri-repo.conf`: `KIRI_RELEASE_KEY` (primary key that users pin),
`KIRI_SIGNING_SUBKEY` (the exact subkey that signs, pinned so a newly added subkey is
never used early), `KIRI_EXTRA_TRUSTED_KEYS`, `KIRI_REVOKED_KEYS`.

**New signing subkey (e.g. the 2-year subkey is due):**
1. On the offline machine: `gpg --quick-add-key <PRIMARY> ed25519 sign 2y`. Import the
   updated public key (and the new secret subkey) on the build machine.
2. Release N: bump `kiri-keyring` `pkgver` and build. It now carries the new subkey, but it is
   still signed with the **old** pinned `KIRI_SIGNING_SUBKEY`.
3. Wait until machines have updated (how long depends on how often offices update).
4. Release N+1: set `KIRI_SIGNING_SUBKEY` to the new subkey and build. To re-sign
   everything already published with it, add `--rotate`.

**New primary key (old one retired or compromised):**
1. Release N: add the new primary to `KIRI_EXTRA_TRUSTED_KEYS`, bump `kiri-keyring`, build
   (still signed with the old key). Machines now trust both.
2. Release N+1: set `KIRI_RELEASE_KEY`/`KIRI_SIGNING_SUBKEY` to the new key, move the old
   primary to `KIRI_REVOKED_KEYS` (and out of the trusted list), bump `kiri-keyring`, and run
   `./scripts/build-packages.sh --rotate`. Every existing package and the database are
   re-signed with the new key (package bytes don't change). `kiri.asc` and `kiri.fpr`
   switch to the new key. Publish the new fingerprint for `add-kiri-repo.sh` users.
3. `pacman-key --populate kiri` on machines disables the revoked key (tested:
   `docs/test-results/phase2/`).

If a key is **compromised**, do both releases at once only if the old key can no longer be
trusted at all. Machines then need the manual recovery below.

## Recovery on a machine that lost trust

If `pacman -Sy` says `kiri: key ... is unknown` (for example a keyring reset), the
cached `[kiri]` database blocks even a local `pacman -U` (pacman loads all sync
databases). As root:

```bash
rm -f /var/lib/pacman/sync/kiri.*
pacman -U kiri-keyring-<version>-any.pkg.tar.zst     # from USB or downloaded; check its .sig
pacman -Sy
```
