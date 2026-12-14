#!/usr/bin/env bash
# Phase 3 end-to-end test: does `pacman -S kiri-meta` on a stock Arch Plasma
# system give the full kiriOS setup?
#
#   ./scripts/test-meta.sh [--keep] [--no-nvidia]
#
# 1. pacstraps a fresh root with `base plasma-meta` (a stock Arch Plasma system),
#    using the builder's package cache so re-runs download little;
# 2. adds [kiri] from repo/test exactly as a user would (add-kiri-repo.sh);
# 3. installs kiri-meta and checks every promise our packages make: no PackageKit,
#    branding, regional defaults, printing, drives, Flatpak, firewall, services;
# 4. removes and reinstalls packages that edit config files and checks the edits
#    are undone and redone;
# 5. (unless --no-nvidia) installs the NVIDIA 580xx DKMS driver with linux-lts
#    headers and checks the kernel module builds for linux-lts.
# The first run downloads several GB (Plasma, LibreOffice, firmware). Build the
# repo first: ./scripts/build-packages.sh --test-key
set -euo pipefail

PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="${HOME}/kirios-work"
KEEP=false
NVIDIA=true
while [[ $# -gt 0 ]]; do
    case "$1" in
        --keep) KEEP=true ;;
        --no-nvidia) NVIDIA=false ;;
        -h|--help) sed -n '2,18p' "$0"; exit 0 ;;
        *) echo "Unknown option: $1" >&2; exit 1 ;;
    esac
    shift
done

die() { echo "!! $*" >&2; exit 1; }
log() { echo; echo ">> $*"; }
REPO="${PROJECT}/repo/test"
ROOT="${WORK}/metaroot"
URL="http://127.0.0.1:8080"
[[ -f "${REPO}/kiri.db" ]] || die "No built repo in ${REPO}. Run build-packages.sh --test-key first."
FPR="$(cat "${REPO}/kiri.fpr")"
# shellcheck source=lib/arch-only.sh
source "${PROJECT}/scripts/lib/arch-only.sh"
why="$(check_arch_only /etc/pacman.conf)" || die "Builder must use Arch repos only: ${why}"

results=()
pass() { results+=("PASS  $1"); echo "   PASS: $1"; }
fail() { results+=("FAIL  $1"); echo "   FAIL: $1"; }
check() { local d="$1"; shift; if "$@" >/dev/null 2>&1; then pass "$d"; else fail "$d"; fi; }
in_root() { sudo timeout 3600 arch-chroot "${ROOT}" "$@" </dev/null; }
rq() { sudo cat "${ROOT}/$1"; }

clean_root() {
    [[ -d "${ROOT}" ]] || return 0
    awk -v r="${ROOT}" 'index($2,r"/")==1 || $2==r {print $2}' /proc/mounts | sort -r |
        while read -r m; do sudo umount -R -l "$m" || true; done
    sudo rm -rf --one-file-system "${ROOT}"
}
pids=()
cleanup() { for p in "${pids[@]}"; do kill "$p" 2>/dev/null || true; done; ${KEEP} || clean_root; }
trap cleanup EXIT

ss -ltnH "sport = :8080" | grep -q . && die "Port 8080 is in use (another test running?)."
python3 -m http.server 8080 --bind 127.0.0.1 --directory "${REPO}" >/dev/null 2>&1 & pids+=($!)
for _ in {1..20}; do curl -fsS -o /dev/null "${URL}/kiri.db" 2>/dev/null && break; sleep 0.5; done
curl -fsS -o /dev/null "${URL}/kiri.db" || die "Test repo server did not start."

# ---- stock Arch Plasma --------------------------------------------------------------
log "Creating a stock Arch Plasma root at ${ROOT} (base plasma-meta)"
clean_root; sudo install -d -m755 -o root -g root "${ROOT}"   # / must be root-owned (systemd-tmpfiles refuses otherwise)
# -c: use the builder's package cache (re-runs and the Phase 4 ISO reuse downloads).
sudo pacstrap -c -C /etc/pacman.conf -K "${ROOT}" base plasma-meta > "${WORK}/meta-pacstrap.log" 2>&1 \
    || { tail -20 "${WORK}/meta-pacstrap.log"; die "pacstrap failed"; }
