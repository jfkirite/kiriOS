"""The only sentences root shows itself (design §3, "Strings outside the GUI").

The helper runs with LC_ALL=C, so for the systemd-inhibit --why text (shown in
Plasma's logout dialog) it picks the system language from /etc/locale.conf.
Everything else is returned as codes and translated by the GUI.
"""

import gettext

from .paths import P

DOMAIN = "kiri-update"
LOCALEDIR = "/usr/share/locale"


def system_language() -> str:
    try:
        with open(P.LOCALE_CONF, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("LANG="):
                    return line.split("=", 1)[1].strip().strip('"\'')
    except OSError:
        pass
    return "C"


def translator():
    lang = system_language()
    langs = [lang, lang.split(".")[0], lang.split("_")[0]]
    return gettext.translation(DOMAIN, LOCALEDIR, languages=langs, fallback=True)


def inhibit_why() -> str:
    _ = translator().gettext
    return _("Installing updates. Do not switch off the computer.")
