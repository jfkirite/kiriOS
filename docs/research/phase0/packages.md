## kiriOS Phase 0: package-name verification (checked 2026-12-08)

**How this was checked**
- Arch: `https://archlinux.org/packages/search/json/?name=<pkg>`. Raw output is in `C:/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/pkgcheck/arch.txt`.
- CachyOS: I parsed the file names in the mirror directory listings at `https://mirror.cachyos.org/repo/{x86_64/cachyos, x86_64/cachyos-iso, x86_64_v3/cachyos-v3, cachyos-core-v3, cachyos-extra-v3, cachyos-community-v3, x86_64_v4/cachyos-znver4, cachyos-core-znver4, cachyos-extra-znver4}/`. The parsed list (16,939 package files) is in `.../scratchpad/pkgcheck/cachy_files.txt`. The parser script is `.../scratchpad/parse_cachy.py`.
- AUR: `https://aur.archlinux.org/rpc/v5/info`. Output is in `.../scratchpad/pkgcheck/aur.json`. PKGBUILDs are in `.../scratchpad/pkgcheck/pkgb/`.
- Repo names: x86_64 repos live under `/repo/x86_64/`. Under `/repo/x86_64_v3/` there are also `cachyos-community-v3`, `cachyos-plasma-bleeding-v3`, `cachyos-testing-v3`, `cachyos-testing-llvm-v3` and `cachyos-toolchain-v3`. The znver4 repos are under `/repo/x86_64_v4/`: `cachyos-znver4`, `cachyos-core-znver4` and `cachyos-extra-znver4`. `/repo/znver4/` is empty.
- In the "cachyos" column, `cy` means the x86_64 `[cachyos]` repo, `v3` means `[cachyos-v3]`, `ev3` means `[cachyos-extra-v3]` and `z4` means the znver4 repos. A trailing `.1` on a version is CachyOS's rebuild pkgrel.

### Office
| name | status | repo | version | notes / replacement |
|---|---|---|---|---|
| libreoffice-fresh | arch-repo | extra (+ev3/z4) | 26.8.3-1 | |
| libreoffice-fresh-en-gb | arch-repo | extra | 26.8.3-1 | split from pkgbase `libreoffice-fresh-i18n`. There is no `libreoffice-fresh-mi`. |
| hunspell-en_gb | arch-repo | extra | 2026.02.25-1 | pkgbase `hunspell-en`. Arch also has `hunspell-en_au`, `hunspell-en_ca` and `hunspell-en_us`. **There is no en_NZ hunspell package in Arch or the AUR.** |
| hunspell-en_us | arch-repo | extra | 2026.02.25-1 | |
| hyphen-en | arch-repo | extra (+ev3/z4) | 2.8.10-1 | |
| onlyoffice-bin | **cachyos** + aur | cy | 10.0.0-1 | **Already pre-built in `[cachyos]`**, so kiri should not rebuild it (rebuilding would also break rule 2). AUR: 305 votes, popularity 2.94, modified 2026-10-13, not out of date, AGPL-3.0-only. The PKGBUILD repackages the upstream GitHub `.deb`. |
| thunderbird | arch-repo | extra (+ev3/z4) | 161.0-1 | |
| firefox | arch-repo | extra (+ev3) | 161.0.1-1 | extra-testing has 162.0-1. Already in upstream `archiso/packages_desktop.x86_64:54`. Related: `cachyos-firefox-settings` 20251204-1 is in cy. |
| okular | arch-repo | extra (+ev3/z4) | 26.08.3-1 | |
| pdfarranger | arch-repo | extra | 1.14.0-1 | |
| gwenview | arch-repo | extra | 26.08.3-1 | |
| spectacle | arch-repo | extra | 6.8.4-1 (ev3 1:6.8.4) | already upstream, line 170 |
| ark | arch-repo | extra | 26.08.3-1 | |
| unzip | arch-repo | extra | 6.0-23 | |
| p7zip | **missing** | – | – | **Replaced by `7zip`**, which provides, replaces and conflicts with `p7zip`. Use `7zip`. |
| 7zip | arch-repo | extra | 26.06-1 | |
| unrar | arch-repo | extra | 7.3.2-1 (epoch 1 on ev3) | non-free licence, but it is in Arch extra |
| kcalc | arch-repo | extra | 26.08.3-1 | already upstream, line 75 |
| kate | arch-repo | extra | 26.08.3-1 | already upstream, line 74 |
| gimp | arch-repo | extra | 3.2.8-2 | |
| vlc | arch-repo | extra | 3.0.24-5 | |
| vlc-plugins-all | arch-repo | extra | 3.0.24-5 | pkgbase `vlc` |
| mpv | arch-repo | extra | 0.42.0-3 | |
| ffmpeg | arch-repo | extra | 9.1-2 (epoch 2) | |
| gst-plugins-base/-good/-bad/-ugly, gst-libav | arch-repo | extra (+ev3 only) | 1.28.9-3 | pkgbase `gstreamer` |
| noto-fonts, noto-fonts-extra | arch-repo | extra | 2026.12.01-1 | noto-fonts already upstream, line 122 |
| noto-fonts-emoji | arch-repo | extra | 20260924-1 | |
| noto-fonts-cjk | arch-repo | extra | 20240730-1 | already upstream, line 123 |
| ttf-liberation | arch-repo | extra | 2.1.5-2 | already upstream, line 182 |
| ttf-carlito | arch-repo | extra | 20230509-2 | |
| ttf-caladea | arch-repo | extra | 20200113-4 | |
| firefox-ublock-origin | arch-repo | extra | 1.77.4-1 | pkgbase `ublock-origin` |
| flatpak | arch-repo | extra | 1.18.6-1 | |

