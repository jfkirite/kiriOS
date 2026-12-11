## chwd and GPU drivers: Phase 0 research (as of 2026-12-08)

Sources were cloned or downloaded into the scratchpad:
- chwd at `C:/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/chwd`, HEAD `90ece32` (2026-11-30).
- `CachyOS/cachyos-calamares` branch `cachyos` at `.../scratchpad/cachyos-calamares`, HEAD `2462d7a` (2026-11-24). A sibling agent had already cloned it; I only read it.
- Repo listings, parsed into `.../scratchpad/gpu/all.tsv`.

All file paths below are relative to those clones.

### 0. The packaged chwd is older than chwd HEAD
- `[cachyos]` ships `chwd-1.25.0-1`, built 2026-Oct-23 (1.0 MiB). Its PKGBUILD (CachyOS-PKGBUILDS/chwd) builds `source=git+...#tag=1.25.0`.
- That tag is commit `4c61525` "Bump version" (2026-10-23).
- Three profile changes landed after 1.25.0 and are **not in the shipped package yet**:
  - `b5278a3`: drop the 470xx profile. Authored 2026-01-16, committed 2026-10-25.
  - `6de7e5c`: use prebuilt modules for 580xx (2026-11-22).
  - `90ece32`: VA-API drivers for class 0380 (2026-11-30).
- **The offline cache must cover both behaviours:** chwd 1.25.0 now, and HEAD once 1.26 ships.

### 1. NVIDIA profiles (`profiles/pci/graphic_drivers/profiles.toml`)

**How chwd picks a profile**
- Profiles are sorted by priority, highest first (`src/data.rs:191,493`).
- `driver_conflict_group="nvidia"` resolves multi-GPU systems (`src/data.rs:513-576`).
- A `.prime` sub-profile applies when `chassis_types = "8 9 10 11 31"` (laptops and convertibles).
- `conditional_packages` loops over `/usr/lib/modules/*/pkgbase`. It adds a prebuilt module package for **every installed `linux-cachyos*` kernel**, so both `linux-cachyos` and `linux-cachyos-lts` get one.

**Mapping at HEAD**

| Profile (priority) | GPUs (from `ids/`) | Packages |
|---|---|---|
| `nvidia-open-dkms` (10) / `.prime` (11), lines 19-71 | All NVIDIA (`device_ids="*"`). In practice Turing and newer, because the higher-priority profiles take the older IDs. | `nvidia-utils egl-wayland nvidia-settings opencl-nvidia lib32-opencl-nvidia lib32-nvidia-utils libva-nvidia-driver vulkan-icd-loader lib32-vulkan-icd-loader cachyos-drm-awaiter`<br>+ `${kernel}-nvidia-open` per kernel, falling back to `nvidia-open-dkms` if there is no cachyos kernel<br>+ prime: `nvidia-prime switcheroo-control`<br>Writes `/etc/mkinitcpio.conf.d/10-chwd-kms.conf` (removes the kms hook). Laptops: enables nvidia-powerd except on Turing. |
| `nvidia-dkms-580xx` (12) / `.prime` (13), lines 73-112 | `ids/nvidia-580.ids`, 162 IDs, prefixes 13/14/15/16/17/1b/1c/1d: Maxwell, Pascal, Volta (GTX 9xx/10xx, Titan V) | `nvidia-580xx-utils nvidia-580xx-settings opencl-nvidia-580xx lib32-opencl-nvidia-580xx lib32-nvidia-580xx-utils libva-nvidia-driver vulkan-icd-loader lib32-vulkan-icd-loader cachyos-drm-awaiter`<br>+ HEAD: `${kernel}-nvidia-580xx` per kernel, falling back to `nvidia-580xx-dkms`<br>+ **packaged 1.25.0:** `nvidia-580xx-dkms` + `${kernel}-headers` per kernel, so DKMS is used<br>+ prime: `nvidia-prime switcheroo-control` |
| `nouveau` (18), lines 114-151 | `ids/nouveau.ids`, 717 IDs: Kepler and older. All 117 IDs in `nvidia-470.ids` are a subset; there is no overlap with the 580 list. | `mesa lib32-mesa nouveau-fw opencl-mesa lib32-opencl-mesa cachyos-drm-awaiter`<br>+ Kepler only: `vulkan-nouveau linux-firmware-nvidia`<br>Sets `RUSTICL_ENABLE=nouveau`; NvBoost for Fermi |
| `nvidia-dkms-470xx` (14), **1.25.0 only**, deleted at HEAD | `nvidia-470.ids` (Kepler) | `nvidia-470xx-dkms nvidia-470xx-utils nvidia-470xx-settings opencl-nvidia-470xx lib32-nvidia-470xx-utils lib32-opencl-nvidia-470xx` + vulkan loaders, libva-nvidia-driver, prime extras. **Effectively dead:** nouveau (priority 18) outranks it for every Kepler ID. |

