# Project: kiriOS — a CachyOS-based distro for the Cook Islands and the Pacific

> **How to use this file:** Put it at the root of an empty git repo, open Claude Code
> there, and say: *"Read CLAUDE.md and start Phase 0."* Work through one phase at a
> time. The distro is named **kiriOS**; package prefix `kiri-`, repo `[kiri]`, os-release `ID=kirios`.

---

## 1. What we are building (read this first, Claude)

A **derivative** of CachyOS, not a hard fork. That distinction is the most important
design rule in this project:

- **We do NOT rebuild or copy CachyOS or Arch packages.** Installed systems keep
  using the official CachyOS and Arch repositories, so every kernel, driver, Mesa,
  LibreOffice and security update arrives from upstream the same day it does for
  CachyOS users.
- **We add one small overlay repository (`[kiri]`)** that contains only our own
  packages: meta-packages that pull in the right software, config/defaults packages,
  branding, and a few AUR packages we pre-build (e.g. OnlyOffice).
- **We build our own live/installer ISO** by forking CachyOS's ISO build scripts
  (`https://github.com/CachyOS/CachyOS-Live-ISO`) and changing the package list,
  defaults, installer settings and branding.

Because of this, "staying up to date with CachyOS" means two things only:
1. Installed systems: automatic, since they point at CachyOS repos.
2. Our ISO build scripts: periodically merge `upstream/master` of CachyOS-Live-ISO
   into our fork (Phase 8 automates this).

### Target users and constraints

- Offices, schools, government, small businesses and home users in the Cook
  Islands (Rarotonga + Pa Enua) and the wider Pacific.
- **Internet is limited and expensive**, and on outer islands it's often slow,
  metered or intermittent. Installs must work **fully offline** from USB, and updates
  must use as little data as possible.
- **Power cuts happen.** An interrupted update must never leave a machine unbootable.
- **Mixed and often older hardware:** second-hand laptops and desktops, Intel/AMD/
  NVIDIA graphics of many generations, many brands of printers and scanners.
- Non-technical users. After install, everything should just work: office suite,
  printing, scanning, Wi-Fi, video calls, PDFs, local language and timezone.

### Correcting one common misconception

The goal "drivers and office loaded in the kernel" really means **preinstalled and
auto-configured**. Only some of this lives in the kernel:

| Component | Where it actually lives | How we make it "no hassle" |
|---|---|---|
| Intel / AMD GPU | In-kernel (`i915`/`xe`, `amdgpu`) + Mesa userspace | Already in `linux-cachyos`; ship Mesa + Vulkan drivers |
| NVIDIA GPU | Out-of-tree kernel module (open or proprietary, generation-dependent) | Let **chwd** (CachyOS hardware detection) choose the right one at install; cache all NVIDIA variants on the ISO for offline installs |
| Wi-Fi / Bluetooth firmware | `linux-firmware*` packages | Ship all firmware packages |
| Printers / scanners | **Userspace** (CUPS, drivers, SANE), not kernel | Preinstall broad driver set + driverless IPP + auto-discovery |
| Office / apps | Userspace | Meta-package `kiri-office` |

Do not try to compile printer drivers or office software into the kernel. That
isn't possible, and it would break the "keep getting CachyOS updates" goal.

---

## 2. Rules for Claude Code while working on this repo

1. **Work phase by phase** (Section 4). At the end of each phase, summarize what
   changed, show how to test it, and stop for my OK before starting the next phase.
2. **Never modify or re-host upstream CachyOS/Arch packages.** If something seems to
   need a patched upstream package, stop and explain the trade-off to me first.
3. **Check, don't assume.** CachyOS changes package names and scripts over time
   (for example, NVIDIA driver packages were restructured in late 2025). Before you
   reference a package, verify it exists with `pacman -Si <pkg>` or by reading the
   current files in the upstream ISO repo. If something listed in this file no longer
   exists, find the current equivalent and tell me.
