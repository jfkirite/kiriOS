# Project: kiriOS — an Arch Linux-based distro for the Cook Islands and the Pacific

> **2026-12-08: rebased from CachyOS to plain Arch Linux.** CachyOS's repository policy
> forbids other distributions from redistributing its packages (docs/CACHYOS-POLICY.md).
> The current plan is docs/PLAN.md (version 2); the CachyOS version of this file is in
> docs/research/phase0/CLAUDE-v1-cachyos.md.

> **How to use this file:** Put it at the root of an empty git repo, open Claude Code
> there, and say: *"Read CLAUDE.md and start Phase 0."* Work through one phase at a
> time. The distro is named **kiriOS**; package prefix `kiri-`, repo `[kiri]`, os-release `ID=kirios`.

---

## 1. What we are building (read this first, Claude)

A **derivative** of Arch Linux, not a fork. That distinction is the most important
design rule in this project:

- **We do NOT rebuild or copy Arch packages.** Installed systems use the official Arch
  repositories (`core`, `extra`), so every kernel, driver, Mesa, LibreOffice and security
  update arrives the same day it does for Arch users.
- **We add one small overlay repository (`[kiri]`)** that contains only our own
  packages (meta-packages, defaults, branding, our tools) plus a few programs Arch doesn't
  ship that we build ourselves from official upstream sources (the Calamares installer,
  free printer drivers, NVIDIA's legacy 580xx driver).
- **We build our own live/installer ISO** from archiso's official `releng` profile, with our
  package list, defaults, the Calamares installer and our branding.
- We may say "based on Arch Linux" in plain text, but never use "Arch" in our name or the Arch
  logo in our branding (Arch trademark policy).

"Staying up to date" means: installed systems follow Arch automatically; our ISO profile is
re-diffed against `releng` when archiso changes (Phase 8).

### User experience rules (owner requirements, 2026-12-08)

- **Nobody ever needs the terminal** to get software or do daily work. Every task has a GUI
  and should feel as hassle-free as Windows.
- **Flatpak (Flathub) through Discover is how users get extra apps.** The AUR never reaches
  users: no AUR helper and no AUR anywhere in the GUI. Discover is Flatpak-only (no PackageKit).
- **Drives just work:** USB sticks, SD cards, phones and internal drives are detected and
  mounted automatically, and Flatpak apps can see them.
- **Stable kernel:** `linux-lts`.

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
| Intel / AMD GPU | In-kernel (`i915`/`xe`, `amdgpu`) + Mesa userspace | Already in `linux-lts`; ship Mesa + Vulkan drivers |
| NVIDIA GPU | Out-of-tree kernel module (open or proprietary, generation-dependent) | Our **kiri-hwdetect** picks the right one at install (open modules / 580xx legacy / nouveau); all variants are on the ISO for offline installs |
| Wi-Fi / Bluetooth firmware | `linux-firmware*` packages | Ship all firmware packages |
| Printers / scanners | **Userspace** (CUPS, drivers, SANE), not kernel | Preinstall broad driver set + driverless IPP + auto-discovery |
| Office / apps | Userspace | Meta-package `kiri-office` |

Do not try to compile printer drivers or office software into the kernel. That
isn't possible, and it would break the "keep getting Arch updates" goal.

---

## 2. Rules for Claude Code while working on this repo

1. **Work phase by phase** (Section 4). At the end of each phase, summarize what
   changed, show how to test it, and stop for my OK before starting the next phase.
2. **Never modify or re-host upstream Arch packages, and never use CachyOS packages or repos.** If something seems to
   need a patched upstream package, stop and explain the trade-off to me first.
3. **Check, don't assume.** Arch changes package names over time
   (for example, the NVIDIA driver packages were restructured in late 2025). Before you
   reference a package, verify it exists with `pacman -Si <pkg>` or by reading the
   current archiso files. If something listed in this file no longer
   exists, find the current equivalent and tell me.
4. **Keep our changes small and isolated** so upstream merges stay easy: prefer
   adding new files and package lists over editing upstream files. When you must edit
   an upstream file, keep the diff minimal and note it in `docs/UPSTREAM-DIFF.md`.
5. **Ask before** anything that publishes or costs money: pushing to GitHub,
   creating releases, creating GPG keys that will be used for signing, or enabling
   paid CI.
6. **Never commit secrets** (GPG private keys, tokens). Use GitHub Actions secrets.
7. Build tasks need root and an Arch host (here: the WSL2 distro `kirios-build`, Arch
   repos only). Never add `[cachyos]` to the builder or the build chroot.
8. Keep `docs/` up to date as you go: what was built, how to rebuild, how to release.
9. **Every feature needs a GUI path** for end users (§1 user experience rules). If
   something would require the terminal, stop and propose a GUI.
10. Anything we build from an AUR recipe is reviewed, checksum-pinned, built from the
    official upstream source in a clean chroot, and listed in docs/PLAN.md §4.

---

## 3. Target repository layout

```
kirios/
├── CLAUDE.md                     # this file
├── iso/kiri-desktop/             # our archiso profile, copied from releng
├── pkgs/                         # PKGBUILDs for our overlay repo [kiri]
│   ├── kiri-meta/                # main meta-package (depends on the groups below)
│   ├── kiri-office/              # office & productivity meta-package
│   ├── kiri-printing/            # printers & scanners meta-package
│   ├── kiri-pacific-defaults/    # locale, timezone, keyboard, fonts, mirrors, data-saving
│   ├── kiri-branding/            # wallpapers, logos, os-release, boot splash, about info
│   ├── kiri-update/              # safe, low-data updater + notifier
│   ├── kiri-welcome/             # first-boot welcome app (optional, later)
│   ├── kiri-desktop-defaults/    # drives, Flatpak, Discover, no-surprise settings
│   ├── kiri-hwdetect/            # graphics driver detection
│   └── aur/                      # upstream programs we build (calamares, printer drivers, nvidia-580xx)
├── repo/                         # build output: signed packages + repo DB (gitignored)
├── scripts/
│   ├── build-packages.sh         # builds pkgs/ into repo/ in a clean chroot
│   ├── build-iso.sh              # wraps iso/buildiso.sh with our profile
│   ├── test-vm.sh                # boots ISO in QEMU (BIOS + UEFI)
│   └── sync-upstream.sh          # diffs our profile against archiso releng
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

1. Read archiso's `releng` profile end-to-end (profiledef, package list, `airootfs/`,
   boot entries) and the upstream Calamares configs. (Done twice: first for CachyOS,
   then for Arch on 2026-12-08; see docs/PLAN.md v2.)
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
   - Here: the WSL2 Arch distro `kirios-build` (Arch repos only). In CI: a privileged
     `archlinux:latest` container.
   - Script it in `scripts/build-iso.sh` so the same command works locally and in CI.
2. Copy archiso's `releng` profile (version pinned) as the starting point.
3. Build the **unmodified** releng ISO and boot it in QEMU (`scripts/test-vm.sh`,
   test both UEFI with OVMF and legacy BIOS).

**Done when:** the stock ISO builds from our scripts and boots to the live desktop.

### Phase 2: The `[kiri]` overlay repository

1. Create a GPG signing key plan (ask me before generating the real key). Use a
   throwaway key for local testing.
2. Write `scripts/build-packages.sh`: builds every `pkgs/*` PKGBUILD in a clean
   chroot (`devtools`/`makechrootpkg`, Arch repos only), signs packages,
   and runs `repo-add --sign` to produce `repo/kiri.db`.
3. Hosting: start with **GitHub Releases** of this repo (free, and pacman can use the
   release download URL as `Server =`). Document how to move to a real mirror later.
4. Create `kiri-keyring` package so installed systems trust our key, and a
   `kiri-mirrorlist` package containing the `[kiri]` server line.
5. `[kiri]` must be listed **after** the Arch repos in `pacman.conf` so it
   can never override an upstream package by accident. Our package names all start
   with `kiri-` (except upstream programs we build in `pkgs/aur/`) to avoid collisions.

**Done when:** a test Arch system can add `[kiri]`, `pacman -Syu kiri-meta` works, and
signature checks pass.

### Phase 3: Meta-packages (the software set)

Create the meta-packages below. **Verify every package name first** and replace any
that have been renamed. Prefer official repo packages; use AUR only where noted.

**`kiri-office`** (office & productivity)
- `libreoffice-fresh` + `libreoffice-fresh-en-gb` (UK/NZ English spelling, closest
  to Cook Islands usage) + `hunspell-en_gb`, `hunspell-en_us`, `hyphen-en`
- OnlyOffice for best Microsoft Office file compatibility comes from **Flathub**
  (`org.onlyoffice.desktopeditors`), offered with its download size; LibreOffice stays the default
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
- Ensure the ISO and installed system include: `linux-lts` (the stable kernel; owner
  requirement), all `linux-firmware*` split
  packages, `sof-firmware`, `alsa-firmware`, `mesa` (includes the VA-API driver), `vulkan-radeon`,
  `vulkan-intel`, `intel-media-driver`, `libva-intel-driver` (older Intel),
  `bluez`, `bluez-utils`, `networkmanager`, `modemmanager`
  (USB/4G dongles are common), `usb_modeswitch`.
- **NVIDIA:** do not hard-code a driver. **`kiri-hwdetect`** chooses per GPU generation:
  `nvidia-open-lts` for Turing and newer, NVIDIA's 580xx legacy branch (built into `[kiri]`)
  for GTX 9xx/10xx, `nouveau` for older cards. Every variant must be in the ISO's driver
  repo (Phase 5), and users re-run detection from a GUI button, never the terminal.

**`kiri-desktop-defaults`** (drives, Flatpak and no surprises; see docs/PLAN.md §5–6)
- Plasma automount on for USB and internal drives, no password prompt for the logged-in user
- System-wide Flatpak override so Flatpak apps see `/media`, `/run/media`, `/mnt`
- Discover Flatpak-only (no PackageKit), Flathub preconfigured, no automatic updates

**`kiri-pacific-defaults`** (regional defaults; see Section 5)

**`kiri-meta`** depends on all of the above + `kiri-branding` + `kiri-update` + `kiri-hwdetect`.

**Done when:** `pacman -S kiri-meta` on a stock Arch Plasma system gives the full kiriOS
experience, apart from the ISO/installer branding.

### Phase 4: Customize the ISO and installer

1. Turn `iso/kiri-desktop/` (from releng) into the kiriOS desktop ISO. Add `[kiri]` to
   its `pacman.conf`, and add Plasma + `kiri-meta` to its package list.
2. Installer: Calamares (built from upstream source into `[kiri]`) with our own
   `kiri-calamares-config`. Defaults:
   - Timezone: **Pacific/Rarotonga**, region Pacific
   - Locale: **en_NZ.UTF-8** (gives NZ dollar formatting and dd/mm/yyyy dates); also
     generate `en_US.UTF-8` (no `mi_NZ` since 2026-12-14: Cook Islands Māori, never NZ Māori)
   - Keyboard: **US layout** default, with the **Māori keyboard (macrons)** (xkb `nz` variant `mao`)
     layout added as a second layout (AltGr+vowel types macrons), switchable from the
     panel
   - Default filesystem: **btrfs with snapshots** (power-cut protection; see Section 5)
   - Make sure our extra packages and `[kiri]` repo are on the target system, and that
     `kiri-hwdetect` installs the right graphics driver during install
   - Offer **"Offline install (recommended)"** as the default choice (Phase 5)
3. Branding: our name, logo, wallpapers, Calamares slideshow, boot menu text,
   `/etc/os-release` (`ID=kirios`, `ID_LIKE=arch`), Plymouth theme. The logo is the
   vaka (docs/branding/). **Do not use the Arch logo or name as our brand** (trademark);
   state "Based on Arch Linux" in the About screen and docs.
4. Live session: auto-login, a desktop icon "Install kiriOS", and Firefox/
   LibreOffice usable in the live session so people can try before installing.

**Done when:** our ISO builds, boots in QEMU, shows our branding, and installs with
the Rarotonga defaults preselected.

### Phase 5: Offline installation (critical for outer islands)

1. Install by copying the live system (Calamares `unpackfs`), so the base needs no network.
2. Carry a small local pacman repo on the ISO for everything chosen at install time:
   all GPU driver variants `kiri-hwdetect` could pick (plus DKMS build dependencies)
   and any optional extras.
3. After install, the target's `pacman.conf` must point at the normal online Arch and
   `[kiri]` repos so updates work once a connection exists.
4. Keep ISO size reasonable: aim for under ~6 GB so it fits on 8 GB USB sticks. If too
   big, list what to trim (e.g. drop extra LibreOffice languages) and ask me.
5. Test by booting the ISO in QEMU **with networking disabled** (`-nic none`) and
   completing a full install for: Intel-only, AMD-only, and NVIDIA-emulation-not-
   possible → document that NVIDIA offline install must be tested on real hardware.

**Done when:** a full install succeeds with no network, and the installed system
boots with working desktop, office, and printing services.

### Phase 6: Low-data, power-safe updates (`kiri-update`)

1. **Power-cut safety:** btrfs + `snapper` + `snap-pac` with automatic pre/post snapshots
   on every pacman transaction, and GRUB + `grub-btrfs` able to boot an older snapshot. Document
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
     west coast) rather than global: a static Pacific-biased Arch mirrorlist, plus a
     "find faster mirror" button (`reflector`, on demand only).
   - Flatpak must not auto-update in the background; Flatpak updates go through the
     same ask-first updater, with sizes shown.
   - Always update the keyrings first and never do partial upgrades; pause and alert
     the maintainers when Arch news says "manual intervention".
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

A small welcome app (a simple Qt/Python app) with big plain buttons:
- "Set up a printer" → opens print-manager (most printers auto-appear already)
- "Connect to the office update cache"
- "Install Zoom / Teams / WhatsApp Desktop / etc." via Flatpak (only on request,
  shows download size)
- "Check my graphics driver" → runs `kiri-hwdetect` and shows result
- "Find faster mirror", "Connect to a shared folder", "Show all Flathub apps" (admin)
- Language: English now; leave strings ready for Cook Islands Māori translation
  later (use gettext). Don't machine-translate; mark it for a native speaker.

### Phase 8: CI/CD and staying in sync with Arch

GitHub Actions workflows:
1. **`packages.yml`:** on push to `pkgs/`, build changed packages in an
   `archlinux` container (Arch repos only), sign with the key from secrets, upload to
   the `[kiri]` release. Also runs weekly to check the upstream programs we build
   (Calamares, printer drivers, nvidia-580xx) for new releases and Qt/KF6 rebuilds.
2. **`iso.yml`:** monthly (and on manual trigger) builds the ISO, generates
   `sha256sum` + GPG signature, uploads as a **draft** release (I publish manually).
   Note: ISO builds need privileged containers/loop devices, and GitHub's free runners
   have limited disk. If it doesn't fit, tell me and propose a self-hosted runner.
3. **`upstream-sync.yml`:** weekly, diffs our profile against the latest archiso
   `releng`, applies what's safe, builds a test ISO, and opens a **pull request** for me to
   review (never auto-merges). Conflicts get listed in the PR description.
4. A smoke test in CI: boot the built ISO in QEMU headless and check it reaches the
   live session (e.g. via serial console / a systemd unit that writes a marker).

### Phase 9: Testing and release

1. `docs/HARDWARE-TESTED.md`: a checklist table to fill in on real machines that are
   common locally. For each: boot live, install offline, graphics driver chosen by
   kiri-hwdetect, Wi-Fi, sound, webcam, suspend/resume, print a test page, scan a page, open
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
| Locale | `en_NZ.UTF-8` (default), plus `en_US.UTF-8` (no `mi_NZ`, owner 2026-12-14) | NZ dollar, NZ date formats, NZ English |
| Keyboard | US + the Māori keyboard (macrons) (xkb `nz` `mao`) as second layout | Typing macrons for Cook Islands Māori names and words |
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
- [ ] Updates come straight from Arch; our `[kiri]` repo adds only our pieces
- [ ] No task needs the terminal; extra apps come from Flathub via Discover
- [ ] Drives auto-mount and Flatpak apps can see them
- [ ] Updates are ask-first, low-data, and survive a power cut (snapshot rollback)
- [ ] Optional LAN update cache for offices/schools
- [ ] CI builds packages and ISOs; weekly upstream-sync PRs
- [ ] Docs: build, release, upstream diff, hardware tested, user guide
