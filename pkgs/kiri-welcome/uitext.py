"""Texts of the welcome window that are built from data (design §12).

gettext domain kiri-welcome, ready for a Cook Islands Maori translation (code
rar) by a native speaker; never machine translation. Sentences with numbers,
names or choices live here, as whole sentences with named {placeholders}
(no pieces glued together, no f-strings inside _()); plain fixed sentences
are written where they are shown (uiwindow.py), like kiri-update. Both files
are in po/kiri-welcome.pot. Sizes come from kiri-update's own size() so a
size looks and is translated the same in both programs.

No Qt here, so the unit tests can check texts without a display.
"""

import gettext as _gettext

DOMAIN = "kiri-welcome"
LOCALEDIR = "/usr/share/locale"

_t = _gettext.NullTranslations()


def use_translations(translations=None, languages=None, localedir=LOCALEDIR):
    """The catalogue for the user's language: LANGUAGE (for example rar:en_NZ,
    design §12), LC_ALL, LC_MESSAGES, LANG; or an explicit one (tests)."""
    global _t
    if translations is None:
        translations = _gettext.translation(DOMAIN, localedir, languages=languages,
                                            fallback=True)
    _t = translations


def _(s):
    return _t.gettext(s)


def N_(s):
    return s


def ngettext(singular, plural, n):
    return _t.ngettext(singular, plural, n)


def pgettext(context, s):
    """A msgid with a context (msgctxt), for a word that is translated differently
    in two places (for example "Open" as a drive's state and as a button)."""
    return _t.pgettext(context, s)


def mn(text: str) -> str:
    """Label text for a button, check box, radio button or menu action. Qt reads
    one '&' as a keyboard-mnemonic marker and hides it ("Date & Time" became
    "Date  Time"); '&&' shows one '&'. Use it for every such label (a test checks)."""
    return text.replace("&", "&&")


def data(s):
    """A msgid from a data file (apps.json, countries.json, printers.json),
    extracted by po/update-pot.sh."""
    return _t.gettext(s) if s else s


# ---- sizes: kiri-update's words (one look, one translation) -----------------------------

def _plain_size(n):
    n = max(0, int(n or 0))
    if n < 1000 * 1000:
        return _("less than 1 MB") if n else "0 MB"
    if n < 1000 ** 3:
        return "%d MB" % round(n / 1e6)
    return "%.1f GB" % (n / 1e9)


def size(nbytes):
    try:
        from kiri_update import uitext as ku
        return ku.size(nbytes)
    except ImportError:          # pragma: no cover (kiri-update is a depend)
        return _plain_size(nbytes)


def about_size(nbytes):
    try:
        from kiri_update import uitext as ku
        return ku.about_size(nbytes)
    except ImportError:          # pragma: no cover
        return _plain_size(nbytes)


def format_number(x, decimals=0):
    try:
        from kiri_update import uitext as ku
        return ku.format_number(x, decimals)
    except ImportError:          # pragma: no cover
        return ("{:,.%df}" % decimals).format(x)


# ---- apps (§6) ---------------------------------------------------------------------------

def app_confirm(name, download, installed):
    return _("Install {app}? Download: up to {download} (less if you already have other "
             "apps). Space needed: up to {space}.").format(app=name, download=size(download),
                                                           space=size(installed))


def app_paid(cost, download):
    if cost == "metered":
        return _("You are on mobile data or a hotspot. Downloading up to {size} could cost "
                 "money.").format(size=size(download))
    return _("kiriOS doesn't know if this connection costs money. Downloading up to {size} "
             "could cost money.").format(size=size(download))


def app_downloading(name, done, total):
    return _("Downloading {app}… {done} of up to {total}").format(
        app=name, done=size(done), total=size(total))


def app_done(name, category):
    return _("{app} is installed. You'll find it in the menu under {category}.").format(
        app=name, category=data(category))


def app_space(name, installed, free):
    """The same "up to" number as the confirm page, plus the 1 GB reserve, explained."""
    return _("{app} needs up to {space}, and kiriOS keeps 1 GB free so the computer keeps "
             "working. Only {free} is free now. Free up space first, then try "
             "again.").format(app=name, space=size(installed), free=size(free or 0))


def app_error(code):
    return {
        "no-space": _("There isn't enough free space. Nothing more was installed."),
        "network": _("The internet connection was lost. What's already downloaded is kept, "
                     "so trying again later costs less."),
        "cancelled": _("You stopped the download. What's already downloaded is kept."),
        "not-authorised": _("The administrator password was not given. Nothing was "
                            "installed."),
        "not-available": _("This app is not available right now. Nothing was installed."),
        "installed": _("This app is already installed."),
    }.get(code, _("The app could not be installed. Nothing was changed. Try again later."))


# ---- graphics (§5.5) -----------------------------------------------------------------------

def driver_text(driver):
    return {
        "none": _("The built-in drivers. Nothing extra is needed."),
        "nvidia-open": _("NVIDIA's driver for modern cards."),
        "nvidia-580xx": _("NVIDIA's 580 driver for GTX 900 and 1000 series cards."),
        "nouveau": _("The built-in open driver (nouveau). NVIDIA no longer makes a driver "
                     "for this card."),
        "keep": _("This NVIDIA card is not in kiriOS's list, so the graphics setup is left "
                  "as it is. If the screen works, nothing needs to be done."),
    }.get(driver, _("The built-in drivers. Nothing extra is needed."))


