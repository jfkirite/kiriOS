"""kiri-update: ask-first, low-data updates that survive a power cut.

Root-side backend for kiriOS (docs/PHASE6-DESIGN.md). Installed to
/usr/lib/kiri-update/kiri_update/, outside site-packages, so a Python minor
version bump never strands it (design §2.1).

Module map (design section in brackets):
  paths        every file path in one place (tests rebase them into a temp dir)
  util         atomic writes, command runner (LC_ALL=C), logging
  codes        exit codes / result codes the GUI turns into text (§3)
  i18n         the few strings root shows itself (systemd-inhibit --why)
  config       /etc/kiri/update.conf, allow-listed settings (§5, §9)
  journal      /var/log/kiri-update/journal.json, the install state machine (§4.4)
  state        state.json, plan.json, notify, published status (§4)
  locks        our flock, pacman's db.lck rules (§4 "Locks")
  bootmode     boot mode from /proc/cmdline (§4.1 step 7, §4.7)
  testpause    KIRI_UPDATE_TEST_PAUSE pause points for the K-tests (§12)
  net          NetworkManager cost, saved answers, autocheck rule (§5)
  power        UPower battery rule (§4.1 step 5)
  pacmanparse  parsers for pacman output and sync databases
  plan         plan maths: sizes, disk rule, restart and keyring rules (§4.2)
  disk         free space, sparse kernels (§4.1 steps 6, 8)
  preflight    the checks every stage runs (§4.1)
  keyring      staging keyring in $S/gnupg (§4.3 step 2)
  conflicts    prepare-only pyalpm transaction (§4.2)
  policy       kiri-update-policy from the [kiri] repo, remedies (§2.2, §4.4)
  news         Arch news feed and the news gate (§4.6)
  lan          office cache client, runtime pacman.conf G (§6)
  check, download, install, finish, apps, boot, restore   the stages (§4.2-4.7, §8.3)
  snapper      snapper wrappers and info.xml parsing
  grubrecovery /boot/grub/kiri-recovery.cfg (§8.2)
  usb          update from / to a USB stick (§7)
  mirrors      "Find a faster download server" (§1 table, never --sort rate)
  space        "Free up space" (§4.8)
  helper       /usr/lib/kiri-update/kiri-update-helper verbs
  admin        /usr/lib/kiri-update/kiri-update-admin (pkexec) verbs
"""

VERSION = "2026.12.09"