sudo mount --bind "${ROOT}" "${ROOT}"
sudo sed -i 's|^#\?CacheDir.*|CacheDir = /var/cache/pacman/pkg/|' "${ROOT}/etc/pacman.conf"
sudo mkdir -p "${ROOT}/var/cache/pacman/pkg"
sudo mount --bind /var/cache/pacman/pkg "${ROOT}/var/cache/pacman/pkg"     # share the host cache
sudo install -m755 "${PROJECT}/scripts/add-kiri-repo.sh" "${ROOT}/root/add-kiri-repo.sh"
for p in packagekit packagekit-qt6 fwupd; do
    in_root pacman -Q "$p" >/dev/null 2>&1 && echo "   note: stock plasma-meta already has $p"
done

log "Adding [kiri] and installing kiri-meta"
check "add-kiri-repo.sh sets up [kiri] (key ${FPR:0:16}...)" in_root /root/add-kiri-repo.sh --server "${URL}" --fingerprint "${FPR}"
if in_root pacman -S --noconfirm kiri-meta > "${WORK}/meta-install.log" 2>&1; then
    pass "pacman -S kiri-meta installs on stock Arch Plasma"
else
    fail "pacman -S kiri-meta failed: $(grep -m3 -iE 'error|conflict|not found' "${WORK}/meta-install.log" | tr '\n' ' ')"
fi
grep -iE 'warning|error' "${WORK}/meta-install.log" | grep -viE 'warning: .*(is up to date|directory permissions differ)' | head -20 | sed 's/^/   install log: /' || true

# ---- what kiri-meta promises ----------------------------------------------------------
log "Packages"
mine="$(cd "${REPO}" && ls ./*.pkg.tar.zst | sed -E 's|^\./||; s/-[^-]+-[^-]+-[^-]+\.pkg\.tar\.zst$//' | sort -u)"
for p in kiri-meta kiri-office kiri-printing kiri-pacific-defaults kiri-desktop-defaults kiri-branding kiri-hwdetect kiri-update; do
    check "$p installed" in_root pacman -Q "$p"
done
for p in packagekit packagekit-qt6 fwupd; do
    check "$p NOT installed (Discover stays Flatpak-only)" bash -c "! sudo arch-chroot '${ROOT}' pacman -Q $p"
done
check "linux-lts is the installed kernel" in_root pacman -Q linux-lts
# Only the kiri packages that are installed: the repo also holds ISO-only
# packages (kiri-calamares-config, kiri-live-overrides) that kiri-meta must not pull in.
check "every installed package's files are intact (pacman -Qkk on kiri packages)" in_root bash -c 'pacman -Qkk $(pacman -Qq | grep "^kiri-")'
for p in kiri-live-overrides kiri-calamares-config calamares; do
    check "ISO-only package $p is not installed by kiri-meta" bash -c "! sudo arch-chroot '${ROOT}' pacman -Q '$p' </dev/null"
done
check "dependency database is consistent (pacman -Dk)" in_root pacman -Dk

log "Branding"
check "/etc/os-release is a regular file" sudo test -f "${ROOT}/etc/os-release" -a ! -L "${ROOT}/etc/os-release"
osr="$(rq etc/os-release)"
check "os-release ID=kirios, ID_LIKE=arch" bash -c "grep -qx 'ID=kirios' <<<'${osr}' && grep -qxE 'ID_LIKE=\"?arch\"?' <<<'${osr}'"
check "os-release NAME/PRETTY_NAME say kiriOS, never Arch" bash -c "grep -E '^(NAME|PRETTY_NAME)=' <<<'${osr}' | grep -q kiriOS && ! grep -E '^(NAME|PRETTY_NAME)=' <<<'${osr}' | grep -qi arch"
check "kirios icon installed" sudo test -f "${ROOT}/usr/share/icons/hicolor/scalable/apps/kirios.svg"
check "KDE About page config present" sudo test -f "${ROOT}/etc/xdg/kcm-about-distrorc"
check "kiriOS wallpaper package present" sudo test -f "${ROOT}/usr/share/wallpapers/kiriOS/metadata.json"
check "kiriOS Plymouth theme present" sudo test -d "${ROOT}/usr/share/plymouth/themes/kirios"
check "kiriOS calm Plymouth theme present (kirios-calm)" sudo test -f "${ROOT}/usr/share/plymouth/themes/kirios-calm/kirios-calm.plymouth"