### Printing
| name | status | repo | version | notes / replacement |
|---|---|---|---|---|
| cups | arch-repo | extra | 2.4.20-2 | 2.4.21-1 is in extra-testing. Not rebuilt in ev3. The library is split out as `libcups` 2.4.20-2. |
| cups-pdf | arch-repo | extra | 3.0.3-1 | |
| cups-filters | arch-repo | extra | 2.0.1-3 | depends on `libcupsfilters` and `libppd` |
| libcups-filters | **missing** | – | – | **The correct name is `libcupsfilters`** (extra, 2.2.1.r108.g3bf18925-1). Also add `libppd` (extra, 2.1.1-2). |
| cups-browsed | arch-repo | extra | 2.1.1-1 | |
| ghostscript | arch-repo | extra | 10.08.0-1 | |
| ipp-usb | arch-repo | extra | 0.9.34-2 | |
| avahi | arch-repo | extra | 0.9rc5-2 (epoch 1) | already upstream, line 6 |
| nss-mdns | arch-repo | extra | 0.15.1-3 | already upstream, line 124 |
| gutenprint | arch-repo | extra | 5.3.5-1 | |
| foomatic-db, foomatic-db-nonfree, foomatic-db-ppds, foomatic-db-nonfree-ppds | arch-repo | extra | 20260904-1 | pkgbase `foomatic-db` |
| foomatic-db-engine | arch-repo | extra | 20200131-2 (epoch 5 on ev3) | |
| hplip | arch-repo | extra | 3.26.6-2 | 3.26.10-2 is in extra-testing |
| splix | **aur** | AUR | 2.0.2-4 | No longer in Arch repos. 20 votes, popularity 1.31, modified 2026-10-16, GPL-2.0-only, built from OpenPrinting source. Redistributable. |
| epson-inkjet-printer-escpr | **aur** | AUR | 1.8.10-1 | No longer in Arch repos. 104 votes, modified 2026-10-28, GPL-2.0-or-later, built from Epson's src.rpm. Redistributable. |
| epson-inkjet-printer-escpr2 | **aur** | AUR | 1.2.44-1 | 58 votes, modified 2026-10-24. Licence field: `LGPL-2.1-only` + `LicenseRef-EPSON-EULA`. Whether the EULA allows redistribution is **UNVERIFIED**; the licence text was not read. |
| brlaser | **aur** | AUR | 6.2.8-1 | No longer in Arch repos. 33 votes, modified 2025-11-06, GPL-2.0-or-later, source is the Owl-Maintain fork on GitHub. Redistributable. |
| sane | arch-repo | extra | 1.4.0-4 | |
| sane-airscan | arch-repo | extra | 0.99.38-1 | |
| simple-scan | arch-repo | extra | 50.0-1 | |
| skanpage | arch-repo | extra | 26.08.3-1 | |
| print-manager | arch-repo | extra | 6.8.4-1 | |
| system-config-printer | arch-repo | extra | 1.5.18-7 | |

