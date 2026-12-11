# TEST ONLY: does pacman --overwrite override a conflict with a file owned by another installed package?
set -u
W=~/kirios-vm/p6x/www; R=$(mktemp -d); mkdir -p $R/var/lib/pacman
P="sudo pacman --gpgdir /etc/pacman.d/gnupg --root $R --dbpath $R/var/lib/pacman --noconfirm --noscriptlet --nodeps --nodeps --disable-sandbox --config /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6/nosig.conf -U"
$P $W/rem1/kiri-test-a-1-1-any.pkg.tar.zst $W/rem1/kiri-test-b-1-1-any.pkg.tar.zst 2>&1 | grep -v '^warning' | tail -2
echo "== without overwrite"; $P $W/rem2-nofix/kiri-test-b-1-2-any.pkg.tar.zst 2>&1 | tail -3
echo "== with --overwrite $R/usr/share/kiri-test/conflict.txt"; $P --overwrite $R/usr/share/kiri-test/conflict.txt $W/rem2-nofix/kiri-test-b-1-2-any.pkg.tar.zst 2>&1 | tail -3
echo "== unowned-file case"; sudo rm -rf $R; R=$(mktemp -d); mkdir -p $R/var/lib/pacman $R/usr/share/kiri-test; echo x | sudo tee $R/usr/share/kiri-test/conflict.txt >/dev/null
P="sudo pacman --gpgdir /etc/pacman.d/gnupg --root $R --dbpath $R/var/lib/pacman --noconfirm --noscriptlet --nodeps --nodeps --disable-sandbox --config /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6/nosig.conf -U"
$P $W/rem2-nofix/kiri-test-b-1-2-any.pkg.tar.zst 2>&1 | tail -2
$P --overwrite $R/usr/share/kiri-test/conflict.txt $W/rem2-nofix/kiri-test-b-1-2-any.pkg.tar.zst 2>&1 | tail -2
sudo rm -rf $R
