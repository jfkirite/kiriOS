#!/bin/bash
# Tests for kiri-hwdetect (not installed). Builds fake sysfs trees and checks what
# `kiri-hwdetect --packages` prints for each.
#
# Usage: tests/run-tests.sh
#   KIRI_HWDETECT_BIN   the script to test (default: ../kiri-hwdetect next to tests/)
#   KIRI_HWDETECT_DATA  directory with nvidia-current.ids / nvidia-580.ids /
#                       nvidia-older.ids. check() in the PKGBUILD sets it to the
#                       lists its build() made. Run by hand without it, the lists
#                       are found by themselves (no download): from the newest
#                       built package in repo/test or repo/release, else made with
#                       extract-nvidia-ids.sh from an installed NVIDIA
#                       supportedchips.html (KIRI_SUPPORTEDCHIPS, default
#                       /usr/share/doc/nvidia/html/supportedchips.html).
set -u

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
BIN=${KIRI_HWDETECT_BIN:-$here/../kiri-hwdetect}
[[ -r $BIN ]] || { echo "run-tests: cannot read $BIN" >&2; exit 2; }

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
pass=0 fail=0

# The ID lists (see Usage).
find_data() {
    local repo pkg chips
    repo=$(cd "$here/../../.." && pwd)
    for pkg in $(ls -t "$repo"/repo/test/kiri-hwdetect-*.pkg.tar.zst \
                       "$repo"/repo/release/kiri-hwdetect-*.pkg.tar.zst 2>/dev/null); do
        mkdir -p "$tmp/pkgdata"
        if bsdtar -xf "$pkg" -C "$tmp/pkgdata" usr/share/kiri-hwdetect 2>/dev/null \
            && [[ -r $tmp/pkgdata/usr/share/kiri-hwdetect/nvidia-current.ids ]]; then
            echo "run-tests: ID lists from ${pkg#"$repo"/}" >&2
            DATA=$tmp/pkgdata/usr/share/kiri-hwdetect
            return 0
        fi
    done
    chips=${KIRI_SUPPORTEDCHIPS:-/usr/share/doc/nvidia/html/supportedchips.html}
    if [[ -r $chips ]] && bash "$here/../extract-nvidia-ids.sh" "$chips" "$tmp/data" >/dev/null 2>&1; then
        echo "run-tests: ID lists made from $chips" >&2
        DATA=$tmp/data
        return 0
    fi
    return 1
}
if [[ -n ${KIRI_HWDETECT_DATA:-} ]]; then
    DATA=$KIRI_HWDETECT_DATA
elif ! find_data; then
    echo "run-tests: no NVIDIA ID lists: set KIRI_HWDETECT_DATA, build kiri-hwdetect into repo/test," >&2
    echo "           or install nvidia-utils (supportedchips.html) on this machine" >&2
    exit 2
fi

# dev TREE SLOT CLASS VENDOR DEVICE: add one fake PCI device
dev() {
    local d=$1/bus/pci/devices/$2
    mkdir -p "$d"
    printf '%s\n' "$3" > "$d/class"
    printf '%s\n' "$4" > "$d/vendor"
    printf '%s\n' "$5" > "$d/device"
}
# tree NAME: a new fake sysfs with a host bridge and a USB controller (never displays)
tree() {
    local t=$tmp/$1
    mkdir -p "$t/bus/pci/devices"
    dev "$t" 0000:00:00.0 0x060000 0x8086 0x3e10
    dev "$t" 0000:00:14.0 0x0c0330 0x8086 0xa36d
    echo "$t"
}
# expect NAME TREE "pkg pkg ...": compare --packages output (one per line)
expect() {
    local name=$1 t=$2 want got
    want=$(printf '%s\n' $3)
    got=$(bash "$BIN" --sysfs "$t" --data "$DATA" --packages 2>&1)
    if [[ $got == "$want" ]]; then
        pass=$((pass + 1)); printf 'PASS  %-34s -> %s\n' "$name" "$(echo $got)"
    else
        fail=$((fail + 1)); printf 'FAIL  %-34s -> got [%s], want [%s]\n' "$name" "$(echo $got)" "$(echo $want)"
    fi
}
# expect_rc NAME CODE CMD...: check an exit code
expect_rc() {
    local name=$1 want=$2 got; shift 2
    "$@" >/dev/null 2>&1; got=$?
    if [[ $got == "$want" ]]; then
        pass=$((pass + 1)); printf 'PASS  %-34s -> exit %s\n' "$name" "$got"
    else
        fail=$((fail + 1)); printf 'FAIL  %-34s -> exit %s, want %s\n' "$name" "$got" "$want"
    fi
}