### Drivers / base
| name | status | repo | version | notes |
|---|---|---|---|---|
| linux-cachyos | cachyos | v3/z4 7.3.8-1; cy 7.3.7-2 | | already upstream, line 88. Prebuilt module variants exist: `linux-cachyos-nvidia-open`, `-nvidia-580xx`, `-zfs` and `-r8125`. Upstream lines 90-93 also list `linux-cachyos-nvidia-open`, `linux-cachyos-lts-nvidia-open`, `linux-cachyos-zfs` and `linux-cachyos-lts-zfs`. |
| linux-cachyos-lts | cachyos | v3/z4 6.18.67-1; cy 6.18.66-2 | | already upstream, line 89. Variants: `-lts-nvidia-open`, `-lts-nvidia-580xx`, `-lts-zfs`, `-lts-r8125`. |
| linux-cachyos-headers | cachyos | 7.3.8-1 / cy 7.3.7-2 | | |
| linux-cachyos-lts-headers | cachyos | 6.18.67-1 / cy 6.18.66-2 | | |
| linux-firmware | arch-repo (core) + cachyos | core 20261124-1 (epoch 0); cy **1:20261019-1** | | **Version conflict:** CachyOS's copy carries epoch 1, so it outranks Arch's newer 20261124 build. Installed systems will get CachyOS's firmware. Upstream lists only `linux-firmware` and `linux-firmware-marvell` (lines 94-95). |
| linux-firmware-* (all split packages, in both core and cy) | arch-repo/cachyos | same as linux-firmware | | amd, amdgpu, atheros, broadcom, cirrus, intel, liquidio, marvell, mediatek, mellanox, nfp, nvidia, other, qcom, qlogic, radeon, realtek, ti, whence (19 split packages) |
| sof-firmware | arch-repo | extra | 2026.09.2-1 | pkgbase `sof-bin`. Already upstream, line 169. |
| alsa-firmware | arch-repo | extra | 1.2.4-4 | |
| mesa | arch-repo + cachyos | extra 26.3.1-3 (epoch 1); cy/v3/z4 3:26.3.1-5 | | CachyOS overrides Arch here (epoch 3). Already upstream, line 105. |
| vulkan-radeon, vulkan-intel | arch-repo + cachyos | extra 26.3.1-3; cy 3:26.3.1-5 | | pkgbase `mesa` |
| intel-media-driver | arch-repo | extra | 26.3.5-1 | |
| libva-intel-driver | arch-repo | extra | 2.4.5-1 | |
| libva-mesa-driver | **missing** | – | – | **Merged into `mesa`**, which provides `libva-mesa-driver=1:26.3.1-3` and replaces `libva-mesa-driver<1:24.2.7-1`. Drop the name and rely on `mesa`. |
| bluez, bluez-utils | arch-repo | extra | 5.88-1 | |
| networkmanager | arch-repo | extra | 1.58.1-3 | not rebuilt by CachyOS. Already upstream, line 118. |
| modemmanager | arch-repo | extra | 1.24.2-2 | already upstream, line 111 |
| usb_modeswitch | arch-repo | extra | 2.6.3.20261111-1 | already upstream, line 185 |
| chwd | cachyos | cy | 1.25.0-1 | already upstream, line 31 |

**NVIDIA packages chwd could select (all present in CachyOS repos, to be cached offline)**
- Current open driver:
  - `nvidia-utils`, `opencl-nvidia`, `lib32-nvidia-utils`, `lib32-opencl-nvidia`, `nvidia-settings`, `nvidia-open-dkms`: 620.85.02-1 (cy/v3/z4)
  - `nvidia-open` and `nvidia-open-lts`: 620.85.02-2.1 (ev3/z4)
  - `libva-nvidia-driver`: 0.0.18-1.1
