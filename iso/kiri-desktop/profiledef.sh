#!/usr/bin/env bash
# shellcheck disable=SC2034
#
# kiriOS live/installer ISO. Based on archiso 92-1 configs/releng/profiledef.sh;
# every change from releng is listed in docs/UPSTREAM-DIFF.md.

iso_name="kirios"
iso_label="KIRIOS_$(date --date="@${SOURCE_DATE_EPOCH:-$(date +%s)}" +%Y%m)"
iso_publisher="kiriOS project"
iso_application="kiriOS Live/Installer"
iso_version="$(date --date="@${SOURCE_DATE_EPOCH:-$(date +%s)}" +%Y.%m.%d)"
# Folder on the ISO (/run/archiso/bootmnt/kirios/x86_64/airootfs.sfs at
# runtime). Calamares' unpackfs copies the mounted image at
# /run/archiso/airootfs, which does not depend on this name, but the Phase 5
# offline driver repo (file:///run/archiso/bootmnt/kirios/...) will.
install_dir="kirios"
# GRUB instead of releng's systemd-boot for UEFI: GRUB's loopback.cfg lets the
# ISO boot from multi-ISO USB sticks, and installed systems use GRUB too.
bootmodes=('bios.syslinux'
           'uefi.grub')
pacman_conf="pacman.conf"
airootfs_image_type="squashfs"
# Release builds: xz, as releng (smallest ISO; the USB stick and the download
# are what cost Pacific users). Test builds: set KIRI_ISO_FAST=1 for zstd
# level 19, which builds and boots faster but gives a somewhat bigger image.
# mkarchiso sources this file as root, so the variable must survive sudo:
#   sudo --preserve-env=SOURCE_DATE_EPOCH,KIRI_ISO_FAST mkarchiso ...
# (scripts/build-iso.sh does this; see docs/BUILD.md).
if [[ "${KIRI_ISO_FAST:-0}" == 1 ]]; then
    airootfs_image_tool_options=('-comp' 'zstd' '-Xcompression-level' '19' '-b' '1M')
else
    airootfs_image_tool_options=('-comp' 'xz' '-Xbcj' 'x86' '-b' '1M' '-Xdict-size' '1M')
fi
bootstrap_tarball_compression=('zstd' '-c' '-T0' '--auto-threads=logical' '--long' '-19')
# copytoram=n: never copy the whole image into RAM, even on PCs with plenty of
# it. The boot medium stays mounted, so the Phase 5 driver repo on it stays
# reachable, and the installer's file copy does not compete for memory.
# cow_spacesize=50%: the live session's writable layer is RAM (tmpfs), and
# there is no swap. Releng's 256M fills up quickly with Plasma, a browser cache
# or a test Flatpak; a fixed 2G would be more than all the RAM of a 2 GB PC
# (the installer's minimum) and could get the installer killed for lack of
# memory. Half of the RAM scales with the PC (1 GB on 2 GB, 4 GB on 8 GB) and
# is a ceiling, not a reservation. tmpfs accepts the "%" form; it works only
# because airootfs_image_type is "squashfs" (overlayfs): the ext4/erofs image
# types 'truncate' a file to this size, which does not understand "%".
# plymouth.splash=kirios: if a splash is ever shown in the live session (the
# live boot is a text boot: no "splash", no plymouth in the live initramfs),
# it is the kiriOS theme (kiri-branding), never Arch's default "bgrt", which
# shows the Arch logo. A kernel parameter, so /etc/plymouth/plymouthd.conf
# (owned by plymouth) stays untouched. Installed systems get the theme from
# the installer step kiri-plymouth instead.
kernel_params_x86_64="copytoram=n cow_spacesize=50% plymouth.splash=kirios"
kernel_params_aarch64="clk_ignore_unused pd_ignore_unused arm64.nopauth"
# mkarchiso copies airootfs/ with default modes (644 files, 755 dirs), so every
# file that needs another mode is listed here. Only single files, never a
# trailing-slash (recursive) entry, so the order of this list cannot matter.
# /home/live is created and chowned to the live user by mkarchiso itself.
file_permissions=(
  ["/etc/shadow"]="0:0:400"
  ["/etc/gshadow"]="0:0:400"
  ["/usr/local/bin/livecd-sound"]="0:0:755"
)
