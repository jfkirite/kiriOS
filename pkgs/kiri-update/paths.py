"""Every path kiri-update touches, in one place.

Production code reads the attributes of ``P`` at call time. The unit tests call
``P.rebase(tmpdir)`` so the same code runs against a fake file system. There is
deliberately no environment variable for this: the root helper must never be
pointed at other files by its caller.
"""


class _Paths:
    def __init__(self):
        self.rebase("")

    def rebase(self, root: str = "") -> None:
        r = root.rstrip("/")
        self.root = r

        # State on @ (rolled back with the system, §4 "State").
        self.STATE_DIR = r + "/var/lib/kiri-update"
        self.STATE = self.STATE_DIR + "/state.json"
        self.PLAN = self.STATE_DIR + "/plan.json"
        self.PLAN_STALE = self.STATE_DIR + "/plan.stale"
        self.NOTIFY = self.STATE_DIR + "/notify"
        self.CONNECTIONS = self.STATE_DIR + "/connections.json"
        self.NEWS_DIR = self.STATE_DIR + "/news"
        self.NEWS_FEED = self.NEWS_DIR + "/arch-news.xml"
        self.NEWS_STATE = self.NEWS_DIR + "/state.json"
        self.SYNC_BAK = self.STATE_DIR + "/sync.bak"
        self.RESTORED = self.STATE_DIR + "/restored.json"
        self.RESTORED_ACK = self.STATE_DIR + "/restored-ack.json"

        # On @log: survives a rollback.
        self.LOG_DIR = r + "/var/log/kiri-update"
        self.JOURNAL = self.LOG_DIR + "/journal.json"
        self.LOGFILE = self.LOG_DIR + "/kiri-update.log"

        # tmpfs.
        self.RUN_DIR = r + "/run/kiri-update"
        self.LOCK = self.RUN_DIR + "/lock"
        self.PROGRESS = self.RUN_DIR + "/progress.json"
        self.RUNTIME_CONF = self.RUN_DIR + "/pacman.conf"          # "G" in the design
        self.BOOT_JSON = self.RUN_DIR + "/boot.json"
        self.STATUS = self.RUN_DIR + "/status.json"
        self.TOP = self.RUN_DIR + "/top"                           # top-level btrfs mount
        self.ARCHISO = r + "/run/archiso"
        self.MEDIA = r + "/run/media"

        # Staging dbpath "S" on @cache (never snapshotted or restored).
        self.STAGING = r + "/var/cache/kiri-update/db"
        self.S_SYNC = self.STAGING + "/sync"
        self.S_LOCAL = self.STAGING + "/local"
        self.S_LOCK = self.STAGING + "/db.lck"
        self.S_GNUPG = self.STAGING + "/gnupg"
        self.S_KEYRINGS = self.STAGING + "/keyrings"
        self.QUARANTINE = r + "/var/cache/kiri-update/quarantine"

        # pacman.
        self.PACMAN_CONF = r + "/etc/pacman.conf"
        self.PACMAN_DB = r + "/var/lib/pacman"
        self.PACMAN_SYNC = self.PACMAN_DB + "/sync"
        self.PACMAN_LOCAL = self.PACMAN_DB + "/local"
        self.PACMAN_LOCK = self.PACMAN_DB + "/db.lck"
        self.PACMAN_GNUPG = r + "/etc/pacman.d/gnupg"
        self.PKG_CACHE = r + "/var/cache/pacman/pkg"
        self.PACMAN_LOG = r + "/var/log/pacman.log"
        self.KEYRINGS_DIR = r + "/usr/share/pacman/keyrings"
        self.MIRRORLIST = r + "/etc/pacman.d/mirrorlist"

        # Boot.
        self.BOOT = r + "/boot"
        self.GRUB_DIR = self.BOOT + "/grub"
        self.GRUB_CFG = self.GRUB_DIR + "/grub.cfg"
        self.RECOVERY_CFG = self.GRUB_DIR + "/kiri-recovery.cfg"
        self.GRUB_BTRFS_CFG = self.GRUB_DIR + "/grub-btrfs.cfg"
        self.GRUB_BTRFS_SCRIPT = r + "/etc/grub.d/41_snapshots-btrfs"
        self.MODULES = r + "/usr/lib/modules"
        self.SNAPSHOTS = r + "/.snapshots"

        # Configuration.
        self.CONF = r + "/etc/kiri/update.conf"
        self.TEST_MODE = r + "/etc/kiri/update-test-mode"
        self.NONADMIN_MARKER = r + "/etc/kiri/update-nonadmin-install"
        self.NONADMIN_RULES_SRC = r + "/usr/share/kiri-update/49-kiri-update-nonadmin.rules"
        self.NONADMIN_RULES_DST = r + "/etc/polkit-1/rules.d/49-kiri-update-nonadmin.rules"
        self.LOCALE_CONF = r + "/etc/locale.conf"
        self.POLICY_REMEDIES = "usr/share/kiri-update-policy/remedies.json"   # path inside the package

        # Kernel interfaces.
        self.CMDLINE = r + "/proc/cmdline"
        self.PROC = r + "/proc"
        self.BOOT_ID = r + "/proc/sys/kernel/random/boot_id"
        self.POWER_SUPPLY = r + "/sys/class/power_supply"
        self.MOUNTINFO = r + "/proc/self/mountinfo"
        self.SYS_BLOCK = r + "/sys/class/block"                   # block devices by name
        self.SYS_DEV_BLOCK = r + "/sys/dev/block"                 # block devices by MAJ:MIN

        self.HELPER = "/usr/lib/kiri-update/kiri-update-helper"


P = _Paths()
