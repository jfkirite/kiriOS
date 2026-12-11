"""Every sentence the updater window and tray show (design §3).

The root helper never builds sentences: it returns codes, numbers, names and
ISO dates. This module turns them into plain English through gettext (domain
kiri-update), ready for a Cook Islands Maori translation by a native speaker
(never machine translation). Anything with a count uses ngettext; numbers,
sizes and dates are formatted with the user's locale (the window plugs in
QLocale; without Qt plain Python formatting is used).

No Qt here, so the unit tests can check the messages without a display.
Placeholders are always named ({size}, {n}) so translators can move them.
"""

import datetime as _dt
import gettext as _gettext

from .codes import EXIT

DOMAIN = "kiri-update"
LOCALEDIR = "/usr/share/locale"

_t = _gettext.NullTranslations()


def use_translations(translations=None, languages=None, localedir=LOCALEDIR):
    """Install the catalogue: an explicit translations object (tests) or the
    one for the user's language (LANGUAGE, LC_ALL, LC_MESSAGES, LANG)."""
    global _t
    if translations is None:
        translations = _gettext.translation(DOMAIN, localedir, languages=languages,
                                            fallback=True)
    _t = translations


def _(s: str) -> str:
    return _t.gettext(s)


def N_(s: str) -> str:
    """Mark a string for translation without translating it yet."""
    return s


def ngettext(singular: str, plural: str, n: int) -> str:
    return _t.ngettext(singular, plural, n)


# ---- numbers, sizes, dates -------------------------------------------------------

def mn(text: str) -> str:
    """Label text for a button, check box, radio button or menu action. Qt reads
    one '&' as a keyboard-mnemonic marker and hides it ("Date & Time" became
    "Date  Time"); '&&' shows one '&'. Use it for every such label (a test checks)."""
    return text.replace("&", "&&")


def _plain_number(x, decimals=0):
    return ("{:,.%df}" % decimals).format(x)


def _plain_date(d, fmt):
    return d.strftime("%A %-d %B") if fmt == "day" else d.strftime("%A %-d %B, %H:%M")


# The window replaces these with QLocale-based versions.
format_number = _plain_number
format_date = _plain_date

MB = 1000 * 1000
GB = 1000 * MB


def size(nbytes) -> str:
    """"450 MB", "1.2 GB", "less than 1 MB". Decimal units, like the phone
    company's data bill."""
    n = max(0, int(nbytes or 0))
    if n == 0:
        return _("0 MB")
    if n < MB:
        return _("less than 1 MB")
    if n < GB:
        return _("{mb} MB").format(mb=format_number(round(n / MB)))
    return _("{gb} GB").format(gb=format_number(n / GB, 1))


def about_size(nbytes) -> str:
    return _("about {size}").format(size=size(nbytes))


def parse_when(value):
    """An ISO date/time, a snapper date ("2026-12-09 10:14:00", UTC) or None."""
    if not value:
        return None
    if isinstance(value, _dt.datetime):
        d = value
    else:
        s = str(value).strip().replace(" ", "T", 1)
        try:
            d = _dt.datetime.fromisoformat(s)
        except ValueError:
            try:
                return _dt.datetime.combine(_dt.date.fromisoformat(s[:10]), _dt.time())
            except ValueError:
                return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=_dt.timezone.utc)
    return d.astimezone()        # the computer's local time zone


def day(value) -> str:
    """"Tuesday 9 December"."""
    d = parse_when(value)
    return format_date(d, "day") if d else _("an unknown day")


def day_time(value) -> str:
    """"Tuesday 9 December, 10:14"."""
    d = parse_when(value)
    return format_date(d, "day-time") if d else _("an unknown time")


# ---- connection --------------------------------------------------------------------

def cost_label(cost) -> str:
    return {"unmetered": _("unlimited"),
            "metered": _("mobile data or pay per MB")}.get(cost, _("not known yet"))


def connection_line(net) -> str:
    if not net or not net.get("uuid"):
        return _("Not connected to the internet")
    name = net.get("name") or _("this connection")
    return _("Connected to: {name} ({cost})").format(name=name, cost=cost_label(net.get("cost")))


# ---- results: every code in codes.py ---------------------------------------------------