4. **Keep our changes small and isolated** so upstream merges stay easy: prefer
   adding new files and package lists over editing upstream files. When you must edit
   an upstream file, keep the diff minimal and note it in `docs/UPSTREAM-DIFF.md`.
5. **Ask before** anything that publishes or costs money: pushing to GitHub,
   creating releases, creating GPG keys that will be used for signing, or enabling
   paid CI.
6. **Never commit secrets** (GPG private keys, tokens). Use GitHub Actions secrets.
7. Build tasks need root and an Arch-based host (or an `archlinux` container).
   If the current machine isn't suitable, tell me and use the container approach in
   Phase 1.
8. Keep `docs/` up to date as you go: what was built, how to rebuild, how to release.

---

## 3. Target repository layout

```
kirios/
├── CLAUDE.md                     # this file
├── iso/                          # fork of CachyOS-Live-ISO (git subtree or submodule)
├── pkgs/                         # PKGBUILDs for our overlay repo [kiri]
│   ├── kiri-meta/                # main meta-package (depends on the groups below)
│   ├── kiri-office/              # office & productivity meta-package
│   ├── kiri-printing/            # printers & scanners meta-package
│   ├── kiri-pacific-defaults/    # locale, timezone, keyboard, fonts, mirrors, data-saving
│   ├── kiri-branding/            # wallpapers, logos, os-release, boot splash, about info
│   ├── kiri-update/              # safe, low-data updater + notifier
│   ├── kiri-welcome/             # first-boot welcome app (optional, later)
│   └── aur/                      # AUR packages we pre-build (e.g. onlyoffice-bin)
├── repo/                         # build output: signed packages + repo DB (gitignored)
├── scripts/
│   ├── build-packages.sh         # builds pkgs/ into repo/ in a clean chroot
│   ├── build-iso.sh              # wraps iso/buildiso.sh with our profile
│   ├── test-vm.sh                # boots ISO in QEMU (BIOS + UEFI)
│   └── sync-upstream.sh          # merges latest CachyOS-Live-ISO
├── .github/workflows/            # CI: packages, ISO, upstream sync
└── docs/
    ├── BUILD.md
    ├── RELEASE.md
    ├── UPSTREAM-DIFF.md
    ├── HARDWARE-TESTED.md
    └── USER-GUIDE.md             # plain-English guide for end users / IT staff
```

---

## 4. Phases

### Phase 0: Research and plan (no building yet)

1. Clone `https://github.com/CachyOS/CachyOS-Live-ISO` into a scratch folder and read
   it end-to-end: `buildiso.sh`, the profile folders, package lists, `airootfs/`,
   how the Calamares installer and its config are pulled in, and how `chwd` is run
   during install.
