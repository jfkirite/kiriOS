# shellcheck shell=bash
# Shared check: a pacman.conf may use Arch Linux's own repositories only, with
# signatures required. kiriOS never builds with CachyOS, [kiri] or any other repo
# (docs/CACHYOS-POLICY.md, CLAUDE.md rule 7). The one exception is the ISO build,
# which also installs our own signed [kiri] packages: see check_iso_build_conf.
#
#   source scripts/lib/arch-only.sh
#   check_arch_only [/etc/pacman.conf]      # prints a reason and returns 1 if not
#   check_iso_build_conf <pacman.conf>      # ISO build only: Arch + a final [kiri]
#
# pacman-conf resolves Include files and defaults, so a repo or SigLevel hidden in
# an included file is caught too.

ARCH_ONLY_REPOS=(core extra multilib)

check_arch_only() {
    local conf="${1:-/etc/pacman.conf}" r sl repos
    command -v pacman-conf >/dev/null || { echo "pacman-conf missing (package pacman)"; return 1; }
    repos="$(pacman-conf --config "${conf}" --repo-list 2>&1)" \
        || { echo "${conf}: pacman-conf cannot read it: ${repos}"; return 1; }
    [[ -n "${repos}" ]] || { echo "${conf}: no repositories configured"; return 1; }
    sl="$(pacman-conf --config "${conf}" SigLevel | tr '\n' ' ')"
    [[ "${sl}" == *Required* && "${sl}" != *TrustAll* && "${sl}" != *Never* ]] \
        || { echo "${conf}: global SigLevel must require signatures (got: ${sl})"; return 1; }
    while read -r r; do
        printf '%s\n' "${ARCH_ONLY_REPOS[@]}" | grep -qxF -- "${r}" \
            || { echo "${conf}: non-Arch repository [${r}]; only ${ARCH_ONLY_REPOS[*]} are allowed"; return 1; }
        sl="$(pacman-conf --config "${conf}" --repo "${r}" SigLevel | tr '\n' ' ')"
        [[ "${sl}" != *Never* && "${sl}" != *TrustAll* && "${sl}" != *PackageOptional* ]] \
            || { echo "${conf}: [${r}] weakens signature checks (SigLevel: ${sl})"; return 1; }
    done <<<"${repos}"
}

# ISO build-time check (Phase 4, docs/PHASE4-DESIGN.md "[kiri] at ISO build time").
# mkarchiso installs the live system from the profile's pacman.conf, which must
# also reach our own [kiri] packages. Exactly one extra repository is allowed:
#   - it is called [kiri] and is the LAST repository, so pacman always prefers
#     an Arch package over a [kiri] package with the same name;
#   - packages AND the database must be signed (no Optional, Never or TrustAll),
#     so a tampered local repo is refused;
#   - its servers are local file:// paths only (build-iso.sh writes them in), so
#     the build never downloads kiriOS packages from somewhere unexpected.
# The other repositories must pass the same rules as check_arch_only.
#
#   check_iso_build_conf <staged pacman.conf>   # prints a reason and returns 1 if not
check_iso_build_conf() {
    local conf="$1" r s sl repos last srv
    command -v pacman-conf >/dev/null || { echo "pacman-conf missing (package pacman)"; return 1; }
    [[ -n "${conf}" && -f "${conf}" ]] || { echo "${conf:-<none>}: no such file"; return 1; }
    repos="$(pacman-conf --config "${conf}" --repo-list 2>&1)" \
        || { echo "${conf}: pacman-conf cannot read it: ${repos}"; return 1; }
    [[ -n "${repos}" ]] || { echo "${conf}: no repositories configured"; return 1; }
    sl="$(pacman-conf --config "${conf}" SigLevel | tr '\n' ' ')"
    [[ "${sl}" == *Required* && "${sl}" != *TrustAll* && "${sl}" != *Never* ]] \
        || { echo "${conf}: global SigLevel must require signatures (got: ${sl})"; return 1; }
    grep -qxF kiri <<<"${repos}" || { echo "${conf}: no [kiri] repository (build-iso.sh needs it last)"; return 1; }
    last="$(tail -n1 <<<"${repos}")"
    [[ "${last}" == kiri ]] \
        || { echo "${conf}: [kiri] must be the last repository (last is [${last}])"; return 1; }
    # pacman-conf lists each repository name once, so [kiri] appears only here.
    while read -r r; do
        if [[ "${r}" == kiri ]]; then
            sl="$(pacman-conf --config "${conf}" --repo kiri SigLevel | tr '\n' ' ')"
            [[ "${sl}" == *PackageRequired* && "${sl}" == *DatabaseRequired* \
               && "${sl}" != *Optional* && "${sl}" != *Never* && "${sl}" != *TrustAll* ]] \
                || { echo "${conf}: [kiri] must require package and database signatures (SigLevel = Required DatabaseRequired; got: ${sl})"; return 1; }
            srv="$(pacman-conf --config "${conf}" --repo kiri Server)"
            [[ -n "${srv}" ]] || { echo "${conf}: [kiri] has no Server"; return 1; }
            while read -r s; do
                [[ "${s}" == file:///* ]] \
                    || { echo "${conf}: [kiri] server must be a local file:// path at ISO build time (got: ${s})"; return 1; }
            done <<<"${srv}"
            continue
        fi
        printf '%s\n' "${ARCH_ONLY_REPOS[@]}" | grep -qxF -- "${r}" \
            || { echo "${conf}: non-Arch repository [${r}]; only ${ARCH_ONLY_REPOS[*]} and a final [kiri] are allowed"; return 1; }
        sl="$(pacman-conf --config "${conf}" --repo "${r}" SigLevel | tr '\n' ' ')"
        [[ "${sl}" != *Never* && "${sl}" != *TrustAll* && "${sl}" != *PackageOptional* ]] \
            || { echo "${conf}: [${r}] weakens signature checks (SigLevel: ${sl})"; return 1; }
    done <<<"${repos}"
}

# Arch's own [multilib] repo (official, signed) is used since 2026-12-10 (native
# Steam, 32-bit NVIDIA drivers). The builder's /etc/pacman.conf is never edited:
# build scripts use a staged copy with [multilib] appended after [extra].
#   stage_multilib_conf <src pacman.conf> <dst>
stage_multilib_conf() {
    local src="$1" dst="$2"
    cp -- "${src}" "${dst}"
    if ! pacman-conf --config "${dst}" --repo-list | grep -qxF multilib; then
        printf '\n# Added by kiriOS build scripts (official Arch repo).\n[multilib]\nInclude = /etc/pacman.d/mirrorlist\n' >> "${dst}"
    fi
}