# code -> (title, message). The message may use the placeholders filled in by
# result_text() from the helper's detail.
_RESULTS = {
    "ok": (N_("Done"), N_("Everything went well.")),
    "skip": (N_("Nothing to do"),
             N_("The automatic check was skipped. Nothing was downloaded.")),
    "usage": (N_("Something went wrong"),
              N_("The updater was started in a way it does not understand. Nothing was "
                 "changed. Please tell IT support.")),
    "internal": (N_("Something went wrong"),
                 N_("The updater stopped because of an unexpected problem. Please tell IT "
                    "support and show them the details.")),
    "not-root": (N_("Something went wrong"),
                 N_("The system part of the updater did not get the rights it needs. Nothing "
                    "was changed. Please tell IT support.")),
    "no-invocation-id": (N_("Something went wrong"),
                         N_("The system part of the updater can only be started from the "
                            "Updates window. Nothing was changed.")),
    "live-session": (N_("Updates are not available here"),
                     N_("You are trying kiriOS from the USB stick. Install kiriOS first, then "
                        "you can update it.")),
    "locked": (N_("An update is already running"),
               N_("Please wait until it has finished, then try again.")),
    "busy": (N_("Another installation is running"),
             N_("Try again in a few minutes. Nothing was changed.")),
    "metered": (N_("This connection may cost money"),
                N_("You are on mobile data or a hotspot, so nothing was downloaded.")),
    "offline": (N_("No internet connection"),
                N_("Connect to the internet and try again. Nothing on your computer was "
                   "changed.")),
    "clock": (N_("The date and time are wrong"),
              N_("The computer's date and time are wrong, so updates cannot be checked "
                 "safely. Set the correct date and time, then try again.")),
    "battery": (N_("Please plug in the charger"),
                N_("Installing needs the charger or more than {min} % battery.")),
    "disk": (N_("There is not enough free space"),
             N_("The update needs {required} and only {free} is free.")),
    "safe-boot": (N_("Repair the computer first"),
                  N_("Your computer started from the safety copy. Repair it first; updates "
                     "can be installed after that.")),
    "unprotected": (N_("This computer has no safety copies"),
                    N_("If the power goes off during the update, it may not start again. "
                       "Installing needs the charger and the administrator password.")),
    "hold": (N_("This system update has to wait"),
             N_("Arch Linux announced a change, or published updates, that the kiriOS team "
                "has not checked yet. Nothing was changed. Your apps can still be updated.")),
    "needs-maintainer": (N_("This update needs a fix from the kiriOS team"),
                         N_("Your computer is safe. Nothing was changed. kiriOS will try "
                            "again in a few days.")),
    "download-failed": (N_("The updates could not be downloaded"),
                        N_("Nothing on your computer was changed. The internet connection "
                           "stopped.")),
    "stale": (N_("The list of updates is out of date"),
              N_("The download servers already have newer updates. Check again (about 10 "
                 "MB). What was downloaded is kept.")),
    "keyring-too-old": (N_("The security keys need refreshing"),
                        N_("This computer has been offline for a long time and its security "
                           "keys need refreshing. Connect to the internet and press Try "
                           "again. If it still fails, ask IT support.")),
    "no-plan": (N_("There is nothing to install"),
                N_("Check for updates first.")),
    "plan-changed": (N_("The list of updates has changed"),
                     N_("Programs on this computer were changed in another way since the "
                        "last check. Check for updates again; what was downloaded is kept.")),
    "checks-failed": (N_("The update did not finish properly. Do not restart yet."),
                      N_("kiriOS can put the computer back to how it was before the "
                         "update.")),
    "restore-refused": (N_("The computer was not put back"),
                        N_("This is only possible after an update that did not finish. "
                           "Nothing was changed.")),
    "recovery-entry-failed": (N_("The update was not started"),
                              N_("kiriOS could not prepare the safety copy, so it did not "
                                 "install anything. Please tell IT support.")),
    "repo-error": (N_("The update servers could not be reached"),
                   N_("Nothing on your computer was changed. Try again later. If this keeps "
                      "happening, tell IT support.")),
    "paused-connection-changed": (N_("Download paused"),
                                  N_("You are now on a different connection ({name}, {cost}). "
                                     "Continue on this connection?")),
    "stopped": (N_("Stopped"),
                N_("Nothing on your computer was changed. What was downloaded is kept for "
                   "next time.")),
    "not-downloaded": (N_("Some updates are not downloaded yet"),
                       N_("Download them first. Nothing was changed.")),
    "pacman-failed": (N_("The update did not finish properly. Do not restart yet."),
                      N_("kiriOS can put the computer back to how it was before the "
                         "update.")),
    "invalid": (N_("That was not accepted"),
                N_("kiriOS did not accept this. Nothing was changed.")),
    "not-installed": (N_("This part of kiriOS is not installed"),
                      N_("The office update cache is not installed on this computer.")),
    "usb-missing-files": (N_("This USB stick is not complete"),
                          N_("Nothing was changed. Make the stick again on a computer that is "
                             "up to date.")),
    "usb-older": (N_("This USB stick is older than this computer"),
                  N_("This computer is already newer than the updates on this stick. Nothing "
                     "was changed.")),
    "usb-bad": (N_("The updates on this USB stick can't be used"),
                N_("They are damaged or incomplete. Make the stick again. Nothing was "
                   "changed.")),
    "flatpak-failed": (N_("App updates could not be installed"),
                       N_("Nothing else was changed. kiriOS will try again next time.")),
    "unfinished": (N_("The last update is not finished"),
                   N_("Finish or repair the last update first.")),
    "reboot-needed": (N_("Restart the computer first"),
                      N_("kiriOS was put back to an earlier version. Restart the computer to "
                         "finish that, then try again.")),
    "cache-server-failed": (N_("The office update cache could not be switched on"),
                            N_("Nothing was changed: the cache is still off. Check that this "
                               "computer is connected to the office network, then try again. "
                               "If this keeps happening, tell IT support.")),
    "firewall-off": (N_("The firewall is switched off"),
                     N_("The office update cache only works while the firewall is on, so that "
                        "only computers on the office network can use it. Switch the firewall "
                        "on in System Settings, then try again. Nothing was changed.")),
}

