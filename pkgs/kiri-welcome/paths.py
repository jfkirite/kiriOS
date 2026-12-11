"""Where kiri-welcome reads system facts and its data files.

Production code reads the attributes of ``P`` at call time. Tests point them at
a fake root with ``P.rebase(dir)``. The environment override
KIRI_WELCOME_TEST=1 + KIRI_WELCOME_ROOT=<dir> (used to render the window with
fixture files) is ignored when the process runs as root (design §15 A12).
"""

import os


class _Paths:
    def __init__(self):
        self.rebase("")

    def rebase(self, root="", data=None):
        r = root.rstrip("/")
        self.root = r
        self.DATA = data or (r + "/usr/share/kiri-welcome" if r else "/usr/share/kiri-welcome")
        self.ARCHISO = r + "/run/archiso"
        self.INSTALL_LAUNCHER = r + "/usr/bin/kiri-install-launcher"
        self.LOCALTIME = r + "/etc/localtime"
        self.LOCALE_CONF = r + "/etc/locale.conf"
        self.ZONEINFO = r + "/usr/share/zoneinfo"
        self.PROC = r + "/proc"
        self.MOUNTINFO = r + "/proc/self/mountinfo"
        self.OS_RELEASE = r + "/etc/os-release"
        self.GUIDE = r + "/usr/share/doc/kirios/user-guide.html"
        self.FLATPAK_DIR = r + "/var/lib/flatpak"
        self.SNAPPER_ROOT = r + "/etc/snapper/configs/root"
        self.PCI_IDS = r + "/usr/share/hwdata/pci.ids"
        self.APPLICATIONS = r + "/usr/share/applications"


P = _Paths()


def test_override_allowed(euid=None, env=None):
    """The fixture override works only for a normal user (never for root)."""
    euid = os.geteuid() if euid is None else euid
    env = os.environ if env is None else env
    return euid != 0 and env.get("KIRI_WELCOME_TEST") == "1"


def apply_test_override(euid=None, env=None):
    env = os.environ if env is None else env
    if test_override_allowed(euid, env) and env.get("KIRI_WELCOME_ROOT"):
        P.rebase(env["KIRI_WELCOME_ROOT"], env.get("KIRI_WELCOME_DATA"))
        return True
    return False


def config_home():
    return os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
