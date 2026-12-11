# Phase 1 result: stock upstream ISO (2026-12-08)

> **Superseded 2026-12-08:** these results are from the CachyOS base. kiriOS is now based on
> plain Arch Linux; the current results are in `../phase1-arch/`. Kept for the record.

| Item | Result |
|---|---|
| Upstream source | CachyOS-Live-ISO @ 03b8f5e (pinned in `iso-upstream.conf`), SHA-256 matched |
| Build host | WSL2 distro `kirios-build` (Arch), Windows 11, i5-12400, 11 GB RAM given to WSL |
| Command | `./scripts/build-iso.sh --stock` |
| Build time | 12.3 minutes (upstream `run_build`) |
| Output | `out/stock/cachyos-desktop-linux-261208.iso`, 3,243,278,336 bytes (3.1 GB) |
| ISO SHA-256 | `ae04883aedb2b443c45e1b959719394d227ad7cc80948a907c3b8f90eac23bc2` (matches upstream's `.sha256`) |
| UEFI boot (OVMF, q35, KVM) | **Pass**: live KDE desktop + CachyOS Hello at 200 s (`stock-uefi-live-desktop.png`) |
| Legacy BIOS boot (SeaBIOS, q35, KVM) | **Pass**: syslinux menu, then live KDE desktop at 200 s (`stock-bios-boot-menu.png`, `stock-bios-live-desktop.png`) |
| Test command | `./scripts/smoke-vm.sh <iso> --uefi` / `--bios` (headless, screenshots via QEMU monitor) |

Notes
- Upstream `buildiso.sh` prints `==> ERROR: An unknown error has occurred. Exiting...`
  at the very end even on success: its `EXIT` trap fires on every exit. The exit code is 0
  and the ISO and checksums are complete. Harmless; not ours to change.
- Not tested in Phase 1: installing to disk (Phase 4/5), real hardware.