# Codes that come from the window itself (polkit, pkexec, D-Bus), not codes.py.
_GUI_RESULTS = {
    "auth-cancelled": (N_("Nothing was changed"),
                       N_("The password was not entered, so nothing was changed.")),
    "not-allowed": (N_("You are not allowed to do this"),
                    N_("Ask the person who looks after this computer. Nothing was "
                       "changed.")),
    "auth-failed": (N_("Nothing was changed"),
                    N_("The administrator password was not entered or not accepted, so "
                       "nothing was changed. Ask the person who looks after this computer.")),
    "start-failed": (N_("The updater could not be started"),
                     N_("Nothing was changed. Restart the computer and try again. If this "
                        "keeps happening, tell IT support.")),
    "ok-saved": (N_("Saved"), N_("The new settings are used from now on.")),
    "no-answer": (N_("The updater did not answer"),
                  N_("Nothing was changed. Try again in a moment.")),
}

GUI_CODES = tuple(_GUI_RESULTS)

# More precise messages for some "reason" details.
_REASONS = {
    ("battery", "needs-ac"): N_("This computer has no safety copies, so installing needs "
                                "the charger plugged in."),
    ("battery", "unknown"): N_("kiriOS can't tell whether the charger is plugged in. Please "
                               "plug it in and try again."),
    ("no-plan", "nothing-to-install"): N_("Everything is already installed."),
    ("unfinished", "update-this-computer-first"): N_("Update this computer first. A stick "
                                                     "can only be made on a computer that is "
                                                     "up to date."),
    ("invalid", "not-the-active-connection"): N_("This is no longer the connection you are "
                                                 "using. Nothing was changed."),
    ("ok-saved", "cache-paused"): N_("The office update cache is switched on. It is paused "
                                     "while this computer is on mobile data or a hotspot, and "
                                     "starts by itself on an unlimited connection."),
    ("invalid", "not-an-office-connection"): N_("This connection can't be used for the office "
                                                "update cache (it is not connected, or it is a "
                                                "VPN). Choose another one. Nothing was "
                                                "changed."),
    ("invalid", "not-removable"): N_("This is not a USB stick or memory card. Nothing was "
                                     "changed."),
    ("invalid", "not-under-run-media"): N_("Only USB sticks that are plugged in can be used. "
                                           "Nothing was changed."),
    ("invalid", "symlink"): N_("The folder on this stick is not a normal folder. Nothing was "
                               "changed."),
    ("usb-bad", "kiri-db-signature"): N_("The kiriOS list on this stick could not be "
                                         "checked, so the stick was not used. Make the stick "
                                         "again. Nothing was changed."),
    ("usb-bad", "no-kiriOS-updates"): N_("There are no kiriOS updates on this stick."),
    ("restore-refused", "no-such-snapshot"): N_("That safety copy no longer exists. Nothing "
                                                "was changed."),
    ("restore-refused", "not-a-kiri-pre"): N_("That safety copy was not made by the updater. "
                                              "Nothing was changed."),
    ("restore-refused", "finish-pending"): N_("The update installed well and only its last "
                                              "steps are left. Press Finish the update."),
    ("restore-refused", "no-snapshot"): N_("This computer has no safety copies, so the update "
                                           "has to be finished instead."),
    ("download-failed", "mirror-status"): N_("kiriOS could not reach the list of download "
                                             "servers. Nothing was changed."),
    ("download-failed", "no-mirror-answered"): N_("None of the download servers answered. "
                                                  "Nothing was changed."),
    ("download-failed", "no-candidates"): N_("No download servers were found. Nothing was "
                                             "changed."),
}