OPEN='nvidia-open-lts nvidia-utils lib32-nvidia-utils'
L580='nvidia-580xx-dkms nvidia-580xx-utils linux-lts-headers lib32-nvidia-580xx-utils'
# The 32-bit drivers are chosen only when the target's pacman.conf has [multilib].
printf '[options]\n[core]\n[extra]\n[multilib]\nInclude = x\n[kiri]\n' > "$tmp/ml.conf"
printf '[options]\n[core]\n[extra]\n#[multilib]\n[kiri]\n' > "$tmp/noml.conf"
export KIRI_PACMAN_CONF=$tmp/ml.conf
HYB='nvidia-prime switcheroo-control'
NS='nvidia-settings'   # settings app with the open driver (optional)

t=$(tree intel);   dev "$t" 0000:00:02.0 0x030000 0x8086 0x3e9b
expect 'Intel only' "$t" ''

t=$(tree amd);     dev "$t" 0000:03:00.0 0x030000 0x1002 0x73bf
expect 'AMD only (LACT)' "$t" 'lact'

t=$(tree rtx2060); dev "$t" 0000:01:00.0 0x030000 0x10de 0x1e89
                   dev "$t" 0000:01:00.1 0x040300 0x10de 0x10f9   # its HDMI audio: ignored
expect 'RTX 2060 (1e89)' "$t" "$OPEN $NS"

t=$(tree gtx1080); dev "$t" 0000:01:00.0 0x030000 0x10de 0x1b80
expect 'GTX 1080 (1b80)' "$t" "$L580"

t=$(tree gtx970i); dev "$t" 0000:00:02.0 0x030000 0x8086 0x0412
                   dev "$t" 0000:01:00.0 0x030200 0x10de 0x13c2
expect 'GTX 970 (13c2) + Intel iGPU' "$t" "$L580 $HYB"

t=$(tree gtx780);  dev "$t" 0000:01:00.0 0x030000 0x10de 0x1004
expect 'GTX 780 (1004)' "$t" 'vulkan-nouveau'

t=$(tree mixed);   dev "$t" 0000:01:00.0 0x030000 0x10de 0x2882
                   dev "$t" 0000:02:00.0 0x030000 0x10de 0x1b80
expect 'RTX 4060 (2882) + GTX 1080 (1b80)' "$t" "$L580"

t=$(tree nogpu)
expect 'no GPU' "$t" ''

# Extra cases
t=$(tree rtxamd);  dev "$t" 0000:05:00.0 0x030000 0x1002 0x1638
                   dev "$t" 0000:01:00.0 0x030200 0x10de 0x1e89
expect 'RTX 2060 3D ctrl + AMD iGPU' "$t" "$OPEN $HYB $NS lact"

t=$(tree titanv);  dev "$t" 0000:01:00.0 0x030000 0x10de 0x1d81
expect 'Titan V (1d81)' "$t" "$L580"

t=$(tree newer);   dev "$t" 0000:01:00.0 0x030000 0x10de 0xffe0
expect 'unknown newer NVIDIA (ffe0)' "$t" "$OPEN $NS"