log "Regional defaults"
check "/etc/papersize is a4" bash -c "[[ \"\$(sudo grep -m1 -vE '^[[:space:]]*(#|\$)' '${ROOT}/etc/papersize')\" == a4 ]]"
for l in en_NZ.UTF-8 en_US.UTF-8; do
    check "locale ${l} enabled in locale.gen" sudo grep -qE "^${l//./\\.}[[:space:]]" "${ROOT}/etc/locale.gen"
done
# No NZ Maori locale (owner 2026-12-14, audit K-030); the macron keyboard stays.
check "locale mi_NZ.UTF-8 not enabled in locale.gen" bash -c "! sudo grep -qE '^mi_NZ\\.UTF-8[[:space:]]' '${ROOT}/etc/locale.gen'"
locs="$(in_root localedef --list-archive 2>/dev/null || true)"
check "locales generated (en_NZ, en_US in locale-archive; no mi_NZ)" bash -c "grep -qi '^en_NZ.utf8' <<<'${locs}' && grep -qi '^en_US.utf8' <<<'${locs}' && ! grep -qi '^mi_NZ.utf8' <<<'${locs}'"
check "Pacific Arch mirrorlist shipped (NZ/AU/SG https servers)" bash -c "sudo grep -c '^Server = https://' '${ROOT}/usr/share/kiri/arch-mirrorlist-pacific' | grep -qv '^0$'"

log "Printing"
hosts="$(sudo grep '^hosts:' "${ROOT}/etc/nsswitch.conf")"
check "nsswitch hosts: has mdns_minimal exactly once (${hosts})" bash -c "[[ \$(grep -o 'mdns_minimal' <<<'${hosts}' | wc -l) == 1 ]]"

log "Services (enabled for the next boot)"
is_en() { [[ "$(sudo systemctl --root="${ROOT}" is-enabled "$1" 2>/dev/null)" == enabled ]]; }
for u in cups.service avahi-daemon.service systemd-timesyncd.service paccache.timer firewalld.service \
         NetworkManager.service ModemManager.service bluetooth.service; do
    check "${u} enabled" is_en "$u"
done
for u in ipp-usb.service cups-browsed.service; do
    check "${u} left disabled (starts on demand / opt-in)" bash -c "! [[ \"\$(sudo systemctl --root='${ROOT}' is-enabled $u 2>/dev/null)\" == enabled ]]"
done
check "firewalld default zone is kiri" bash -c "[[ \"\$(sudo arch-chroot '${ROOT}' firewall-offline-cmd --get-default-zone 2>/dev/null)\" == kiri ]]"

log "Drives and Flatpak"
check "automounter on for login and plug-in" bash -c "sudo grep -q '^AutomountOnLogin=true' '${ROOT}/etc/xdg/kded_device_automounterrc' && sudo grep -q '^AutomountOnPlugin=true' '${ROOT}/etc/xdg/kded_device_automounterrc'"
check "polkit rule for internal drives present" sudo test -f "${ROOT}/usr/share/polkit-1/rules.d/50-kiri-udisks.rules"
in_root systemd-tmpfiles --create /usr/lib/tmpfiles.d/kiri-flatpak.conf >/dev/null 2>&1 || true
# Read the file itself (what flatpak reads); checked byte-exact by the tmpfiles rule test too.
fo="${ROOT}/var/lib/flatpak/overrides/global"
check "Flatpak global override gives apps /media, /run/media, /mnt" \
    bash -c "sudo grep -qxF '[Context]' '${fo}' && sudo grep -qxF 'filesystems=/media;/run/media;/mnt;' '${fo}'"
check "Flathub is configured and verified-only (D4)" bash -c "sudo arch-chroot '${ROOT}' flatpak remotes --system --columns=name,subset 2>/dev/null | grep -qE '^flathub[[:space:]]+verified'"
check "Discover never updates unattended" sudo grep -q 'UseUnattendedUpdates' "${ROOT}/etc/xdg/PlasmaDiscoverUpdates"

