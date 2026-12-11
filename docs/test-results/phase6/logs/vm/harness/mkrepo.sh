#!/bin/bash
# TEST ONLY: build fixture repos for the Phase 6 "other VM tests" under
# ~/kirios-vm/p6x/www/<name>/ (served by www2 at http://10.0.2.2:8091/<name>).
# Each repo = symlinks to every package of repo/test, except the ones replaced,
# plus fixture packages, with a kiri.db signed by the THROWAWAY test key.
set -euo pipefail
X=~/kirios-vm/p6x
B=$X/build
PROJ=/mnt/c/Users/Jay/Documents/KiriOS
export GNUPGHOME=~/kirios-work/test-gnupg
KEY="$(gpg --batch --with-colons --list-secret-keys | awk -F: '/^sec:/{w=1;next} w&&/^fpr:/{print $10; exit}')"
mkdir -p $B
sign() { gpg --batch --yes --detach-sign --no-armor --local-user "$KEY" "$1"; }

policy_pkg() {  # OUT REVIEWED PKGREL "EXTRA PROVIDES" [REMEDIES_JSON]
  local out=$1 rev=$2 rel=$3 prov=$4 rem=${5:-'[]'}
  local d=$B/pol-$rev-$rel; rm -rf $d; mkdir -p $d
  printf '%s\n' "$rem" > $d/remedies.json
  local extra=""; for p in $prov; do extra+=" '$p'"; done
  cat > $d/PKGBUILD <<P
# TEST ONLY fixture (Phase 6 VM tests)
_reviewed=$rev
pkgname=kiri-update-policy
pkgver=2026.12.09
pkgrel=$rel
pkgdesc='kiriOS TEST policy fixture'
arch=('any')
license=('GPL-3.0-or-later')
provides=("kiri-news-reviewed=\${_reviewed}"$extra)
source=('remedies.json')
sha256sums=('SKIP')
package() { install -Dm644 remedies.json "\${pkgdir}/usr/share/kiri-update-policy/remedies.json"; }
P
  (cd $d && PKGDEST=$out makepkg -f --nodeps >/dev/null 2>&1) || { echo "makepkg failed in $d"; exit 1; }
}
simple_pkg() {  # OUT NAME VER REL FILES...   (each FILE gets a line of text)
  local out=$1 n=$2 v=$3 r=$4; shift 4
  local d=$B/$n-$v-$r; rm -rf $d; mkdir -p $d
  local inst=""; for f in "$@"; do inst+="  install -Dm644 /dev/stdin \"\${pkgdir}$f\" <<< '$n $v-$r $f'
"; done
  cat > $d/PKGBUILD <<P
# TEST ONLY fixture (Phase 6 VM tests: remedy / file conflict)
pkgname=$n
pkgver=$v
pkgrel=$r
pkgdesc='kiriOS TEST fixture package'
arch=('any')
license=('GPL-3.0-or-later')
package() {
$inst}
P
  (cd $d && PKGDEST=$out makepkg -f --nodeps >/dev/null 2>&1) || { echo "makepkg failed in $d"; exit 1; }
}
mkrepo() {  # NAME: links to repo/test (minus kiri-update-policy unless KEEP_POLICY=1) ; fixtures built by caller into it
  local r=$X/www/$1; rm -rf $r; mkdir -p $r
  for f in $PROJ/repo/test/*.pkg.tar.zst; do
    b=$(basename $f)
    [[ "${KEEP_POLICY:-0}" != 1 && $b == kiri-update-policy-* ]] && continue
    ln -s $f $r/$b; ln -s $f.sig $r/$b.sig
  done
  echo $r
}
finish_repo() {  # NAME
  local r=$X/www/$1 f
  for f in $r/*.pkg.tar.zst; do [[ -L $f ]] || sign $f; done
  (cd $r && repo-add -q --sign --key "$KEY" kiri.db.tar.gz *.pkg.tar.zst >/dev/null 2>&1)
  rm -f $r/*.old $r/*.old.sig
  # pacman fetches kiri.db (symlink made by repo-add)
  ls $r | grep -c pkg.tar.zst$ | sed "s/^/$1: packages /"
}

r=$(mkrepo pol-feed); policy_pkg $r 20261209 2 ""; finish_repo pol-feed
r=$(mkrepo pol-bump); policy_pkg $r 20261212 3 ""; finish_repo pol-bump
r=$(mkrepo pol-slug); policy_pkg $r 20261209 4 "kiri-news-hold-kiri-test-item"; finish_repo pol-slug
r=$(mkrepo pol-sys);  policy_pkg $r 20261209 5 "kiri-hold-system"; finish_repo pol-sys
r=$(mkrepo pol-old);  policy_pkg $r 20261125 6 ""; finish_repo pol-old
# remedy fixtures
r=$(KEEP_POLICY=1 mkrepo rem1); simple_pkg $r kiri-test-a 1 1 /usr/share/kiri-test/conflict.txt
                                simple_pkg $r kiri-test-b 1 1 /usr/share/kiri-test/b.txt; finish_repo rem1
r=$(KEEP_POLICY=1 mkrepo rem2-nofix); simple_pkg $r kiri-test-a 1 1 /usr/share/kiri-test/conflict.txt
                                simple_pkg $r kiri-test-b 1 2 /usr/share/kiri-test/b.txt /usr/share/kiri-test/conflict.txt; finish_repo rem2-nofix
r=$(mkrepo rem2-fix); simple_pkg $r kiri-test-a 1 1 /usr/share/kiri-test/conflict.txt
                      simple_pkg $r kiri-test-b 1 2 /usr/share/kiri-test/b.txt /usr/share/kiri-test/conflict.txt
                      policy_pkg $r 20261209 7 "kiri-news-hold-kiri-test-conflict" '[{"news": "kiri-test-conflict", "status": "cleared-with-remedy", "ops": [{"op": "overwrite", "globs": ["/usr/share/kiri-test/conflict.txt"]}]}]'
                      finish_repo rem2-fix
ls $X/www