# IDs in none of the lists. In the Turing-and-newer range (a card released after
# this package was built): modern driver. Below it: keep the current setup.
t=$(tree inrange); dev "$t" 0000:01:00.0 0x030000 0x10de 0x2fff
expect 'unknown in Turing+ range (2fff)' "$t" "$OPEN $NS"

t=$(tree unklow);  dev "$t" 0000:01:00.0 0x030000 0x10de 0x12ff
expect 'unknown below Turing (12ff)' "$t" ''

t=$(tree unk580);  dev "$t" 0000:01:00.0 0x030000 0x10de 0x12ff
                   dev "$t" 0000:02:00.0 0x030000 0x10de 0x1b80
expect 'unknown 12ff + GTX 1080' "$t" "$L580"

t=$(tree oldnew);  dev "$t" 0000:01:00.0 0x030000 0x10de 0x1004
                   dev "$t" 0000:02:00.0 0x030000 0x10de 0x2882
expect 'GTX 780 + RTX 4060' "$t" 'vulkan-nouveau'

t=$(tree gtx1080amd); dev "$t" 0000:05:00.0 0x030000 0x1002 0x1638
                   dev "$t" 0000:01:00.0 0x030000 0x10de 0x1b80
expect 'GTX 1080 + AMD iGPU (no NV tool)' "$t" "$L580 $HYB lact"

t=$(tree o380);    dev "$t" 0000:01:00.0 0x038000 0x10de 0x1b80
expect 'GTX 1080 as 0x0380 display' "$t" "$L580"

# Other modes and exit codes
for id in 2fff 12ff; do
    if grep -qx "$id" "$DATA"/nvidia-*.ids; then
        fail=$((fail + 1)); echo "FAIL  test ID $id is listed now; pick another unknown ID"
    fi
done
t=$tmp/gtx970i
expect_rc '--help' 0 bash "$BIN" --help
expect_rc 'unknown option' 1 bash "$BIN" --bogus
expect_rc 'missing ID lists' 2 bash "$BIN" --sysfs "$t" --data "$tmp/nonexistent" --packages
expect_rc 'missing sysfs' 2 bash "$BIN" --sysfs "$tmp/nonexistent" --data "$DATA" --packages
if ((EUID != 0)); then
    expect_rc '--install as non-root' 3 bash "$BIN" --sysfs "$t" --data "$DATA" --install
fi
expect_rc 'summary' 0 bash "$BIN" --sysfs "$t" --data "$DATA"
# Through pkexec only a plain --install is accepted.
expect_rc 'pkexec: --install --config refused' 1 env PKEXEC_UID=1000 bash "$BIN" --install --config /tmp/x.conf
expect_rc 'pkexec: --sysfs refused' 1 env PKEXEC_UID=1000 bash "$BIN" --sysfs "$t" --packages
expect_rc 'pkexec: no mode refused' 1 env PKEXEC_UID=1000 bash "$BIN"
# A plain --install passes the check (it then stops at the root check, or at the
# missing /usr/share/kiri-hwdetect on a build host): anything but exit 1.
env PKEXEC_UID=1000 bash "$BIN" --install >/dev/null 2>&1; got=$?
if ((got != 1)); then
    pass=$((pass + 1)); printf 'PASS  %-34s -> exit %s
' 'pkexec: --install accepted' "$got"
else
    fail=$((fail + 1)); printf 'FAIL  %-34s -> exit 1 (refused)
' 'pkexec: --install accepted'
fi
# vulkan-nouveau is optional: an old card with nothing NVIDIA installed needs no change.
# (Only when this host has no NVIDIA driver installed; the clean chroot has the
# nvidia-utils makedepend, so these are skipped there.)
if [[ -z $(pacman -Qq nvidia-utils nvidia-580xx-utils nvidia-open-lts nvidia-580xx-dkms nvidia-prime 2>/dev/null) ]]; then
    expect_rc '--check GTX 780 (nothing to do)' 0 bash "$BIN" --sysfs "$tmp/gtx780" --data "$DATA" --check
    expect_rc '--status GTX 970 (change)' 10 bash "$BIN" --sysfs "$t" --data "$DATA" --status
    expect_rc '--status unknown 12ff (keep)' 0 bash "$BIN" --sysfs "$tmp/unklow" --data "$DATA" --status
