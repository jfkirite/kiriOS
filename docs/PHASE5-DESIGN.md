# Phase 5: offline installation

Goal (CLAUDE.md Phase 5): a full install works with no network at all, including
the right NVIDIA driver, and the installed system then updates from the normal
online Arch and `[kiri]` repos.

## What was already offline after Phase 4

| Part | How |
|---|---|
| Base system, desktop, office, printing | Calamares `unpackfs` copies the live squashfs onto the disk; no package is downloaded |
| Keyring | `kiri-cleanup` makes a new pacman keyring and fills it from the packaged Arch and kiriOS keys (no network) |
| Kernel, initramfs, GRUB | Taken from the copied live system; `mkinitcpio`/`grub-install` run locally |
| Online repos afterwards | `kiri-cleanup` writes the normal `pacman.conf` (Arch repos, then `[kiri]`) |

The only thing that still needed packages was the **graphics driver step**
(`kiri-hwdetect-step`): the NVIDIA drivers are not on the live system (they
conflict with each other and would load on every PC).

## The offline driver repository

`scripts/build-iso.sh` adds a small pacman repository to the ISO, next to the
squashfs:

```
kirios/
  x86_64/airootfs.sfs        live system (copied to disk by unpackfs)
  repo/                      offline driver repo (never copied to disk)
    kiri-offline.db(.tar.gz) unsigned database (see "Trust")
    *.pkg.tar.zst + .sig     packages with their Arch / kiriOS signatures
```

### What goes in

`kiri-hwdetect --package-sets` (new in kiri-hwdetect 2026.12.08-2) prints every
package set the driver step can install, one per line:

```
nvidia-open-lts nvidia-utils                               RTX / GTX 16xx and newer
nvidia-580xx-dkms nvidia-580xx-utils linux-lts-headers     GTX 9xx / 10xx (DKMS)
vulkan-nouveau                                             older cards (optional)
nvidia-prime switcheroo-control                            hybrid laptops
```

The build reads this from the kiri-hwdetect **inside the new live system**, so the
repo can never get out of step with the program that uses it. Each set is resolved
against the live system's own package database (`pacman -Sp --needed` with a
temporary dbpath whose `local` is the live system's), so only what the live system
lacks is added: about 15 packages (the drivers, egl-* libraries, and dkms + gcc +
make + patch for the 580xx DKMS build; `linux-lts-headers` is already on the ISO).

### Guards in the build (it stops rather than ship a broken repo)

1. **No upgrades.** If a set would upgrade a package already on the live system,
   the Arch repos moved on during the build. Installing it would be a partial
   upgrade on the new PC, so the build stops ("run build-iso.sh again").
2. **Kernel match.** Every `usr/lib/modules/<version>` in a repo package must be a
   kernel on the live system (`nvidia-open-lts` depends on `linux-lts` without a
   version).
3. **Signatures present.** Every package has its `.sig`.
4. **Self-test.** With a pacman config that has *only* the new repo, every set must
   resolve against the live system and pass pacman's checksum and signature checks.

### Rebuilding the ISO image

mkarchiso has no hook between "make the ISO tree" and "write the ISO image". It
records each finished step as a stamp file in its work dir and skips stamped steps.
So build-iso.sh runs mkarchiso once, adds `repo/` to the ISO tree
(`<work>/iso/kirios/repo`), deletes the two stamps for the image step
(`iso._build_iso_image`, `build._build_buildmode_iso`) and runs mkarchiso again with
the same `SOURCE_DATE_EPOCH`. Only the xorriso step runs again, with archiso's own
boot options, label and version. No upstream file changes.

## Using it during install

`airootfs/etc/kiri/offline-repo.conf` (live system only):

```
[options]
CacheDir = /var/cache/pacman/pkg/
CacheDir = /run/archiso/bootmnt/kirios/repo/
SigLevel = Required DatabaseOptional
[kiri-offline]
Server = file:///run/archiso/bootmnt/kirios/repo
```

`unpackfs` copies it to the target. `kiri-hwdetect-step` (already written in
Phase 4) bind-mounts the boot medium read-only at the same path inside the target
and runs `kiri-hwdetect --install --root / --config /etc/kiri/offline-repo.conf`.
Because the repo folder is also a cache folder, pacman reads the packages in place
and copies nothing onto the disk.

Afterwards, on every exit path, the step deletes `/etc/kiri/offline-repo.conf` and
the `kiri-offline` sync database from the target, so the installed system only knows
the online repos.

### Trust

The packages keep their original Arch / kiriOS signatures and are checked against
the installed system's keyring (`SigLevel = Required`), which `kiri-cleanup` has
already filled. The database is unsigned on purpose: signing it would need the real
`[kiri]` key in every ISO build; it is protected by the ISO's checksum and
signature like the squashfs is. A changed database cannot get an unsigned or
foreign-signed package installed.

### When the repo is missing

If the boot medium is not at `/run/archiso/bootmnt` (unusual boot methods), the step
logs a warning, the install finishes without the NVIDIA driver (nouveau works), and
the user can run "Check my graphics driver" from the menu once online.

## Size

See the measured numbers in docs/test-results/phase5/README.md. The repo adds
roughly 0.6 GB; the ISO stays well under the 6 GB target.

## Testing

| Test | What it proves |
|---|---|
| `scripts/test-offline-repo.sh <iso>` | Runs the installer's real driver step from the ISO against a copy of its live system, inside a network namespace with no interfaces, with fake PCI IDs: GTX 1080 (580xx, real DKMS build), then RTX 2060 (switch to open), then Intel + GTX 1050 (580xx + PRIME). Checks clean-up, no cache copy, `pacman -Dk` |
| QEMU install with `-nic none` (UEFI and BIOS) | The whole installer, offline, then the installed system boots to the desktop with office and printing services |
| Real NVIDIA hardware | **Not possible in QEMU.** Must be checked on real machines (docs/HARDWARE-TESTED.md) |