2. Write `docs/PLAN.md` covering:
   - Which upstream profile we base on (default to the **KDE Plasma desktop**
     profile. It's familiar to Windows users and has good printer/settings GUIs).
     Propose an XFCE "lite" edition for very old PCs as a later, optional extra.
   - Exactly which files we'll add vs modify.
   - How the installer's packages/config are sourced, and where we'll hook in our
     defaults (locale, timezone, keyboard, extra packages, `[kiri]` repo).
   - How offline install works upstream today (if at all), and our approach (Phase 5).
   - Current names of the NVIDIA, firmware, office and printing packages (verified).
3. Stop and show me the plan.

**Done when:** `docs/PLAN.md` exists and I've approved it.

### Phase 1: Build environment and an unmodified upstream ISO

1. Set up a reproducible build environment:
   - Preferred: an `archlinux:latest` Docker/Podman container (privileged, for
     loop devices) with CachyOS repos + keyring added, running the build.
   - Alternative: a CachyOS host or VM.
   - Script it in `scripts/build-iso.sh` so the same command works locally and in CI.
2. Add CachyOS-Live-ISO as `iso/` (git subtree preferred, so CI doesn't need
   submodule auth), with a remote named `upstream`.
3. Build the **unmodified** upstream ISO and boot it in QEMU (`scripts/test-vm.sh`,
   test both UEFI with OVMF and legacy BIOS).

**Done when:** the stock ISO builds from our scripts and boots to the live desktop.

### Phase 2: The `[kiri]` overlay repository

1. Create a GPG signing key plan (ask me before generating the real key). Use a
   throwaway key for local testing.
2. Write `scripts/build-packages.sh`: builds every `pkgs/*` PKGBUILD in a clean
   chroot (`devtools`/`makechrootpkg` with CachyOS repos enabled), signs packages,
   and runs `repo-add --sign` to produce `repo/kiri.db`.
3. Hosting: start with **GitHub Releases** of this repo (free, and pacman can use the
   release download URL as `Server =`). Document how to move to a real mirror later.
4. Create `kiri-keyring` package so installed systems trust our key, and a
   `kiri-mirrorlist` package containing the `[kiri]` server line.
5. `[kiri]` must be listed **after** the CachyOS and Arch repos in `pacman.conf` so it
   can never override an upstream package by accident. Our package names all start
   with `kiri-` (except pre-built AUR packages) to avoid collisions.

**Done when:** a test CachyOS VM can add `[kiri]`, `pacman -Syu kiri-meta` works, and
signature checks pass.

### Phase 3: Meta-packages (the software set)

Create the meta-packages below. **Verify every package name first** and replace any
that have been renamed. Prefer official repo packages; use AUR only where noted.

**`kiri-office`** (office & productivity)
- `libreoffice-fresh` + `libreoffice-fresh-en-gb` (UK/NZ English spelling, closest
  to Cook Islands usage) + `hunspell-en_gb`, `hunspell-en_us`, `hyphen-en`
- `onlyoffice-bin` (AUR, pre-built into `[kiri]`) for best Microsoft Office file
  compatibility; LibreOffice stays the default
- `thunderbird`, `firefox` (with a policies.json: no telemetry, uBlock Origin optional
  but recommended, sensible homepage)
- `okular` (PDF viewer + form filling + signing), `pdfarranger` (merge/split PDFs)
- `gwenview`, `spectacle`, `ark` + `unzip`/`p7zip`/`unrar` (open zips from email)
- `kcalc`, `kate`, `gimp` (optional), `vlc` or `mpv` + codecs (`gst-plugins-*`, `ffmpeg`)
- Fonts: `noto-fonts`, `noto-fonts-extra`, `noto-fonts-emoji`, `ttf-liberation`,
  `ttf-carlito`, `ttf-caladea` (metric-compatible with Calibri/Cambria/Arial/Times,
  so Word documents keep their layout). Confirm macron characters (ā ē ī ō ū) render.
- Video calls: browser-based Zoom/Teams/Meet work in Firefox; document this. Don't
  bundle proprietary clients in the ISO; provide a one-click Flatpak option in the
  welcome app instead (Phase 7) for those who want them.

**`kiri-printing`** (printers & scanners, the biggest "no hassle" win)
- `cups`, `cups-pdf`, `cups-filters`, `ghostscript`, `ipp-usb` (USB printers act as
  driverless network printers), `avahi` + `nss-mdns` (auto-discover network printers)
- Drivers: `gutenprint`, `foomatic-db`, `foomatic-db-engine`, `foomatic-db-nonfree`,
  `foomatic-db-ppds`, `foomatic-db-nonfree-ppds`, `hplip`, `splix` (Samsung),
  `epson-inkjet-printer-escpr`, `epson-inkjet-printer-escpr2`, `brlaser` (Brother laser)
- Check which common brands in the region (Canon, Brother, Epson, HP, Kyocera, Ricoh)
  still lack a free driver, and list in `docs/HARDWARE-TESTED.md` which ones need an
  AUR/vendor driver. Pre-build the important ones into `[kiri]` **only if the licence
  allows redistribution**; otherwise document the manual step.
- Scanning: `sane`, `sane-airscan` (driverless scanning), `simple-scan` or `skanpage`
- GUI: `print-manager` (KDE) and `system-config-printer`
- Enable: `cups.socket`, `avahi-daemon.service`, `ipp-usb.service`
- nsswitch: add `mdns_minimal [NOTFOUND=return]` to `hosts:` (do this via a package
  hook or the defaults package, not by hand-editing)
- Users created by the installer must be in the groups needed to manage printers
  and scanners (check current Arch requirements; `lp` for scanners where needed)

**Drivers (no meta-package needed, but verify on the ISO)**
- Ensure the ISO and installed system include: `linux-cachyos` + `linux-cachyos-lts`
  (LTS as a fallback boot entry for older/odd hardware), all `linux-firmware*` split
  packages, `sof-firmware`, `alsa-firmware`, `mesa`, `vulkan-radeon`,
  `vulkan-intel`, `intel-media-driver`, `libva-intel-driver` (older Intel),
  `libva-mesa-driver`, `bluez`, `bluez-utils`, `networkmanager`, `modemmanager`
  (USB/4G dongles are common), `usb_modeswitch`.
- **NVIDIA:** do not hard-code a driver. Rely on **chwd**, which CachyOS runs during
  installation to choose the right driver per GPU generation (modern open modules for
  newer cards; legacy branches such as the 580xx series for GTX 10-series/Pascal and
  older). Our job: make sure **every NVIDIA package chwd might select is in the ISO's
  offline package cache** (Phase 5), so this also works with no internet.
- `kiri-meta` should depend on `chwd` so users can re-run detection later
  (`sudo chwd -a`).

**`kiri-pacific-defaults`** (regional defaults; see Section 5)

**`kiri-meta`** depends on all of the above + `kiri-branding` + `kiri-update`.

**Done when:** `pacman -S kiri-meta` on a stock CachyOS VM gives the full kiriOS
experience, apart from the ISO/installer branding.

### Phase 4: Customize the ISO and installer

1. In `iso/`, create our profile (copy the chosen upstream profile to a new name,
   e.g. `kiri-desktop`, rather than editing theirs). Add `[kiri]` to its
   `pacman.conf`, and add `kiri-meta` to its package list.
2. Installer (Calamares) defaults, using whatever mechanism the upstream ISO uses
   (found in Phase 0):
   - Timezone: **Pacific/Rarotonga**, region Pacific
   - Locale: **en_NZ.UTF-8** (gives NZ dollar formatting and dd/mm/yyyy dates); also
     generate `mi_NZ.UTF-8` (Māori) and `en_US.UTF-8`
   - Keyboard: **US layout** default, with the **NZ Māori (`nz` variant `mao`)**
     layout added as a second layout (AltGr+vowel types macrons), switchable from the
     panel
   - Default filesystem: **btrfs with snapshots** (power-cut protection; see Section 5)
   - Make sure our extra packages and `[kiri]` repo are installed into the target
     system, and that chwd runs during install as it does upstream
   - Offer **"Offline install (recommended)"** as the default choice (Phase 5)
3. Branding: our name, logo, wallpapers, Calamares slideshow, boot menu text,
   `/etc/os-release` (`ID=kirios`, `ID_LIKE="cachyos arch"`), Plymouth theme.
   **Do not use CachyOS logos or name as our brand** (trademark); state "Based on
   CachyOS" in the About screen and docs.
4. Live session: auto-login, a desktop icon "Install kiriOS", and Firefox/
   LibreOffice usable in the live session so people can try before installing.

**Done when:** our ISO builds, boots in QEMU, shows our branding, and installs with
the Rarotonga defaults preselected.

### Phase 5: Offline installation (critical for outer islands)

1. Make the ISO carry **every package needed for an install**, including all GPU
   driver variants chwd could pick, `linux-cachyos-lts`, and both the x86-64 and
   x86-64-v3 package variants if the installer selects repos by CPU level (check how
   upstream handles CPU levels, and make sure older CPUs without v3 support still
   install offline).
2. Implement it as a local pacman repo on the ISO (e.g. `/opt/kiri-offline/` with a
   `repo-add` database) that the installer uses with `pacman --config` pointing at it,
   so installation never needs the network.
3. After install, the target's `pacman.conf` must point at the normal online CachyOS,
   Arch and `[kiri]` repos so updates work once a connection exists.
4. Keep ISO size reasonable: aim for under ~6 GB so it fits on 8 GB USB sticks. If too
   big, list what to trim (e.g. drop extra LibreOffice languages) and ask me.
5. Test by booting the ISO in QEMU **with networking disabled** (`-nic none`) and
   completing a full install for: Intel-only, AMD-only, and NVIDIA-emulation-not-
   possible → document that NVIDIA offline install must be tested on real hardware.

**Done when:** a full install succeeds with no network, and the installed system
boots with working desktop, office, and printing services.

### Phase 6: Low-data, power-safe updates (`kiri-update`)

1. **Power-cut safety:** btrfs + `snapper` (or whatever CachyOS currently uses,
   e.g. its snapper/limine integration) with automatic pre/post snapshots on every
   pacman transaction, and the bootloader able to boot an older snapshot. Document
   "how to roll back" in plain English in `docs/USER-GUIDE.md`.
2. **Low data use:**
   - Don't download updates automatically on metered connections (respect
     NetworkManager's metered flag). Many Pacific connections are mobile/prepaid.
   - A simple tray notifier: "Updates available (≈ 450 MB). Install now / Later /
     Only security & drivers." Show the download size before downloading.
   - `pacman.conf`: `ParallelDownloads` tuned for slow links (e.g. 3), keep a sensible
     package cache with `paccache` timer (keep last 2 versions, so we can roll back
     without re-downloading).
   - Mirror selection: rank mirrors from the region (NZ, Australia, Singapore, US
     west coast) rather than global; check what `cachyos-rate-mirrors` does and
     whether we can bias it, otherwise ship a sensible static fallback list.
   - Flatpak (if used) must not auto-update in the background.
3. **Office/school LAN cache (big savings):** document and package an optional
   `kiri-cache-server` setup using a pacman caching proxy (e.g. `pacoloco` or
   `flexo`, verify current options). One machine downloads updates once and the rest
   of the office/school pulls them over the LAN. Clients discover it via a simple
   setting in the welcome app.
4. Also offer "update from USB": export the cache from an up-to-date machine to a
   USB stick and update other machines offline from it. Document the commands; wrap
   them in a small script/GUI if simple.
5. Safety net: before a big update, the updater checks battery (laptops must be on
   AC or >50%) and warns that the PC must not be switched off.

**Done when:** an update can be interrupted (kill the VM mid-update) and the system
still boots, either directly or via the previous snapshot.

### Phase 7: First-boot welcome app (optional but recommended)

A small welcome app (could be a fork/extension of CachyOS Hello, or a simple Qt/
Python app) with big plain buttons:
- "Set up a printer" → opens print-manager (most printers auto-appear already)
- "Connect to the office update cache"
- "Install Zoom / Teams / WhatsApp Desktop / etc." via Flatpak (only on request,
  shows download size)
- "Check my graphics driver" → runs `chwd` and shows result
- Language: English now; leave strings ready for Cook Islands Māori translation
  later (use gettext). Don't machine-translate; mark it for a native speaker.

### Phase 8: CI/CD and staying in sync with CachyOS

GitHub Actions workflows:
1. **`packages.yml`:** on push to `pkgs/`, build changed packages in an
   `archlinux` container with CachyOS repos, sign with the key from secrets, upload to
   the `[kiri]` release. Also runs weekly to rebuild AUR packages we track
   (e.g. OnlyOffice) when upstream bumps.
2. **`iso.yml`:** monthly (and on manual trigger) builds the ISO, generates
   `sha256sum` + GPG signature, uploads as a **draft** release (I publish manually).
   Note: ISO builds need privileged containers/loop devices, and GitHub's free runners
   have limited disk. If it doesn't fit, tell me and propose a self-hosted runner.
3. **`upstream-sync.yml`:** weekly, fetches `CachyOS-Live-ISO` upstream, attempts
   a merge into `iso/`, builds a test ISO, and opens a **pull request** for me to
   review (never auto-merges). Conflicts get listed in the PR description.
4. A smoke test in CI: boot the built ISO in QEMU headless and check it reaches the
   live session (e.g. via serial console / a systemd unit that writes a marker).

### Phase 9: Testing and release

1. `docs/HARDWARE-TESTED.md`: a checklist table to fill in on real machines that are
   common locally. For each: boot live, install offline, graphics driver chosen by
   chwd, Wi-Fi, sound, webcam, suspend/resume, print a test page, scan a page, open
   a .docx/.xlsx/.pptx from email, Zoom/Teams in browser, update + rollback.
   Include at least: an old Intel laptop (4th–8th gen), an AMD Ryzen laptop, a desktop
   with an older NVIDIA (GTX 9xx/10xx), a desktop with a recent NVIDIA (RTX), and the
   2–3 most common office printers.
2. `docs/RELEASE.md`: version naming (e.g. `2026.12`), how to build, sign, test,
   publish, and how users verify the checksum.
3. `docs/USER-GUIDE.md`: plain-English (and later Māori) guide: writing the ISO to
   USB (Ventoy / balenaEtcher / Rufus in DD mode), installing, printing, updating,
   rolling back, getting help.

---

## 5. Pacific / Cook Islands defaults (put these in `kiri-pacific-defaults`)

| Setting | Value | Why |
|---|---|---|
| Timezone | `Pacific/Rarotonga` (UTC−10, no daylight saving) | Cook Islands time |
| Locale | `en_NZ.UTF-8` (default), plus `mi_NZ.UTF-8`, `en_US.UTF-8` | NZ dollar, NZ date formats, NZ English |
| Keyboard | US + NZ Māori (`nz` `mao`) as second layout | Typing macrons for Cook Islands Māori names and words |
| Paper size | **A4** (`/etc/papersize`, LibreOffice default, CUPS default) | Regional standard; prevents "load Letter paper" printer errors |
| Spellcheck | en-GB / en-NZ dictionaries default | Local spelling |
| Currency | NZD (from `en_NZ`) | Cook Islands uses NZ dollar |
| Fonts | Noto (full Unicode + macrons), Liberation, Carlito, Caladea | Correct display of Office documents and Pacific languages |
| Mirrors | Prefer NZ / AU / nearby mirrors | Lower latency over the regional submarine cable |
| Updates | Ask-first, show size, honor metered | Expensive data |
| Filesystem | btrfs + automatic snapshots | Power cuts |
| NTP | systemd-timesyncd enabled; also fine if offline for long periods | Outer islands |

Make all of these overridable in the installer (users in Samoa, Tonga, Fiji, Niue,
etc. will pick their own timezone and locale; the Cook Islands values are just the
preselected defaults). Consider a simple country picker in the installer or welcome
app that sets timezone + locale for Pacific nations in one click.

---

## 6. Definition of done for v1.0

- [ ] One ISO, under ~6 GB, boots on UEFI and BIOS PCs
- [ ] Fully offline install, with Rarotonga defaults preselected
- [ ] Correct GPU driver automatically for Intel, AMD, and old + new NVIDIA
- [ ] LibreOffice (+ OnlyOffice), email, browser, PDF tools work out of the box
- [ ] Common USB and network printers appear automatically; scanning works
- [ ] Updates come straight from CachyOS/Arch; our `[kiri]` repo adds only our pieces
- [ ] Updates are ask-first, low-data, and survive a power cut (snapshot rollback)
- [ ] Optional LAN update cache for offices/schools
- [ ] CI builds packages and ISOs; weekly upstream-sync PRs
- [ ] Docs: build, release, upstream diff, hardware tested, user guide