**Restructure history**
- `6e25826` (2025-12-11, PR #203) was the late-2025 restructure. It renamed `[nvidia-dkms]` (closed "latest", `ids/nvidia-latest-closed.ids`, `${kernel}-nvidia` modules) to `[nvidia-dkms-580xx]`, using `nvidia-580xx-*` packages and `nvidia-580.ids`. The open modules became the default for everything else.
- `19bb6b6` (2025-09-04) dropped the 390xx profile.
- `b5278a3` dropped 470xx.
- `6de7e5c` (2026-11-22) switched 580xx to prebuilt `linux-cachyos*-nvidia-580xx` modules.
- `linux-cachyos-nvidia` and `nvidia-dkms` no longer exist in any repo.

**Other profiles**

| Profile (priority) | Packages |
|---|---|
| `intel` (4) | `mesa lib32-mesa vulkan-intel lib32-vulkan-intel gst-plugin-va linux-firmware-intel cachyos-drm-awaiter` + `opencl-mesa lib32-opencl-mesa` if there is no NVIDIA GPU + one of `libva-intel-driver-irql` (88 IDs in `intel-vaapi.ids`) or `intel-media-driver` + one of `intel-media-sdk` (150 IDs in `intel-media-sdk.ids`) or `vpl-gpu-rt`. Upstream's `libva-intel-driver` is **not** used; chwd uses CachyOS's `libva-intel-driver-irql`. |
| `amd` (4) | `mesa lib32-mesa vulkan-radeon lib32-vulkan-radeon xf86-video-amdgpu gst-plugin-va linux-firmware-amdgpu cachyos-drm-awaiter` + `opencl-mesa lib32-opencl-mesa` if there is no NVIDIA GPU |
| `fallback` (3) | `mesa lib32-mesa vulkan-swrast xf86-video-vesa lib32-vulkan-swrast` |
| `virtualbox` (5) | `virtualbox-guest-utils` |
| `vmware` (5) | `open-vm-tools xf86-input-vmmouse vulkan-swrast lib32-vulkan-swrast` |
| `qemu` (5) | `spice-vdagent qemu-guest-agent vulkan-virtio lib32-vulkan-virtio gtkmm3 cachyos-drm-awaiter`; writes the virtio MODULES conf and runs `mkinitcpio -P` |

### 2. Package verification
Each package is listed with the repo it comes from, its version and its compressed size. `[cachyos]` means `x86_64/cachyos`; v3 means `x86_64_v3/cachyos-v3`.

**NVIDIA, current (open) stack**
- `nvidia-utils`: [cachyos], [cachyos-v3] and Arch extra, 620.85.02-1, **337.3 MiB**. It depends on egl-gbm, egl-wayland, egl-wayland2, egl-x11 and libglvnd, all tiny.
- `lib32-nvidia-utils`: [cachyos] and multilib, 620.85.02-1, **117.9 MiB**
- `opencl-nvidia`: [cachyos], 620.85.02-1, 6.9 MiB
- `lib32-opencl-nvidia`: [cachyos], 620.85.02-1, 2.7 MiB
- `nvidia-settings`: [cachyos], 620.85.02-1, 0.8 MiB
- `nvidia-open-dkms`: [cachyos] and extra, 620.85.02-1, 13.4 MiB
- `nvidia-open` (Arch prebuilt for the `linux` kernel): cachyos-extra-v3 and extra, 620.85.02-2, 9.4 MiB. chwd does not use it.
- `egl-wayland`: extra and cachyos-extra-v3, 4:1.1.24-1, 0.04 MiB
- `libva-nvidia-driver`: extra and cachyos-extra-v3, 0.0.18-1, 0.08 MiB
- `vulkan-icd-loader`: extra, 1.4.363.0-1, 0.2 MiB
- `lib32-vulkan-icd-loader`: multilib, 1.4.363.0-1, 0.2 MiB
- `nvidia-prime`: extra, 1.0-6, about 0
- `switcheroo-control`: extra, 3.0-2, about 0
- `cachyos-drm-awaiter`: [cachyos], 16-1, 6.5 KiB

**NVIDIA 580xx stack (CachyOS only; not in Arch)**
- `nvidia-580xx-utils`: [cachyos], 580.196.07-2, **288.2 MiB**
- `lib32-nvidia-580xx-utils`: [cachyos], 580.196.07-1, **52.4 MiB**
- `nvidia-580xx-settings`: [cachyos], 580.196.07-1, 0.8 MiB
- `opencl-nvidia-580xx`: [cachyos], 580.196.07-2, 5.7 MiB
- `lib32-opencl-nvidia-580xx`: [cachyos], 580.196.07-1, 2.6 MiB
- `nvidia-580xx-dkms`: [cachyos], 580.196.07-2, **79.8 MiB**
- There is also an unused `nvidia-580xx-open-dkms` (12.0 MiB).
- The AUR also has 580.196.11-1.
- The 580xx packages exist **only in x86_64 [cachyos]**, not in the v3/v4 repos. That is fine because `[cachyos]` stays in pacman.conf on every CPU level.

**NVIDIA legacy**
- `nvidia-470xx-dkms` (470.256.02-22, 24.5 MiB) and `nvidia-470xx-utils` (161.7 MiB) are in [cachyos]. They are only needed by chwd 1.25.0, and in practice nouveau wins anyway.
- 390xx packages exist in [cachyos] but no chwd profile uses them.

**Nouveau (Kepler and older)**
- `nouveau-fw`: [cachyos] only, 340.108-2, 0.4 MiB
- `vulkan-nouveau`: [cachyos], 26.3.1-5, 2.8 MiB
- `linux-firmware-nvidia`: [cachyos] 20261019 and Arch core 20261124, 99.3 MiB

**Mesa and shared**
- `mesa`: [cachyos] 26.3.1-5 (13.8 MiB), v3 16.7 MiB, Arch 26.3.1-3
- `lib32-mesa`: [cachyos], 14.2 MiB
- `opencl-mesa`: 10.7 MiB
- `lib32-opencl-mesa`: 11.1 MiB
- `lib32-llvm-libs`: multilib, 42.7 MiB. This is a dependency of lib32-mesa.

**Intel**
- `vulkan-intel`: [cachyos], 5.3 MiB
- `lib32-vulkan-intel`: 5.3 MiB
- `gst-plugin-va`: extra, 0.27 MiB
- `linux-firmware-intel`: [cachyos] 137.5 MiB; Arch 145.7 MiB
- `libva-intel-driver-irql`: [cachyos] only, 2.4.5-2, 1.1 MiB
- `intel-media-driver`: extra, 26.3.5-1, 7.8 MiB
- `intel-media-sdk`: Arch extra only, 23.2.2-6, 3.7 MiB
- `vpl-gpu-rt`: extra, 3.9 MiB
- `libva-intel-driver`: extra, 2.4.5-1, 1.1 MiB

**AMD**
- `vulkan-radeon`: [cachyos], 3.6 MiB
- `lib32-vulkan-radeon`: 3.7 MiB
- `xf86-video-amdgpu`: extra, 0.08 MiB
- `linux-firmware-amdgpu`: [cachyos] 26.9 MiB; Arch 28.4 MiB

**Fallback and VMs**
- `vulkan-swrast`: 2.4 MiB; `lib32-vulkan-swrast`: 2.5 MiB
- `xf86-video-vesa`: extra
- `virtualbox-guest-utils`: extra, 7.2.22-2, 0.8 MiB
- `open-vm-tools`: extra, 1.0 MiB
- `xf86-input-vmmouse`: extra
- `spice-vdagent`: extra
- `qemu-guest-agent`: extra, 11.1.4-1, 0.3 MiB
- `vulkan-virtio`: [cachyos], 0.5 MiB; `lib32-vulkan-virtio`: 0.5 MiB
- `gtkmm3`: extra, 1.4 MiB

**Firmware note:** Arch `linux-firmware` is now a meta package. It depends on amd, amdgpu, atheros, broadcom, cirrus, intel, mediatek, nvidia, other, radeon, realtek and ti, so the GPU firmware comes along with it.

**No longer exist:** `nvidia-dkms`, `linux-cachyos-nvidia`, `linux-cachyos-lts-nvidia`.

### 3. How chwd is invoked

**Installer (online flow, the only one upstream launches)**
- `calamares-online.sh` hardcodes `mode="online"`.
- `cachyos-calamares/settings_online.conf` exec order (lines 94-128): `shellprocess@initialize_pacman` → `shellprocess@before-online` → `pacstrap` → … → `chwd` (line 107) → `packages@online` → …
- `shellprocess-before-online.conf` copies `/etc/pacman-more.conf` to the target's `/etc/pacman.conf`. It then runs `/etc/calamares/scripts/detect-architecture` on it, which rewrites the target to v3/v4/znver4 repos. So chwd resolves packages against the **CPU-level-specific** repos.
- `src/modules/chwd/main.py:78` runs `["arch-chroot", root_mount_point, "chwd", "--autoconfigure"]` with no flags. It therefore uses the **target's** `/etc/pacman.conf` and `/var/cache/pacman/pkg`.
- The `pacstrap` module runs `pacstrap_calamares -c` (host cache). Its `basePackages` include `chwd`, `linux-firmware` and `cachyos-*-mirrorlist`.

**Offline flow (upstream, stale)**
- `settings_offline.conf` uses `unpackfs` and has **no chwd step**.
- Its `shellprocess-before.conf` runs `/usr/local/bin/remove-nvidia`, which only removes VM guest tools, then `/usr/local/bin/removeun`.
- `removeun:43` calls `chwd --is_nvidia_card`. That flag was **removed in 2024** (commit `964cd61`, "chwd: Remove is_nvidia_card option"). The check therefore always fails, and `removeun` always removes `linux-cachyos-lts-nvidia-open nvidia-utils egl-wayland` (line 46).
- `profiledef.sh:34` lists `/usr/local/bin/nvidia-module-loader`, but **that file does not exist** in `airootfs/`.
- Conclusion: the upstream offline path is dead code. We should not reuse it.

**Live ISO**
- `packages_desktop.x86_64` preinstalls `chwd`, `linux-cachyos`, `linux-cachyos-lts`, `linux-cachyos-nvidia-open`, `linux-cachyos-lts-nvidia-open`, `nvidia-utils`, `mesa`, VM guest tools, `linux-firmware` and `linux-firmware-marvell`, and `sof-firmware` (lines 31, 88-95, 105, 127…).
- The ISO's pacman.conf has only `[cachyos]` (x86_64 baseline), `[core]`, `[extra]` and `[multilib]`.
- The GRUB fallback and nomodeset entries use `module_blacklist=nvidia,nvidia_modeset,nvidia_uvm,nvidia_drm` (`grub/grub.cfg:94,100`; `efiboot/loader/entries/fallback.conf:5`; `syslinux/archiso_sys-linux.cfg:20`).
- UNVERIFIED: that pre-Turing cards fall back to nouveau in the live session because nvidia-open does not bind to them.

**Network use and flags**
- chwd only shells out to pacman: `scripts/chwd:327` runs `pacman --noconfirm --cachedir <c> -r <root> --config <conf>`.
- On the first install of a run it passes `--sync`, which becomes `pacman --needed -Sy` (`src/main.rs:311-330`; `scripts/chwd:134-141`). There is **no flag to disable the `-Sy`**.
- It works offline if every repo in the pacman.conf it is given is reachable, for example a `file://` repo. If any server is unreachable, `-Sy` fails, chwd exits non-zero, and the Calamares job errors (`main.py:56-57`).
- Available flags (`src/args.rs:65-70`): `--pmcachedir` (default `/var/cache/pacman/pkg`), `--pmconfig` (default `/etc/pacman.conf`), `--pmroot` (default `/`). Also `-a [classid]`, `-i/-r <profile>`, `-f`, `--list`, `--list-all`.
- If the pmconfig has no `[multilib]` section, chwd **removes every `lib32-*` package** from the list (`scripts/chwd:51-60,359-360`).

**Options for offline install**
- (a) Add our own shellprocess (a new file, not an upstream edit). It bind-mounts the ISO's local repo into `${ROOT}`, runs `arch-chroot ${ROOT} chwd -a --pmconfig /etc/kiri-offline.conf`, where that conf lists only the `file://` repo, and swaps the online pacman.conf back in afterwards. Then drop or replace the upstream `chwd` module in our `settings.conf`.
- (b) Temporarily write a `file://`-only `/etc/pacman.conf` into the target before the `chwd` step and restore it after.
- In both cases, the local repo's DB signing needs `SigLevel` set accordingly, or the DB must be signed with our key.

### 4. Kernel packages
Versions are given as [cachyos] x86_64 / v3-v4.

| Package | Version | Size |
|---|---|---|
| `linux-cachyos` | 7.3.7-2 / 7.3.8-1 | 150.7 MiB |
| `linux-cachyos-headers` | | 69.9 MiB |
| `linux-cachyos-nvidia-open` | | 9.0 MiB |
| `linux-cachyos-nvidia-580xx` | | 82.0 MiB |
| `linux-cachyos-zfs` | | 2.0 MiB |
| `linux-cachyos-lts` | 6.18.66-2 / 6.18.67-1 | 161.6 MiB |
| `linux-cachyos-lts-headers` | | 60.0 MiB |
| `linux-cachyos-lts-nvidia-open` | | 9.5 MiB |
| `linux-cachyos-lts-nvidia-580xx` | | 82.3 MiB |
| `linux-cachyos-lts-zfs` | | 2.2 MiB |

The same `-nvidia-open`, `-nvidia-580xx`, `-zfs` and `-r8125` split exists for the bore, eevdf, bmq, deckify, eac and `*-lto` flavours.

**Version skew:** x86_64 [cachyos] is at 7.3.7-2 and v3/v4 are at 7.3.8-1 on the same day. Module packages are pinned to the exact kernel build, so the offline repo must hold a **matching kernel and module set for each CPU-level repo it serves**. Snapshot all of them at the same time.

**Does 580xx need DKMS?**
- At HEAD: no. It uses prebuilt `${kernel}-nvidia-580xx` for both cachyos kernels, and only falls back to `nvidia-580xx-dkms` when no cachyos kernel is installed.
- With the **shipped chwd 1.25.0: yes.** It installs `nvidia-580xx-dkms` plus `linux-cachyos-headers` and `linux-cachyos-lts-headers`, about 210 MiB together, and DKMS needs gcc and make, which come from `base-devel` in pacstrap.
- Until chwd 1.26 or later ships, the offline cache must carry the headers and the dkms package.

### 5. ISO-size implications
Compressed sizes from the x86_64 [cachyos] listing. Add roughly the same again for each extra CPU-level variant cached.

| Group | Contents | Total |
|---|---|---|
| Open-module stack (Turing+) | nvidia-utils 337.3, lib32-nvidia-utils 117.9, opencl 6.9, lib32-opencl 2.7, settings 0.8, small items 0.5, two `-nvidia-open` modules 18.5 | **about 485 MiB** (about 499 with `nvidia-open-dkms` as a fallback). Mostly already on the ISO as the live packages. |
| 580xx stack (Maxwell/Pascal/Volta), HEAD behaviour | utils 288.2, lib32 52.4, opencl 5.7, lib32-opencl 2.6, settings 0.8, two prebuilt modules 164.3 | **about 514 MiB** |
| 580xx extra for chwd 1.25.0 | nvidia-580xx-dkms 79.8, two header packages 129.9 | **about 210 MiB more**, about 724 MiB for both behaviours |
| 470xx (only if covering 1.25.0 edge cases) | dkms 24.5, utils 161.7, plus lib32 23.8 and 16.6 | **about 227 MiB**. Recommend skipping: nouveau wins for Kepler. |
| Nouveau / Kepler | nouveau-fw 0.4, vulkan-nouveau 2.8; linux-firmware-nvidia 99.3 is already pulled in by `linux-firmware` | small |
| Intel extras | vulkan-intel and lib32 10.6, media driver, libva-irql, media-sdk, vpl about 16.5, gst-plugin-va | **about 27 MiB** (firmware already on the ISO) |
| AMD extras | vulkan-radeon and lib32 7.3, xf86-video-amdgpu | **about 7.4 MiB** |
| Mesa, OpenCL and lib32 base | lib32-mesa 14.2, opencl-mesa 10.7, lib32-opencl-mesa 11.1, lib32-llvm-libs 42.7, other lib32 dependencies | **about 85 MiB** |

**Total:** the GPU driver union beyond the live ISO, for the x86_64 baseline only, comes to **about 0.65 to 0.9 GB**. The NVIDIA userspace is the bulk of it: nvidia-utils plus 580xx-utils is about 626 MiB.

**Possible savings**
- Leaving `[multilib]` out of the target pacman.conf while chwd runs drops every lib32 package: about 118+52+3+3+14+11+43, roughly **245 MiB saved**.
- The cost is no 32-bit GL or Vulkan (Steam and Wine) until the user enables multilib and re-runs `chwd -f -a`.

**Caching v3 variants doubles the open stack and Mesa.** The 580xx packages exist only in [cachyos], so they are not duplicated.