def known_codes():
    return set(_RESULTS) | set(_GUI_RESULTS)


def result_text(code, detail=None, net=None):
    """(title, message) for a result code and the helper's detail."""
    title, msg = _RESULTS.get(code) or _GUI_RESULTS.get(code) or _RESULTS["internal"]
    d = detail if isinstance(detail, dict) else {}
    reason = d.get("reason")
    if (code, reason) in _REASONS:
        return _(title), _(_REASONS[(code, reason)])
    if code == "battery":
        pct = d.get("percent")
        lim = max(50, int(d.get("min") or 50))
        if pct is not None:
            return _(title), _("The battery is at {percent} %. Installing needs the charger or "
                               "more than {min} % battery.").format(
                percent=format_number(int(pct)), min=format_number(lim))
        return _(title), _(msg).format(min=format_number(lim))
    if code == "disk":
        return _(title), _(msg).format(required=size(d.get("required", 0)),
                                       free=size(d.get("free", 0)))
    if code == "paused-connection-changed":
        n = net or {}
        return _(title), _(msg).format(name=n.get("name") or _("this connection"),
                                       cost=cost_label(n.get("cost")))
    if code == "usb-missing-files":
        n = int(d.get("count") or len(d.get("missing") or []) or 1)
        return _(title), ngettext(
            "This USB stick doesn't have everything this computer needs ({n} program "
            "missing). Nothing was changed.",
            "This USB stick doesn't have everything this computer needs ({n} programs "
            "missing). Nothing was changed.", n).format(n=format_number(n))
    if code == "pacman-failed" and d.get("changed") is False:
        return _("The update could not be installed"), _("Nothing on your computer was "
                                                         "changed.")
    return _(title), _(msg)


# ---- Arch news (information only since 2026-12-10) --------------------------------------

def news_line(latest):
    """Rich text: "Arch Linux news: <title> (Read the news)", or "" without a feed."""
    import html
    if not latest or not latest.get("title"):
        return ""
    # TRANSLATORS: {title} is the newest headline from archlinux.org (English).
    text = html.escape(_("Arch Linux news: {title}").format(title=latest["title"]))
    return '%s (<a href="%s">%s</a>)' % (text, html.escape(latest.get("link") or
                                                         "https://archlinux.org/news/"),
                                        html.escape(_("Read the news")))


# ---- the news hold ------------------------------------------------------------------

def hold_reasons(reasons):
    """Plain lines for the "Read the notice" dialog."""
    out = []
    for r in reasons or []:
        c = r.get("code")
        if c == "news-unreviewed":
            out.append(_("Arch Linux news from {day}: “{title}”").format(
                day=day(r.get("date")), title=r.get("title") or ""))
        elif c == "hold-system":
            out.append(_("The kiriOS team has paused system updates for now."))
        elif c == "news-hold":
            out.append(_("A change announced by Arch Linux needs a fix from the kiriOS team "
                         "first."))
        elif c == "news-gap":
            out.append(_("This computer may have missed some Arch Linux news while it was "
                         "offline."))
        elif c == "dbs-newer-than-review":
            out.append(_("These updates are newer than the kiriOS team's last check "
                         "({day}).").format(day=day(r.get("reviewed"))))
        elif c == "policy-missing":
            out.append(_("The kiriOS update rules could not be read."))
        else:
            out.append(_("Another reason (for IT support: {code}).").format(code=c))
    return out


