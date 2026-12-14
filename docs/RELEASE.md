# Releasing kiriOS

## Version names

`YYYY.MM` (for example `2027.01`), the month the ISO was built. A fixed rebuild in the same
month is `YYYY.MM.1`. Installed systems don't have versions: they follow Arch (`core`, `extra`, `multilib`).

## Before the first release (owner steps, once)

1. **Create the real signing key** with the owner (docs/SIGNING-KEY.md). Put the fingerprint in
   `kiri-repo.conf` (`KIRI_RELEASE_KEY`, `KIRI_SIGNING_SUBKEY`) and rebuild `kiri-keyring`. It
   signs the package files on the ISO and in USB bundles, and the ISO checksum.
2. **Create the GitHub repository** and push this project (CLAUDE.md: only with the owner's OK).
   `.github/workflows/packages.yml` is **unused** since 2026-12-10 (no hosted `[kiri]`); kept
   only for reference.

## Each release

1. **Packages are current:** build the changed `pkgs/` with `./scripts/build-packages.sh`
   into the local repo; look at `scripts/check-upstream.sh` and update what is due (review, pin
   checksums, build from the official source: CLAUDE.md §2 rule 10).
2. **Build the ISO** on the builder: `./scripts/build-iso.sh --repo repo/release`, then sign the
   checksum with `gpg --detach-sign --armor *.sha256`.
3. **Test the ISO** before publishing (at least):
   - boots UEFI and BIOS in QEMU (`scripts/test-vm.sh`), offline install completes;
   - `scripts/test-offline-repo.sh` passes (driver repo);
   - one real machine from docs/HARDWARE-TESTED.md if anything driver-related changed;
   - for kiri-update changes: the K-tests in docs/UPDATES-MAINTAINERS.md.
4. **USB package bundle** for PCs already installed (owner 2026-12-14: updated in place, nothing
   wiped): `./scripts/make-usb-bundle.sh --out /path/to/usb` copies the newest signed `kiri-*`
   packages from `repo/release` (not the live-ISO-only `kiri-calamares-config` and
   `kiri-live-overrides`; or name the packages) with `install-kiri-update.sh`, `README.txt` and
   `SHA256SUMS`. On the PC: `sudo bash install-kiri-update.sh` checks the files, checks every
   signature against the PC's own kiri-keyring, keeps only installed packages that are newer,
   makes a snapper safety copy and runs `pacman -U` with `LocalFileSigLevel = Required`.
   Check the script with `./scripts/test-usb-bundle.sh` (local, no downloads). A bundle from
   `repo/test` needs `--test-key` and is for test PCs only.
5. **Publish:** only the owner publishes the ISO (e.g. a GitHub release), with short notes in
   plain English (what's new, known problems).


## How users check a download

On Windows (PowerShell), in the download folder:

```powershell
Get-FileHash .\kirios-2027.01-x86_64.iso -Algorithm SHA256
```

The long code it shows must match the one in `kirios-2027.01-x86_64.iso.sha256` on the
release page. On Linux: `sha256sum -c kirios-*.sha256`. IT staff can also check the signature:
`gpg --verify kirios-*.sha256.asc` with the kiriOS key fingerprint from the website.

## Keeping in step with Arch

- Installed systems update straight from Arch; nothing to do per release.
- The weekly **upstream-sync** pull request carries archiso `releng` changes into
  `iso/kiri-desktop/`. Review it with docs/UPSTREAM-DIFF.md, build a test ISO, boot it, merge.
- Arch news never holds updates (2026-12-10); the Updates page shows the latest headline.