- 580xx legacy branch (Pascal and older): `nvidia-580xx-dkms`, `nvidia-580xx-open-dkms`, `nvidia-580xx-utils`, `opencl-nvidia-580xx` (580.196.07-2), plus `lib32-nvidia-580xx-utils`, `lib32-opencl-nvidia-580xx` and `nvidia-580xx-settings` (580.196.07-1).
- 470xx branch: `nvidia-470xx-dkms`, `-utils`, `-settings` and `lib32-` packages, 470.256.02.
- 390xx branch: same set of packages, 390.157.
- Vulkan beta: `nvidia-vulkan-open-dkms` and `nvidia-vulkan-utils`, 621.73.03-1.
- Upstream's package list contains only `nvidia-utils` (line 127) and the prebuilt `-nvidia-open` kernel modules.
- Which of these chwd actually picks per GPU is **UNVERIFIED** here; it needs the chwd profiles read.

### Updates / snapshots / misc
| name | status | repo | version | notes |
|---|---|---|---|---|
| snapper | arch-repo | extra | 0.13.2-2 | |
| snap-pac | arch-repo | extra | 3.0.1-3 | |
| btrfs-assistant | arch-repo | extra (+ev3) | 3.1.0-1 | |
| grub-btrfs | arch-repo | extra | 4.14-1 | CachyOS also ships `grub-btrfs-support` 1.0.0-2 (cy) |
| limine | arch-repo + cachyos | extra / cy | 12.11.3-1 | |
| limine-snapper-sync | cachyos | cy | 1.33.1-1 | |
| limine-mkinitcpio-hook | cachyos | cy | 1.41.0-1 | there is also `limine-entry-tool` 1.41.0-1 |
| cachyos-snapper-support | cachyos | cy | 1.0.2-2 | |
| cachyos-rate-mirrors | cachyos | cy | 27-1 | already upstream, line 27. Related: `cachyos-mirrorlist`, `cachyos-v3-mirrorlist`, `cachyos-v4-mirrorlist` (27-1). |
| rate-mirrors | arch-repo + cachyos | extra 0.33.0-2; cy 0.35.0-1 | | CachyOS's build is newer |
| reflector | arch-repo | extra | 2023-5 | |
| pacman-contrib (paccache) | arch-repo | extra | 1.13.1-1 | |
| pacoloco | arch-repo | extra (+ev3/z4) | 1.9-1 | In the official repos, so it is the preferred LAN cache. `pacoloco-git` in the AUR is stale (2022). |
| flexo | aur | AUR | 1.6.14-1 | 14 votes, popularity 0.00, modified 2026-11-29, MIT |
| flexo-git | aur | AUR | 1.6.14.r0.ge51893d-1 | 9 votes, modified 2026-11-14, MIT |
| devtools | arch-repo | extra | 1.5.3-1 | There is no CachyOS-specific devtools package in the CachyOS repos or the AUR (`devtools-cachyos` not found). Chroots will need a CachyOS `pacman.conf`. |
| archiso | arch-repo | extra | 92-1 | Upstream uses `/usr/bin/mkarchiso` from this package and patches it with sed (`iso/util-iso.sh:116-121`, `ci.build.sh:6`). |
| cachyos-hello | cachyos | cy | 0.28.2-1 | already upstream, line 22 |
| cachyos-calamares | cachyos | cy | 3.4.2-10 | already upstream, line 18. Variants: `cachyos-calamares-next` 3.4.2-13, `-staging` 3.4.2-6, `-deckify`, and several `cachyos-calamares-qt6-*` (grub/limine/refind/systemd/ai). Also `cachyos-cli-installer-new` 0.13.1-1 (upstream line 19). |
| cachyos-installer-libs | cachyos | cy | 0.13.1-1 | `-git` 0.12.4.r156 also exists |
| plymouth | arch-repo + cachyos | extra 26.134.222-3; cy 26.134.222-6 | | CachyOS overrides Arch |
| cachyos-plymouth-theme | cachyos | cy | 1-2 | also `cachyos-plymouth-bootanimation` 2-4 |
| cachyos-wallpapers | cachyos | cy | r23.964263e-1 | |
| cachyos-kde-settings | cachyos | cy | 4.9-8 | already upstream, line 24 |
| cachyos-settings | cachyos | cy | 1:1.4.9-1 | already upstream, line 28 |
| systemd-timesyncd | **missing (not a package)** | core | systemd 262.2-1 | **Part of `systemd`.** Its file list includes `usr/lib/systemd/system/systemd-timesyncd.service` and `etc/systemd/timesyncd.conf`. Enable the unit; do not depend on a package of that name. |
| hunspell-mi | **missing** | – | – | No Māori hunspell dictionary in Arch, CachyOS or the AUR (the AUR search for "maori" found only `mbrola-voices-nz1`). Arch's hunspell set is listed in the gaps section. A Māori/Cook Islands Māori dictionary would need a new kiri package from an upstream source; **source and licence UNVERIFIED**. |

