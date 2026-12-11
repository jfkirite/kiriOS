# The `[kiri]` overlay repository

`[kiri]` holds **only kiriOS's own packages**, plus a few programs Arch doesn't ship
that we build from their official upstream sources (`pkgs/aur/`, from Phase 3).
Everything else, including kernel, drivers, Mesa, LibreOffice and security updates,
comes straight from the Arch Linux repositories.

## Rules (enforced by `scripts/build-packages.sh`)

- Package names start with `kiri-` (programs in `pkgs/aur/` keep their upstream name).
- A package's folder is named after its `pkgbase` (= `pkgname` for a normal package), and every
  dependency must exist. Split packages (several pkgnames from one PKGBUILD, e.g.
  `nvidia-580xx-utils` → also `nvidia-580xx-dkms`, `opencl-nvidia-580xx`) are allowed only in `pkgs/aur/`.
- The build stops if a name already exists in the Arch repos. `replaces=` is never allowed
  (pacman obeys it from any repo, whatever the order). `provides=`/`conflicts=` naming an
  Arch package is allowed only when listed in `pkgs/upstream-overlap.allow` as
  `<our pkgname>:<arch package>`, checked per pkgname of a split package (for example
  the NVIDIA 580xx driver), with the reason in PLAN §4.
- Programs we build from upstream sources: every remote source has a checksum, git sources
  are pinned with `#commit=`, and plain `http://`, `ftp://` and `git://` are refused.
- These checks read Arch's package lists in the build chroot, refreshed on every run, so
  a package Arch renamed or dropped yesterday is caught.
- The builder, the chroot and the ISO profile may use Arch's repos only, with signatures
  required (`scripts/lib/arch-only.sh`, which also reads `Include` files). A chroot that
  holds CachyOS-built packages is refused.
- No `epoch` (the `:` breaks download URLs on some hosts).
- `[kiri]` is the **last** repo in `/etc/pacman.conf`. pacman takes a package
  from the first repo that has it, so `[kiri]` can never replace an upstream package.
- `SigLevel = Required` for `[kiri]`: packages **and** the database must be signed by
  a trusted key.
- A version that is already in the repo is never rebuilt or re-signed. To change a
  package, bump `pkgrel` (or `pkgver`). That includes `kiri-mirrorlist` and `kiri-keyring`,
  whose content comes from `kiri-repo.conf`: the build stops if it changed without a bump.
- Versions only go up: the build stops if a package is older than the published one.
  Package files left by a run that died before updating the database are indexed only if
  newer and correctly signed; older ones are deleted. `repo-add -p` also refuses downgrades.
- Release channel: if there is no published repo in `repo/release/`, the build stops unless
  given `--first-release`, so a lost folder can never silently start a new, smaller repo.
- No `-debug` packages (Arch enables them by default; they would double the download size).
- The published folder (`repo/<channel>/`) is the source of truth. The work copy in
  `~/kirios-work` is seeded from it and must match it.
- Before publishing, every signature is verified against the repo's own `kiri.asc`.
- Release builds: servers must be `https://` on a real host; the signing subkey must
  already be in the published `kiri-keyring` (see `docs/SIGNING-KEY.md`).

## Layout

A flat folder. Every file sits directly under the server URL, so any static web
host works, including GitHub Releases, which can't hold folders:

```
kiri.db  kiri.db.sig  kiri.files  kiri.files.sig      (real copies, no symlinks)
kiri.db.tar.gz(.sig)  kiri.files.tar.gz(.sig)          (same content, repo-add's names)
kiri-<name>-<ver>-<rel>-any.pkg.tar.zst  + .sig
kiri.asc                                               (public key(s), for add-kiri-repo.sh)
kiri.fpr                                               (fingerprint the repo is signed with)
```

pacman.conf on a machine:

```
[kiri]
SigLevel = Required
Include = /etc/pacman.d/kiri-mirrorlist     # from kiri-mirrorlist: Server = <URL>
```

## Building

```bash
./scripts/build-packages.sh --test-key   # throwaway key -> repo/test/
./scripts/build-packages.sh              # release key   -> repo/release/  (needs KIRI_RELEASE_KEY;
                                         #   the very first time also --first-release)
./scripts/test-repo.sh                   # fresh Arch root: 19 checks incl. tamper + revocation
./scripts/test-build-guards.sh           # 42 checks that the build refuses mistakes
```

Each package is built in a clean chroot (`~/kirios-work/chroot`, devtools) that uses
Arch's repos only (generic x86-64, Arch's own compiler flags). Settings are in `kiri-repo.conf`: the server
URLs and the release key fingerprint.

## Hosting (still open, PLAN §12)

`kiri-repo.conf` points at `http://127.0.0.1:8080`, the local test server, until this is
decided. The options:

| Option | Cost | Notes |
|---|---|---|
| **GitHub Releases** | free | Upload the folder's files as release assets; `Server = https://github.com/<owner>/<repo>/releases/download/<tag>`. Needs a GitHub repo, and so git, which is deferred. Assets ≤ 2 GiB (fine for `[kiri]`). Pacific users download from GitHub's CDN. |
| Any static web host / S3-compatible bucket | low | Upload the folder as is. |
| A server in the region (school/government/ISP) | varies | Best latency for Rarotonga; can sit behind the Phase 6 LAN cache. |
| Several of the above | — | List them all in `KIRI_REPO_SERVERS`; pacman tries them in order. |

**Moving hosts later:** change `KIRI_REPO_SERVERS`, bump `kiri-mirrorlist`'s `pkgver`, build,
and upload to both the old and new locations until machines have updated.

## Adding `[kiri]` to an existing Arch Linux machine

```bash
sudo ./scripts/add-kiri-repo.sh --server <URL> --fingerprint <40-hex fingerprint from the docs>
sudo pacman -Syu kiri-meta
```

The script checks the key fingerprint **and** that the repo database is signed by it
before changing anything. If a later step fails it puts `/etc/pacman.conf` back, so
Arch updates keep working. Running it again is safe.

Note: pacman 7.1's `repo-add` does not embed package signatures in the database, so
pacman downloads each `.pkg.tar.zst.sig`. Always upload them with the packages.
