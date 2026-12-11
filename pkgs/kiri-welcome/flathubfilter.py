"""Flathub "verified apps only" switch (design §5.6, PLAN D4), pure helpers.

State: `flatpak remotes --system --columns=name,subset` (tab separated);
"verified" = the filter is on, "" or "-" = off [verified]. The switch runs
`flatpak remote-modify --system --subset=[verified] flathub` as the user:
flatpak-system-helper asks polkit (configure-remote, auth_admin_keep), which
asks for the administrator password even for wheel [verified 2026-12-09].
Then `flatpak update --appstream --system flathub` (no password; 36 MB the
first time on a new PC), skipped on metered or unknown connections.
"""


def parse(text):
    """'on' | 'off' | 'other' | 'missing'."""
    for line in (text or "").splitlines():
        cols = line.split("\t")
        if cols and cols[0].strip() == "flathub":
            sub = cols[1].strip() if len(cols) > 1 else ""
            if sub == "verified":
                return "on"
            if sub in ("", "-"):
                return "off"
            return "other"
    return "missing"


def args_for(on):
    return ["remote-modify", "--system", "--subset=verified" if on else "--subset=", "flathub"]


APPSTREAM_ARGS = ["update", "--appstream", "--system", "--noninteractive", "flathub"]