log "Graphics driver detection"
mkfake() {   # $1 dir, then vendor:device pairs (display class 0x030000)
    local d="$1"; shift; local i=0
    for vd in "$@"; do
        local p="${d}/bus/pci/devices/0000:0${i}:00.0"; mkdir -p "$p"
        echo 0x030000 > "$p/class"; echo "0x${vd%%:*}" > "$p/vendor"; echo "0x${vd##*:}" > "$p/device"; i=$((i+1))
    done
}
F="$(sudo mktemp -d -p "${ROOT}/var/tmp")"; sudo chmod 755 "$F"   # not /tmp: arch-chroot mounts a fresh tmpfs there
hw() { sudo rm -rf "${F:?}"/*; sudo bash -c "$(declare -f mkfake); mkfake '$F' $*"; { in_root kiri-hwdetect --sysfs "${F#"${ROOT}"}" --packages 2>/dev/null || true; } | tr '\n' ' ' | sed 's/ $//'; }   # exit 10 = "change recommended"
r="$(hw 10de:1b80)";           check "GTX 1080 -> 580xx driver (${r})" bash -c "grep -q nvidia-580xx-dkms <<<'${r}'"
r="$(hw 10de:1e89)";           check "RTX 2060 -> nvidia-open-lts (${r})" bash -c "grep -q nvidia-open-lts <<<'${r}' && ! grep -q 580xx <<<'${r}'"
r="$(hw 10de:1004)";           check "GTX 780 -> nouveau, no proprietary driver (${r:-none})" bash -c "! grep -qE 'nvidia-(open|580xx)' <<<'${r}'"
r="$(hw 8086:3e92 10de:1c8d)"; check "Intel + GTX 1050 laptop -> 580xx + PRIME tools (${r})" bash -c "grep -q 580xx <<<'${r}' && grep -q nvidia-prime <<<'${r}'"
r="$(hw 8086:3e92)";           check "Intel only -> nothing extra (${r:-none})" test -z "${r}"

# ---- removal undoes config edits ---------------------------------------------------------
log "Removing and reinstalling packages that edit config files"
in_root pacman -Rdd --noconfirm kiri-printing >/dev/null 2>&1 || true
check "removing kiri-printing takes mdns_minimal out of nsswitch" bash -c "! sudo grep '^hosts:' '${ROOT}/etc/nsswitch.conf' | grep -q mdns_minimal"
in_root pacman -S --noconfirm kiri-printing >/dev/null 2>&1 || true
check "reinstalling kiri-printing puts it back once" bash -c "[[ \$(sudo grep '^hosts:' '${ROOT}/etc/nsswitch.conf' | grep -o mdns_minimal | wc -l) == 1 ]]"
in_root pacman -Rdd --noconfirm kiri-branding >/dev/null 2>&1 || true
check "removing kiri-branding restores the stock os-release symlink" bash -c "[[ \"\$(sudo readlink '${ROOT}/etc/os-release')\" == ../usr/lib/os-release ]]"
in_root pacman -S --noconfirm kiri-branding >/dev/null 2>&1 || true
check "reinstalling kiri-branding writes the kiriOS os-release again" sudo grep -qx 'ID=kirios' "${ROOT}/etc/os-release"
check "pacman -Syu is clean afterwards" in_root pacman -Syu --noconfirm

# ---- NVIDIA 580xx DKMS on linux-lts --------------------------------------------------------
if ${NVIDIA}; then
    log "NVIDIA 580xx: installing the DKMS driver builds the module for linux-lts"
    if in_root pacman -S --noconfirm --needed nvidia-580xx-dkms nvidia-580xx-utils linux-lts-headers > "${WORK}/meta-nvidia.log" 2>&1; then
        pass "nvidia-580xx-dkms + utils + linux-lts-headers install"
    else
        fail "580xx install failed: $(grep -m3 -iE 'error|failed' "${WORK}/meta-nvidia.log" | tr '\n' ' ')"
    fi
    kver="$(sudo ls "${ROOT}/usr/lib/modules" | grep -- '-lts$' | head -1)"
    check "nvidia.ko built for ${kver}" bash -c "sudo find '${ROOT}/usr/lib/modules/${kver}' -name 'nvidia.ko*' | grep -q ."
    sudo grep -iE 'dkms|error' "${WORK}/meta-nvidia.log" | tail -5 | sed 's/^/   nvidia log: /' || true
fi

log "Sizes"
in_root pacman -Qi kiri-meta >/dev/null 2>&1 && echo "   installed packages: $(in_root pacman -Q | wc -l); root size: $(sudo du -sh --one-file-system "${ROOT}" | cut -f1)"

echo; echo "==== kiri-meta end-to-end test ===="
printf '%s\n' "${results[@]}"
n_fail=$(printf '%s\n' "${results[@]}" | grep -c '^FAIL' || true)
echo "$(( ${#results[@]} - n_fail ))/${#results[@]} passed."
(( n_fail == 0 ))
