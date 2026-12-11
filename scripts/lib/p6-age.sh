#!/usr/bin/env bash
# Run as root by "scripts/test-update-vm.sh prepare-aged". Turns a COPY of a
# prepared Phase 6 base image (scripts/lib/p6-inject.sh already ran on it) into
# an "aged" base for the K-tests (docs/PHASE6-DESIGN.md section 12, setup 3):
#
#   1. full downgrade to the Arch Linux Archive of an older date D0
#      (pacman -Syyuu, snap-pac skipped), through the harness's pacoloco
#      (127.0.0.1:9129/repo/d0), keeping the kiri packages, which come from the
#      test [kiri] repo (repo/test, bind-mounted, file://, signatures required)
#   2. kiri-update, kiri-update-policy, kiri-hwdetect and nvidia-580xx-dkms from
#      the test [kiri] repo (DKMS then runs on every kernel update)
#   3. /etc/kiri/update-test-mode (enables KIRI_UPDATE_TEST_PAUSE)
#   4. guest mirrorlists: Arch -> pacoloco 10.0.2.2:9129/repo/d1 (Archive D1),
#      [kiri] -> darkhttpd 10.0.2.2:KIRI_PORT/kiri (originals kept as
#      *.kiri-p6-orig)
#   5. no sync DBs, no kiri-update staging/plan state
#   6. one snapper base snapshot that matches the aged @ (the install-time
#      snapshot 1 holds the newer D1 system, so it is replaced)
#   7. non-sparse kernels/initramfs in /boot, grub.cfg regenerated (os-prober
#      switched off for the run so the builder's own disks are never probed)
#
#   sudo scripts/lib/p6-age.sh IMAGE.qcow2 REPO_DIR
#
# Environment (set by test-update-vm.sh):
#   KIRI_P6_D0        Archive date of the aged system, e.g. 2026/11/14
#   KIRI_P6_D1        Archive date the guest updates to (pacoloco repo "d1")
#   KIRI_P6_KIRI_PORT darkhttpd port for the test [kiri] repo (default 8090)
#   KIRI_P6_CACHE     host dir for pacman's package cache during the downgrade
set -euo pipefail

IMG="${1:?usage: p6-age.sh IMAGE.qcow2 REPO_DIR}"
REPO="${2:?usage: p6-age.sh IMAGE.qcow2 REPO_DIR}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
D0="${KIRI_P6_D0:?KIRI_P6_D0 not set}"
D1="${KIRI_P6_D1:?KIRI_P6_D1 not set}"
KIRI_PORT="${KIRI_P6_KIRI_PORT:-8090}"
CACHE="${KIRI_P6_CACHE:?KIRI_P6_CACHE not set}"
# shellcheck source=arch-only.sh
source "${HERE}/arch-only.sh"

die() { echo "!! $*" >&2; exit 1; }
[[ ${EUID} -eq 0 ]] || die "run as root"
[[ -f "${IMG}" ]] || die "no image ${IMG}"
[[ -f "${REPO}/kiri.db" ]] || die "no test [kiri] repo in ${REPO}"
[[ "${D0}" =~ ^20[0-9]{2}/[01][0-9]/[0-3][0-9]$ && "${D1}" =~ ^20[0-9]{2}/[01][0-9]/[0-3][0-9]$ ]] \
    || die "D0/D1 must look like YYYY/MM/DD"
curl -sfo /dev/null "http://127.0.0.1:9129/repo/d0/core/os/x86_64/core.db" \
    || die "pacoloco (127.0.0.1:9129, repo d0) does not answer; run: test-update-vm.sh serve start"
mkdir -p "${CACHE}"

modprobe nbd max_part=16
NBD=""
MNT="$(mktemp -d /tmp/kiri-p6-age.XXXXXX)"
W=/var/tmp/kiri-p6age          # inside the image
OSP=""

