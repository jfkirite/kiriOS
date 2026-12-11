"""The staging keyring $S/gnupg (design §4.3 step 2).

Downloads are verified against a copy of /etc/pacman.d/gnupg, never against the
real keyring, so the download step can't import keys into @.

* `auto-key-locate local` / `no-auto-key-retrieve` do NOT stop libalpm's key
  lookups [refuted 2026-12-09]; `no-autostart` in gpg.conf plus killing dirmngr
  before every -Sw does: a missing key then fails with "required key missing
  from keyring" and no network fetch.
* `$S/gnupg` holds the local master secret key: 0700 root.
* New keyring packages are populated into it in a private mount namespace with
  their keyring files bind-mounted over /usr/share/pacman/keyrings (pacman-key
  has no option for another keyring directory). populate needs gpg-agent, which
  no-autostart blocks, so it is launched explicitly and killed afterwards.
"""

import os
import shutil

from .paths import P
from . import util


def _gpgconf(*args):
    return util.run(["gpgconf", "--homedir", P.S_GNUPG] + list(args), timeout=60)


def kill_daemons() -> None:
    _gpgconf("--kill", "dirmngr")
    _gpgconf("--kill", "gpg-agent")


def _set_no_autostart(on: bool) -> None:
    conf = os.path.join(P.S_GNUPG, "gpg.conf")
    try:
        with open(conf, encoding="utf-8") as f:
            lines = [ln for ln in f.read().splitlines() if ln.strip() != "no-autostart"]
    except FileNotFoundError:
        lines = []
    if on:
        lines.append("no-autostart")
    util.atomic_write_text(conf, "\n".join(lines) + "\n", 0o600)


def prepare() -> None:
    """Fresh copy of the real keyring (sockets excluded) with no-autostart."""
    if os.path.isdir(P.S_GNUPG):
        kill_daemons()
        shutil.rmtree(P.S_GNUPG)
    shutil.copytree(P.PACMAN_GNUPG, P.S_GNUPG, symlinks=True,
                    ignore=shutil.ignore_patterns("S.*", "*.lock", ".#*"))
    os.chmod(P.S_GNUPG, 0o700)
    _set_no_autostart(True)
    kill_daemons()


def extract_keyrings(pkg_files) -> None:
    """$S/keyrings = the host's keyring files, overlaid with the ones in the
    downloaded keyring packages."""
    if os.path.isdir(P.S_KEYRINGS):
        shutil.rmtree(P.S_KEYRINGS)
    shutil.copytree(P.KEYRINGS_DIR, P.S_KEYRINGS)
    for f in pkg_files:
        r = util.run(["bsdtar", "-xf", f, "-C", P.S_KEYRINGS, "--strip-components", "4",
                      "usr/share/pacman/keyrings"], timeout=120)
        if r.returncode != 0:
            util.log("could not extract keyrings from %s: %s" % (f, r.stderr.strip()))


def populate() -> bool:
    """pacman-key --populate into $S/gnupg using $S/keyrings (private mount ns)."""
    _gpgconf("--launch", "gpg-agent")
    try:
        r = util.run(["unshare", "-m", "sh", "-c",
                      'mount --make-rprivate / && mount --bind "$1" "$2" && '
                      'exec pacman-key --gpgdir "$3" --populate',
                      "sh", P.S_KEYRINGS, P.KEYRINGS_DIR, P.S_GNUPG], timeout=600)
    finally:
        kill_daemons()
    if r.returncode != 0:
        util.log("staging populate failed: %s" % r.stderr.strip()[-2000:])
    return r.returncode == 0


def wkd_refresh() -> bool:
    """"Keys out of date" -> Try again: archlinux-keyring-wkd-sync against
    $S/gnupg only. It finds its keyring with `pacman-conf GPGDir`, so a tiny
    pacman.conf naming $S/gnupg is bind-mounted over /etc/pacman.conf in a
    private mount namespace. no-autostart is lifted for this step alone (it
    needs dirmngr), then restored and dirmngr killed."""
    conf = os.path.join(P.RUN_DIR, "wkd-pacman.conf")
    util.atomic_write_text(conf, "[options]\nGPGDir = %s\n" % P.S_GNUPG, 0o644)
    _set_no_autostart(False)
    try:
        r = util.run(["unshare", "-m", "sh", "-c",
                      'mount --make-rprivate / && mount --bind "$1" "$2" && '
                      'exec /usr/bin/archlinux-keyring-wkd-sync',
                      "sh", conf, P.PACMAN_CONF], timeout=1800)
    finally:
        _set_no_autostart(True)
        kill_daemons()
        util.remove(conf)
    util.log("staging WKD refresh exit %d" % r.returncode)
    return r.returncode == 0