fi
expect_rc 'json' 0 bash "$BIN" --sysfs "$t" --data "$DATA" --json
if command -v python3 >/dev/null; then
    expect_rc 'json parses' 0 python3 -c 'import json,sys; json.load(sys.stdin)' \
        < <(bash "$BIN" --sysfs "$t" --data "$DATA" --json)
fi

# Through pkexec: "--install" and "--install --allow-metered", nothing else
# (Phase 7, docs/PHASE7-DESIGN.md Q4). As a normal user both then stop at the
# root check (3, or 2 without ID lists on a build host): anything but exit 1.
env PKEXEC_UID=1000 bash "$BIN" --install --allow-metered >/dev/null 2>&1; got=$?
if ((got != 1)); then
    pass=$((pass + 1)); printf 'PASS  %-34s -> exit %s
' 'pkexec: --allow-metered accepted' "$got"
else
    fail=$((fail + 1)); printf 'FAIL  %-34s -> exit 1 (refused)
' 'pkexec: --allow-metered accepted'
fi
for bad in '--allow-metered' '--allow-metered --install' '--install --allow-metered --allow-metered' \
           '--install --allow-metered=1' '--install --allow-metered --config=/tmp/x' \
           '--install --data /tmp' '--json' '--check' '--install --root /mnt' '--install x'; do
    # shellcheck disable=SC2086
    expect_rc "pkexec: refused: $bad" 1 env PKEXEC_UID=1000 bash "$BIN" $bad
done
# The test hook never works through pkexec: the script runs normally (and refuses).
expect_rc 'pkexec: source-only hook ignored' 1 env PKEXEC_UID=1000 KIRI_HWDETECT_SOURCE_ONLY=1 bash "$BIN" --json

# The metered rule itself (functions loaded without running the script).
guard() {  # guard NAME WANT BYTES COST ALLOW
    local got
    got=$(KIRI_HWDETECT_SOURCE_ONLY=1 bash -c 'b=$1 x=$2 y=$3 z=$4; set --; source "$b"; metered_ok "$x" "$y" "$z"; echo $?' _ "$BIN" "$3" "$4" "$5")
    same "$1" "$got" "$2"
}
same() {  # same NAME GOT WANT: compare two strings
    if [[ $2 == "$3" ]]; then
        pass=$((pass + 1)); printf 'PASS  %-34s -> %s\n' "$1" "$2"
    else
        fail=$((fail + 1)); printf 'FAIL  %-34s -> got [%s], want [%s]\n' "$1" "$2" "$3"
    fi
}
guard 'metered: nothing to download'   0 0         metered 0
guard 'metered: unlimited'             0 280000000 unmetered 0
guard 'metered: paid, not allowed'     1 280000000 metered 0
guard 'metered: unknown, not allowed'  1 280000000 unknown 0
guard 'metered: paid, allowed'         0 280000000 metered 1
guard 'metered: unknown, allowed'      0 1         unknown 1
# Sizes from pacman -Sp (a fake pacman prints one size per package).
fakepac=$tmp/fakepac
printf '#!/bin/bash\nprintf "187000000\n93000000\n0\n"\n' > "$fakepac"; chmod +x "$fakepac"
got=$(KIRI_HWDETECT_SOURCE_ONLY=1 bash -c 'b=$1 f=$2; set --; source "$b"; PACMAN=("$f"); download_bytes nvidia-open-lts nvidia-utils' _ "$BIN" "$fakepac")
same 'metered: download size sums' "$got" 280000000
printf '#!/bin/bash\necho "error: target not found: x" >&2; exit 1\n' > "$fakepac"
got=$(KIRI_HWDETECT_SOURCE_ONLY=1 bash -c 'b=$1 f=$2; set --; source "$b"; PACMAN=("$f"); download_bytes x || echo none' _ "$BIN" "$fakepac")
same 'metered: unknown size' "$got" none
# The guard only applies through pkexec (the installer is never asked).
got=$(KIRI_HWDETECT_SOURCE_ONLY=1 bash -c 'b=$1; set --; source "$b"; MISSING=(a); metered_guard; echo $?' _ "$BIN")
same 'metered: not through pkexec' "$got" 0
# LACT: lactd.service is enabled in the target when lact is chosen.
mkdir -p "$tmp/lroot/usr/lib/systemd/system" "$tmp/lroot/etc/systemd/system"
printf '[Unit]\nDescription=x\n[Service]\nExecStart=/usr/bin/lact daemon\n[Install]\nWantedBy=multi-user.target\n' \
    > "$tmp/lroot/usr/lib/systemd/system/lactd.service"
