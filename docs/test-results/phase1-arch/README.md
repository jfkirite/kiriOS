# Phase 1 result on Arch: the unmodified archiso releng ISO (2026-12-08)

| Item | Result |
|---|---|
| Builder | WSL2 `kirios-build`, **Arch repos only**: `[cachyos]` removed, every CachyOS-built package swapped back to Arch's build (`pacman -Syuu`), `cachyos-keyring` and the CachyOS key removed, stock `pacman.conf` and `makepkg.conf.d/fortran.conf` restored, `pacman -Qm` empty |
| Profile | `/usr/share/archiso/configs/releng` from `extra/archiso 92-1` (pinned in `iso-upstream.conf`), unmodified |
| Command | `./scripts/build-iso.sh --stock` (copies the profile to `~/kirios-work/stage`, checks its pacman.conf is Arch-only, runs `mkarchiso`). Built twice: before and after the review fixes; both booted |
| Output | `out/stock/archlinux-2026.12.08-x86_64.iso`, 1,333,084,160 bytes (1.2 GB), SHA-256 `1eac4c4975e428d08e35b96c67a10a752771960a810568ae9d60b5e8320150b0` (final build, after the script review fixes) |
| Build log | `build-iso.log` |
| UEFI boot (OVMF, KVM) | **Pass**: GRUB menu at 15 s (`uefi-15s.png`), root auto-login on the live console at 75 s (`uefi-75s.png`) |
| BIOS boot (SeaBIOS, KVM) | **Pass**: syslinux menu at 15 s (`bios-15s.png`), root auto-login on the live console at 75 s (`bios-75s.png`) |

Releng is a text-console installer with no desktop, so the live console is the expected end
state. The stock ISO boots Arch's regular `linux` kernel (7.3.7); kiriOS switches to
`linux-lts` and adds the Plasma desktop in Phase 4. The menus still show Arch's name and
logo because this is Arch's own unmodified profile: our branding replaces them in Phase 4.