# ---- progress ------------------------------------------------------------------------

def download_progress(done, total) -> str:
    return _("Downloading – {done} of {total}").format(done=size(done), total=size(total))


def install_progress(n, total) -> str:
    """The progress line only: the window shows "Do not switch off the computer."
    once, in its own warning line (Plasma run 2026-12-09: it was there twice)."""
    return ngettext("Installing {n} of {total} update",
                    "Installing {n} of {total} updates",
                    int(total)).format(n=format_number(int(n)), total=format_number(int(total)))


def prepare_progress(step) -> str:
    """Before the updates themselves: the keyrings step, or a maintainers' remedy."""
    if step == "keyrings":
        return _("Getting ready: updating the security keys…")
    return _("Getting ready…")


def restart_in(seconds) -> str:
    n = int(seconds)
    return ngettext("The computer restarts in {n} second.",
                    "The computer restarts in {n} seconds.", n).format(n=format_number(n))


def dont_switch_off() -> str:
    return _("Do not switch off the computer.")


def updates_count(n) -> str:
    return ngettext("{n} update", "{n} updates", int(n)).format(n=format_number(int(n)))


def apps_count(n) -> str:
    return ngettext("{n} app", "{n} apps", int(n)).format(n=format_number(int(n)))


def tray_ready(count, nbytes, downloaded=False, cost="unmetered") -> str:
    """The tray's "Updates are ready" message. One whole sentence per case, so a
    translator can reorder it (no pieces joined together)."""
    n = int(count)
    if downloaded:
        return ngettext("{n} update is downloaded and ready to install. Click to see it.",
                        "{n} updates are downloaded and ready to install. Click to see "
                        "them.", n).format(n=format_number(n))
    if cost == "metered":
        msg = ngettext("{n} update, {size} to download. You are on mobile data or a hotspot, "
                       "so nothing downloads until you say so. Click to see it.",
                       "{n} updates, {size} to download. You are on mobile data or a hotspot, "
                       "so nothing downloads until you say so. Click to see them.", n)
    elif cost == "unknown":
        msg = ngettext("{n} update, {size} to download. kiriOS doesn't know yet if this "
                       "connection costs money, so nothing downloads until you say so. Click "
                       "to see it.",
                       "{n} updates, {size} to download. kiriOS doesn't know yet if this "
                       "connection costs money, so nothing downloads until you say so. Click "
                       "to see them.", n)
    else:
        msg = ngettext("{n} update, {size} to download. Click to see it.",
                       "{n} updates, {size} to download. Click to see them.", n)
    return msg.format(n=format_number(n), size=about_size(nbytes))


def paid_download_warning(cost, nbytes) -> str:
    """Before a download on a connection that is not known to be unlimited."""
    if cost == "metered":
        return _("You are on mobile data or a hotspot. Downloading {size} could cost "
                 "money.").format(size=size(nbytes))
    return _("kiriOS doesn't know if this connection costs money. Downloading {size} could "
             "cost money.").format(size=size(nbytes))


def paid_check_warning(cost) -> str:
    if cost == "metered":
        return _("You are on mobile data or a hotspot.")
    return _("kiriOS doesn't know if this connection costs money.")


def not_checked_for(days) -> str:
    if days >= 14:
        w = days // 7
        return ngettext("Updates have not been checked for {n} week. Checking uses about 10 MB.",
                        "Updates have not been checked for {n} weeks. Checking uses about "
                        "10 MB.", w).format(n=format_number(w))
    return ngettext("Updates have not been checked for {n} day. Checking uses about 10 MB.",
                    "Updates have not been checked for {n} days. Checking uses about 10 MB.",
                    int(days)).format(n=format_number(int(days)))


def check_codes_covered():
    """Every code in codes.py has a message (unit test)."""
    return sorted(set(EXIT) - set(_RESULTS))