cleanup() {
    set +e
    [[ -n "${OSP}" && -f "${MNT}${OSP}.kiri-p6-off" ]] && chmod 755 "${MNT}${OSP}" && rm -f "${MNT}${OSP}.kiri-p6-off"
    if mountpoint -q "${MNT}"; then umount -R "${MNT}" || umount -lR "${MNT}"; fi
    rmdir "${MNT}" 2>/dev/null
    [[ -n "${NBD}" ]] && qemu-nbd --disconnect "${NBD}" >/dev/null
}
trap cleanup EXIT

exec 9>/run/lock/kiri-p6-nbd.lock
flock 9
for d in /sys/block/nbd*; do
    [[ -e "${d}/pid" ]] && continue
    [[ "$(cat "${d}/size")" == 0 ]] || continue
    NBD="/dev/$(basename "${d}")"
    break
done
[[ -n "${NBD}" ]] || die "no free /dev/nbd device"
qemu-nbd --format=qcow2 --cache=none --connect="${NBD}" "${IMG}"
flock -u 9
echo ">> ${IMG} on ${NBD}"

for _ in $(seq 50); do compgen -G "${NBD}p*" >/dev/null && break; sleep 0.2; done
compgen -G "${NBD}p*" >/dev/null || { blockdev --rereadpt "${NBD}"; sleep 1; }
ROOTDEV="$(blkid -o device -t TYPE=btrfs "${NBD}"p* | head -1)"
[[ -n "${ROOTDEV}" ]] || die "no btrfs partition on ${NBD}"
UUID="$(blkid -o value -s UUID "${ROOTDEV}")"
[[ ! -e "/sys/fs/btrfs/${UUID}" ]] || die "a btrfs with UUID ${UUID} is already mounted on this host"

mount -o subvol=@ "${ROOTDEV}" "${MNT}"
[[ "$(findmnt -no SOURCE "${MNT}")" == "${ROOTDEV}"* ]] || die "mounted the wrong device"
mount -o subvol=@home "${ROOTDEV}" "${MNT}/home"
mount -o subvol=@log "${ROOTDEV}" "${MNT}/var/log"
mount -o subvol=@cache "${ROOTDEV}" "${MNT}/var/cache"
mount -o subvol=@snapshots "${ROOTDEV}" "${MNT}/.snapshots"
grep -q '^ID=kirios' "${MNT}/etc/os-release" || die "not a kiriOS root"
[[ -e "${MNT}/etc/kiri-test-image" ]] || die "not a prepared test image (no /etc/kiri-test-image); run prepare first"
if [[ "${KIRI_P6_ONLY_KIRI:-0}" == 1 ]]; then
    grep -q '^aged=' "${MNT}/etc/kiri-test-image" || die "--update-kiri needs an aged image"
else
    grep -q '^aged=' "${MNT}/etc/kiri-test-image" && die "image was already aged"
fi

mkdir -p "${MNT}${W}/pkg" "${MNT}${W}/kiri"
mount --bind "${CACHE}" "${MNT}${W}/pkg"
mount --bind -o ro "${REPO}" "${MNT}${W}/kiri"

# Temporary pacman.conf: the image's own (keeps NoExtract, DownloadUser, ...),
# with the Arch mirrorlist replaced by the D0 archive (via pacoloco) and [kiri]
# by the bind-mounted test repo.
sed -e "s#^Include = /etc/pacman.d/mirrorlist\$#Server = http://127.0.0.1:9129/repo/d0/\$repo/os/\$arch#" \
    -e "s#^Include = /etc/pacman.d/kiri-mirrorlist\$#Server = file://${W}/kiri#" \
    "${MNT}/etc/pacman.conf" > "${MNT}${W}/pacman.conf"
grep -q '^Include' "${MNT}${W}/pacman.conf" && die "pacman.conf has Include lines this script does not know"
reason="$(check_iso_build_conf "${MNT}${W}/pacman.conf")" || die "${reason}"
PAC=(arch-chroot "${MNT}" env SNAP_PAC_SKIP=y LC_ALL=C pacman --config "${W}/pacman.conf"
     --cachedir "${W}/pkg" --noconfirm --noprogressbar --color never)