Other CachyOS packages that may be useful: `cachyos-kernel-manager` 1.19.0-1, `cachyos-packageinstaller` 2.0.2-1, `octopi` 0.19.0-2, `cachyos-recovery` 2026.11.29-1, `cachyos-hooks` 2026.10.23-1, `cachyos-keyring` 20240331-1, `ventoy-bin` 1.1.19-1, `paru` 2.2.1-1.

### Vendor printer drivers (AUR) and whether they can be redistributed
The licence fields below are from the AUR RPC and the PKGBUILDs. I did not download or read the vendor EULA texts, so **every "redistribution OK?" verdict for a proprietary package is UNVERIFIED**. The safe default is "not permitted, document a manual step".

| Brand | AUR package | Version | Votes | Licence field | Source | Can kiri pre-build it? |
|---|---|---|---|---|---|---|
| Canon inkjet (PIXMA) | `cnijfilter2` | 6.81-1 (mod 2025-10-01) | 58 | `GPL`, `custom:canon` | Canon source tarball (gdlp01.c-wss.com) | **UNVERIFIED.** Compiled from source, but it installs `LICENSE-cnijfilter-*EN.txt` (PKGBUILD:123), which may contain proprietary parts. Many printers work driverless (IPP Everywhere / AirPrint) anyway. |
| Canon scanner | `scangearmp2` | 4.80-1 | 22 | `custom:canon`, `GPL` | Canon | UNVERIFIED. `sane-airscan` and `sane` pixma cover many models. |
| Canon laser (imageCLASS / i-SENSYS UFR II) | `cnrdrvcups-lb` (also `cnrdrvcups-lb-bin` 6.40.05-1) | 1:6.40.1.05-2 (mod 2026-10-12) | 39 | `GPL-2.0-only`, `LicenseRef-custom`, `MIT` | Canon `linux-UFRII-drv-v640` tarball | UNVERIFIED. Installs `LICENSE.canon.txt` (PKGBUILD:217,223). |
| Canon old CAPT laser | `capt-src` | 2.71-7 | 80 | `custom` | Canon | UNVERIFIED; LICENSE-EN.txt is at PKGBUILD:234 |
| Canon imageRUNNER | `canon-cque` | 4.0.12-1 (mod 2025-01) | 11 | `custom`, `GPL` | Canon | UNVERIFIED |
| Brother laser (mono) | free `brlaser` (AUR) | 6.2.8-1 | 33 | GPL-2.0-or-later | GitHub | **Yes** |
| Brother per-model | `brother-mfc-l2710dw` 4.0.0-3 (`LicenseRef-Brother-EULA`, i386 rpm), `brother-hll2350dw` 4.0.0-2 (custom, 2020), `brother-dcp-l2550dw` 4.0.0-2 (EULA, 2021); 43 `brother-mfc-l*` packages in total | | 5–22 | Brother EULA | Brother binary rpm | **Probably not / UNVERIFIED.** These are binary blobs under an EULA, one package per model; document as a manual step. |
| Brother common | `brother-cups-wrapper-common` 1.0.0-3 (2021, Ubuntu multiverse .deb) | | 54 | `GPL`, `custom:brother commercial license` | | UNVERIFIED |
| Brother scanner | `brscan4` 0.4.11_1-5 (180 votes), `brscan5` 1.7.0_0-1 (36 votes) | | | `custom:brother`, `GPL` | Brother binary rpm | UNVERIFIED (binary) |
| Epson inkjet | `epson-inkjet-printer-escpr` | 1.8.10-1 | 104 | GPL-2.0-or-later | | **Yes** |
| Epson inkjet (newer) | `epson-inkjet-printer-escpr2` | 1.2.44-1 | 58 | LGPL-2.1-only + `LicenseRef-EPSON-EULA` | | UNVERIFIED |
| Epson scanner | `epsonscan2` 6.7.93.0-1 (flagged out of date 2026-12-07; GPL-3.0-or-later + `LicenseRef-EULA`), `imagescan` 3.65.0-21 (GPL-3.0-or-later, 4 votes) | | | | | `imagescan` yes; `epsonscan2` UNVERIFIED (its non-free plugin is proprietary) |
| Epson utility | `epson-printer-utility` 1.2.2-1 (flagged out of date 2026-08-19) | | 20 | `custom:Epson License Agreement`, `LGPL` | | UNVERIFIED |
| HP | `hplip` (Arch extra) covers most models; `hplip-plugin` 3.26.6-1 (409 votes) | | | `LicenseRef-HPLIP-LICENSE`; the PKGBUILD sets `eula = 1` | HP `.run` binary | **No / UNVERIFIED.** It is a binary plugin that needs EULA acceptance. Use `hp-plugin` or the AUR at runtime instead. |
| HP/Minolta/Oki ZjStream | `foo2zjs-nightly` | 20201127-1 (mod 2024-11) | 56 | `GPL`, `custom` | | UNVERIFIED (ICM colour profiles are downloaded from vendors). Note foomatic-db also covers some models. |
| Kyocera | `kyocera-cups` 10.1.0.20260709-1 (26 votes, modified 2026-11-15, `custom`). Others: `kyocera_universal` 10.1.20240521-1, `kyocera-print-driver` 1.1203-2 (`custom:proprietary`, 2022), `kyocera-sane` 2.2.1511-2, and per-model packages. **`kyodialog` does not exist in the AUR.** | | | custom | Kyocera tarball | UNVERIFIED. The package installs `LICENSES.txt` (PKGBUILD:119-120,209-210). |
| Ricoh | No vendor Linux driver package. Coverage is through foomatic-db / foomatic-db-nonfree-ppds (PostScript/PCL PPDs, Arch extra) plus AUR `openprinting-ppds-postscript-ricoh` 20161206-1 (13 votes), `openprinting-ppds-pxlmono-ricoh`, `-pxlcolor-ricoh`, `ricoh-sp150-ppd` and `ricoh-sp150su-sane`. **No `ricoh-*` general package exists.** | | | | | The PPDs are generally redistributable (UNVERIFIED). Most Ricoh MFPs accept PostScript or IPP Everywhere. |
| Samsung (now HP) | `samsung-unified-driver` / `-printer` 1.00.39-11 (225 votes, `custom:samsung` EULA) | | | | | Not redistributable (EULA, UNVERIFIED). Use `splix` (GPL) instead. |

