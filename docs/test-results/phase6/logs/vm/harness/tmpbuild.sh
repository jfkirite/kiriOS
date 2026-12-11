# TEST ONLY: quick build of the current pkgs/kiri-update (no check(); unit tests run separately)
# into a separate fixture repo www2/kiri12 (repo/test is not touched while K-tests run).
set -euo pipefail
X=~/kirios-vm/p6x; B=$X/build/ku; PROJ=/mnt/c/Users/Jay/Documents/KiriOS
export GNUPGHOME=~/kirios-work/test-gnupg
KEY="$(gpg --batch --with-colons --list-secret-keys | awk -F: '/^sec:/{w=1;next} w&&/^fpr:/{print $10; exit}')"
rm -rf $B; mkdir -p $B; cp -r $PROJ/pkgs/kiri-update/. $B/; rm -rf $B/__pycache__ $B/tests/__pycache__ $B/src $B/pkg
cd $B; PKGDEST=$B/out makepkg -f --nocheck --nodeps --skipchecksums 2>&1 | tail -5
R=$X/www/kiri12; rm -rf $R; mkdir -p $R
for f in $PROJ/repo/test/*.pkg.tar.zst; do b=$(basename $f); [[ $b == kiri-update-2* ]] && continue; ln -s $f $R/$b; ln -s $f.sig $R/$b.sig; done
cp $B/out/*.pkg.tar.zst $R/; for f in $R/kiri-update-2*.pkg.tar.zst; do gpg --batch --yes --detach-sign --no-armor --local-user "$KEY" $f; done
(cd $R && repo-add -q --sign --key "$KEY" kiri.db.tar.gz *.pkg.tar.zst >/dev/null 2>&1)
ls $R | grep kiri-update-2