if [[ "${KIRI_P6_ONLY_KIRI:-0}" == 1 ]]; then
    # "prepare-aged FW --update-kiri": an already aged image gets the current
    # kiri-update/-policy/kiri-hwdetect from the test [kiri] (a K-test fix),
    # nothing else changes. The sync DBs fetched for this are removed again.
    echo ">> Update kiri packages only: before $(arch-chroot "${MNT}" pacman -Q kiri-update kiri-update-policy kiri-hwdetect | tr '\n' ' ')"
    "${PAC[@]}" -Sy
    "${PAC[@]}" --needed -S kiri-update kiri-update-policy kiri-hwdetect
    echo ">> after: $(arch-chroot "${MNT}" pacman -Q kiri-update kiri-update-policy kiri-hwdetect | tr '\n' ' ')"
    rm -rf "${MNT}/var/lib/pacman/sync" "${MNT}/var/cache/kiri-update/db"
    rm -f "${MNT}/var/lib/pacman/db.lck" "${MNT}"/var/lib/kiri-update/{plan.json,plan.stale,notify,state.json}
    umount "${MNT}${W}/pkg" "${MNT}${W}/kiri"
    rm -rf "${MNT:?}${W}"
    echo "kiri-updated=$(date -u +%Y-%m-%dT%H:%M:%SZ) $(arch-chroot "${MNT}" pacman -Q kiri-update | tr '\n' ' ')" >> "${MNT}/etc/kiri-test-image"
    sync
    exit 0
fi

echo ">> Before: $(arch-chroot "${MNT}" pacman -Q linux-lts glibc mesa plasma-workspace | tr '\n' ' ')"
echo ">> 1. Full downgrade to the Arch Linux Archive ${D0} (pacoloco d0) + test [kiri]"
"${PAC[@]}" -Syyuu
echo ">> 2. kiri-update, kiri-update-policy, kiri-hwdetect, nvidia-580xx-dkms from the test [kiri]"
"${PAC[@]}" --needed -S kiri-update kiri-update-policy kiri-hwdetect nvidia-580xx-dkms
echo ">> After: $(arch-chroot "${MNT}" pacman -Q linux-lts linux-lts-headers glibc mesa plasma-workspace \
    kiri-update kiri-update-policy kiri-hwdetect kiri-meta nvidia-580xx-dkms | tr '\n' ' ')"
KVER="$(arch-chroot "${MNT}" pacman -Qlq linux-lts | sed -n 's#^/usr/lib/modules/\([^/]*\)/vmlinuz$#\1#p')"
[[ -n "${KVER}" ]] || die "cannot find the linux-lts kernel version"
echo ">> dkms: $(arch-chroot "${MNT}" dkms status 2>&1 | tr '\n' ' ')"
arch-chroot "${MNT}" modinfo -k "${KVER}" -F version nvidia >/dev/null \
    || die "nvidia module was not built for ${KVER}"
echo ">> nvidia module for ${KVER}: $(arch-chroot "${MNT}" modinfo -k "${KVER}" -F version nvidia)"

echo ">> 3. Test mode"
install -d -m 0755 "${MNT}/etc/kiri"
cat > "${MNT}/etc/kiri/update-test-mode" <<EOF
# kiriOS TEST IMAGE ONLY (scripts/test-update-vm.sh prepare-aged).
# Lets KIRI_UPDATE_TEST_PAUSE pause points work (kiri_update/testpause.py).
EOF

echo ">> 4. Guest mirrorlists -> pacoloco (Archive ${D1}) and darkhttpd (test [kiri])"
for f in mirrorlist kiri-mirrorlist; do
    [[ -e "${MNT}/etc/pacman.d/${f}.kiri-p6-orig" ]] || cp -a "${MNT}/etc/pacman.d/${f}" "${MNT}/etc/pacman.d/${f}.kiri-p6-orig"