def gpu_line(kind, maker=None, description=""):
    """One line per graphics card in plain words (graphics.plain_kind gives kind).
    The PCI ids stay in "Details for IT support". Returns (text, is_data): the
    Intel, AMD and NVIDIA lines are kiri-hwdetect's own words (not translated)."""
    if kind == "vm":
        return _("Graphics: virtual machine display"), False
    if kind == "other":
        if maker:
            return _("Graphics card made by {maker} – no extra driver needed").format(
                maker=maker), False
        return _("Graphics card – no extra driver needed"), False
    return description, True


def driver_download(nbytes):
    if not nbytes:
        return _("No download needed: everything is already on this computer.")
    return _("Download: about {size}.").format(size=size(nbytes))


def driver_confirm(nbytes, wheel):
    if nbytes:
        first = _("Download: about {size}. Keep the computer switched on. It must restart "
                  "afterwards.").format(size=size(nbytes))
    else:
        first = _("No download needed. Keep the computer switched on. It must restart "
                  "afterwards.")
    return first, _("An administrator password will be asked for.")


def driver_paid(cost, nbytes):
    if cost == "metered":
        return _("You are on mobile data or a hotspot. Downloading about {size} could cost "
                 "money.").format(size=size(nbytes))
    return _("kiriOS doesn't know if this connection costs money. Downloading about {size} "
             "could cost money.").format(size=size(nbytes))


def driver_space(need, free):
    return _("The driver needs {need} of free space and only {free} is free.").format(
        need=size(need), free=size(free or 0))


def battery_low(percent, reason=None):
    if reason == "unknown":
        # kiri-update's words (uitext._REASONS["battery", "unknown"]).
        return _("kiriOS can't tell whether the charger is plugged in. Please plug it in and "
                 "try again.")
    if percent is None:
        return _("The computer is running on its battery. Plug in the charger first.")
    return _("The battery is at {percent} %. Plug in the charger first.").format(
        percent=format_number(percent))


# ---- country (§7) --------------------------------------------------------------------------

def time_zone_line(zone_name, offset):
    # TRANSLATORS: {zone} is a place name, {offset} is like "UTC−10".
    return _("Time zone: {zone} ({offset})").format(zone=zone_name, offset=offset)


def preview_line(time, date, money, paper):
    return _("Time {time} · Date {date} · Money {money} · Paper {paper}").format(
        time=time, date=date, money=money, paper=paper)


def first_country_line(country, time, zone_name):
    return _("Country: {country} · Time now: {time} ({zone} time)").format(
        country=country, time=time, zone=zone_name)


def first_formats_line(date, money, paper):
    return _("Dates look like {date} · Money looks like {money} · Paper: {paper}").format(
        date=date, money=money, paper=paper)


def second_choice(language):
    return _("Use {language} for dates, numbers and money (the desktop stays in "
             "English)").format(language=language)


def summary_zone(zone_name, offset):
    return _("Clock: {zone} ({offset})").format(zone=zone_name, offset=offset)


def summary_formats(language):
    return _("Dates, numbers and money: {language}").format(language=language)


def summary_language(language):
    return _("Language of the desktop: {language}").format(language=language)


# ---- Windows drives (§8) ---------------------------------------------------------------

def drive_title(label, size_text):
    if label:
        return _("{label} ({size})").format(label=label, size=size_text)
    return _("Windows drive ({size})").format(size=size_text)


def drive_state(state):
    # TRANSLATORS: the state of a drive ("Open" = it is open now), not the
    # button "Open" (a verb), which has no context.
    return {"closed": pgettext("drive state", "Not open"),
            "read-only": pgettext("drive state", "Open, read-only"),
            "open": pgettext("drive state", "Open")}.get(state,
                                                          pgettext("drive state", "Not open"))


# ---- first run, step 4 (§4.1) ------------------------------------------------------------

def updates_line(kind, nbytes):
    if kind == "uptodate":
        return _("Updates: this computer is up to date.")
    if kind == "ready":
        if nbytes:
            return _("Updates are ready, {size} to download.").format(size=about_size(nbytes))
        return _("Updates are downloaded and ready to install.")
    if kind == "never":
        return _("Updates: not checked yet. Open Updates when you are on an unlimited "
                 "connection.")
    if kind == "attention":
        return _("Updates need your attention.")
    return _("Couldn't read the update status.")


# ---- the polkit message of kiri-hwdetect (gettext-domain kiri-welcome) -------------------
# TRANSLATORS: polkit, action org.kirios.hwdetect.install (description)
POLKIT_DESCRIPTION = N_("Install the graphics driver")
# TRANSLATORS: polkit, action org.kirios.hwdetect.install (message)
POLKIT_MESSAGE = N_("Installing a graphics driver changes the system. Please enter the "
                    "administrator password.")
# The menu entries (Name and Comment of the .desktop files), for translators.
DESKTOP = (N_("Welcome to kiriOS"),
           N_("Printers, apps, video calls, shared folders, Windows drives and more"),
           N_("Check my graphics driver"),
           N_("Find the graphics card and install the right driver for it"))
