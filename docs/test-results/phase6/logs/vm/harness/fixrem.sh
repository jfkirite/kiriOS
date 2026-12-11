# TEST ONLY: rem2-fix must carry the SAME kiri-test-a/b files as rem2-nofix (a repo never
# rebuilds a file under the same name); re-add and re-sign its db.
set -euo pipefail
export GNUPGHOME=~/kirios-work/test-gnupg
KEY="$(gpg --batch --with-colons --list-secret-keys | awk -F: '/^sec:/{w=1;next} w&&/^fpr:/{print $10; exit}')"
W=~/kirios-vm/p6x/www
for f in kiri-test-a-1-1-any.pkg.tar.zst kiri-test-b-1-2-any.pkg.tar.zst; do cp -f $W/rem2-nofix/$f $W/rem2-nofix/$f.sig $W/rem2-fix/; done
cd $W/rem2-fix; rm -f kiri.db* kiri.files*; repo-add -q --sign --key "$KEY" kiri.db.tar.gz *.pkg.tar.zst >/dev/null 2>&1; rm -f *.old *.old.sig
sha256sum $W/rem2-nofix/kiri-test-b-1-2-any.pkg.tar.zst $W/rem2-fix/kiri-test-b-1-2-any.pkg.tar.zst; ls