done
cat > "${MNT}/etc/pacman.d/mirrorlist" <<EOF
## kiriOS TEST IMAGE ONLY (scripts/test-update-vm.sh prepare-aged):
## Arch Linux Archive ${D1} through pacoloco on the builder. The real list is
## in mirrorlist.kiri-p6-orig.
Server = http://10.0.2.2:9129/repo/d1/\$repo/os/\$arch
EOF
cat > "${MNT}/etc/pacman.d/kiri-mirrorlist" <<EOF
# kiriOS TEST IMAGE ONLY: the test [kiri] repo (repo/test) served by darkhttpd
# on the builder. The shipped file is kiri-mirrorlist.kiri-p6-orig.
Server = http://10.0.2.2:${KIRI_PORT}/kiri
EOF

echo ">> 5. No sync DBs, no updater state"
rm -rf "${MNT}/var/lib/pacman/sync" "${MNT}/var/cache/kiri-update/db"
rm -f "${MNT}/var/lib/pacman/db.lck" "${MNT}"/var/lib/kiri-update/{plan.json,plan.stale,notify,state.json}

echo ">> 6. Snapper base snapshot"
mapfile -t olds < <(arch-chroot "${MNT}" snapper --no-dbus -c root --csvout list --columns number \
    | tail -n +2 | grep -vx 0 || true)
for n in "${olds[@]}"; do
    echo "   deleting snapshot ${n} (it holds the newer, un-aged system)"
    arch-chroot "${MNT}" snapper --no-dbus -c root delete "${n}"
done
arch-chroot "${MNT}" snapper --no-dbus -c root create -t single -c number \
    -d "kiriOS installed (aged test base, Arch ${D0})" --userdata important=yes
arch-chroot "${MNT}" snapper --no-dbus -c root list

echo ">> 7. Kernels non-sparse, grub.cfg"
for f in "${MNT}"/boot/vmlinuz-* "${MNT}"/boot/*.img; do
    [[ -f "${f}" ]] || continue
    if (( $(stat -c '%b * %B' "${f}") < $(stat -c %s "${f}") )); then
        echo "   rewriting sparse ${f#"${MNT}"}"
        cp --sparse=never -p "${f}" "${f}.kiri-tmp" && mv "${f}.kiri-tmp" "${f}"
    fi
done
OSP="$(arch-chroot "${MNT}" sh -c 'command -v os-prober' || true)"
if [[ -n "${OSP}" ]]; then
    touch "${MNT}${OSP}.kiri-p6-off"; chmod 644 "${MNT}${OSP}"
fi
cp -a "${MNT}/boot/grub/grub.cfg" "${MNT}${W}/grub.cfg.before"
arch-chroot "${MNT}" grub-mkconfig -o /boot/grub/grub.cfg
if [[ -n "${OSP}" ]]; then chmod 755 "${MNT}${OSP}"; rm -f "${MNT}${OSP}.kiri-p6-off"; OSP=""; fi
arch-chroot "${MNT}" grub-script-check /boot/grub/grub.cfg
echo ">> grub.cfg changes (menu entries):"
diff <(grep -E "^\s*(menuentry|linux|initrd|source|### BEGIN)" "${MNT}${W}/grub.cfg.before") \
     <(grep -E "^\s*(menuentry|linux|initrd|source|### BEGIN)" "${MNT}/boot/grub/grub.cfg") | sed 's/^/   /' || true
grep -q 'rootflags=subvol=@' "${MNT}/boot/grub/grub.cfg" || die "grub.cfg lost rootflags=subvol=@"
grep -q '09_kiri_recovery' "${MNT}/boot/grub/grub.cfg" || die "grub.cfg has no kiri recovery snippet"

umount "${MNT}${W}/pkg" "${MNT}${W}/kiri"
rm -rf "${MNT:?}${W}"
{
    echo "aged=$(date -u +%Y-%m-%dT%H:%M:%SZ) Arch Linux Archive D0=${D0}; updates go to D1=${D1} via pacoloco 10.0.2.2:9129/repo/d1"
    echo "aged-kernel=${KVER}; kiri [test] at http://10.0.2.2:${KIRI_PORT}/kiri; /etc/kiri/update-test-mode present"
} >> "${MNT}/etc/kiri-test-image"
sync
echo ">> Aged: $(tr '\n' ';' < "${MNT}/etc/kiri-test-image")"