KIRI_HWDETECT_SOURCE_ONLY=1 bash -c 'b=$1; r=$2; set --; source "$b"; ROOT=$r; OPTIONAL=(lact); enable_tools' _ "$BIN" "$tmp/lroot" >/dev/null 2>&1
[[ -L $tmp/lroot/etc/systemd/system/multi-user.target.wants/lactd.service ]] && got=yes || got=no
same 'lact: lactd.service enabled' "$got" yes
rm -f "$tmp/lroot/etc/systemd/system/multi-user.target.wants/lactd.service"
KIRI_HWDETECT_SOURCE_ONLY=1 bash -c 'b=$1; r=$2; set --; source "$b"; ROOT=$r; OPTIONAL=(vulkan-nouveau); enable_tools' _ "$BIN" "$tmp/lroot" >/dev/null 2>&1
[[ -e $tmp/lroot/etc/systemd/system/multi-user.target.wants/lactd.service ]] && got=yes || got=no
same 'no lact: lactd.service left alone' "$got" no
# The fallback dialog knows exit 11.
grep -q -- '--install --allow-metered' "$here/../kiri-hwdetect-gui" && same 'gui: handles 11' yes yes || same 'gui: handles 11' no yes

# --package-sets: the ISO's offline driver repo is filled from this list.
sets=$(bash "$BIN" --package-sets)
expect_rc '--package-sets' 0 bash "$BIN" --package-sets
same() {  # same NAME GOT WANT: compare two strings
    if [[ $2 == "$3" ]]; then
        pass=$((pass + 1)); printf 'PASS  %-34s -> %s
' "$1" "$2"
    else
        fail=$((fail + 1)); printf 'FAIL  %-34s -> got [%s], want [%s]
' "$1" "$2" "$3"
    fi
}
same '--package-sets: 5 sets' "$(wc -l <<<"$sets")" 5
same '--package-sets: open set' "$(sed -n 1p <<<"$sets")" "$OPEN $NS"
same '--package-sets: AMD tools' "$(sed -n 5p <<<"$sets")" 'lact'
same '--package-sets: 580 set' "$(sed -n 2p <<<"$sets")" "$L580"
t=$(tree nomulti); dev "$t" 0000:01:00.0 0x030000 0x10de 0x1e89
KIRI_PACMAN_CONF=$tmp/noml.conf expect 'RTX 2060, no [multilib]' "$t" 'nvidia-open-lts nvidia-utils nvidia-settings'
t=$(tree nomulti580); dev "$t" 0000:01:00.0 0x030000 0x10de 0x1b80
KIRI_PACMAN_CONF=$tmp/noml.conf expect 'GTX 1080, no [multilib]' "$t" 'nvidia-580xx-dkms nvidia-580xx-utils linux-lts-headers'

echo
echo "--- summary for GTX 970 + Intel:"
bash "$BIN" --sysfs "$tmp/gtx970i" --data "$DATA"
echo
echo "$pass passed, $fail failed"
((fail == 0))