### Gaps and corrections for the plan
1. Rename these:
   - `p7zip` → `7zip`
   - `libcups-filters` → `libcupsfilters` (and add `libppd`)
   - `libva-mesa-driver` → provided by `mesa`
   - `systemd-timesyncd` → part of `systemd`
2. `splix`, `brlaser`, `epson-inkjet-printer-escpr` and `epson-inkjet-printer-escpr2` are **AUR-only now**. The first three are free software and can be pre-built into `[kiri]` under kiri's rules, since they are not upstream repo packages. escpr2 needs its EULA reviewed first.
3. `onlyoffice-bin` is **already in `[cachyos]`** (10.0.0-1). Kiri should use it, not rebuild it.
4. `hunspell-mi` does not exist in any repo, and Arch has no en_NZ dictionary. Arch's full hunspell set: de, el, en_au, en_ca, en_gb, en_us, es_*, fr-*, he, hu, it, nl, pl, ro, ru. Use en_GB.
5. CachyOS repos override several Arch packages with a higher epoch: `linux-firmware` (CachyOS 1:20261019 vs Arch 20261124), `mesa`, `vulkan-*`, `plymouth` and `rate-mirrors`. Offline cache builds must therefore resolve against the same repo order the installed system will use.
6. Several CachyOS packages exist only in the x86_64 `[cachyos]` repo, not in v3: `chwd`, `cachyos-*`, `limine*`, `onlyoffice-bin` and all legacy NVIDIA branches. Kernels and mesa exist in x86_64, v3 and znver4; on the x86_64 mirror the kernel is one revision older (7.3.7-2 vs 7.3.8-1).