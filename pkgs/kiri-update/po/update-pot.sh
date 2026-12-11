#!/bin/bash
# Regenerate po/kiri-update.pot, the gettext template for the updater
# (domain kiri-update): the window, the tray, the systemd-inhibit text and the
# polkit messages. Run on the builder (needs gettext's xgettext):
#   bash pkgs/kiri-update/po/update-pot.sh
# tests/test_gui.py fails when a translatable string is missing from the .pot.
# Translations (for example po/rar.po for Cook Islands Maori) come from a native
# speaker later; never machine translation.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
pkg=$(dirname "$here")
version=$(sed -n 's/^pkgver=//p' "$pkg/PKGBUILD")
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp "$pkg"/i18n.py "$pkg"/ui*.py "$tmp/"
# polkit messages are translated by polkit at request time (gettext-domain
# kiri-update in org.kirios.update.policy): list them as Python strings.
python3 - "$pkg/org.kirios.update.policy" > "$tmp/org.kirios.update.policy.py" <<'PY'
import sys
import xml.etree.ElementTree as ET
root = ET.parse(sys.argv[1]).getroot()
for a in root.findall("action"):
    for tag in ("description", "message"):
        t = a.findtext(tag)
        if t:
            print("# TRANSLATORS: polkit, action %s (%s)" % (a.get("id"), tag))
            print("_(%r)" % t)
PY
cd "$tmp"
xgettext --language=Python --from-code=UTF-8 \
    --keyword=_ --keyword=N_ --keyword=ngettext:1,2 \
    --add-comments=TRANSLATORS: --sort-by-file \
    --package-name=kiri-update --package-version="$version" \
    --copyright-holder="kiriOS project" \
    -o "$here/kiri-update.pot" \
    i18n.py uitext.py uimodel.py uitray.py uiwindow.py uimain.py uibackend.py \
    org.kirios.update.policy.py
echo "wrote $here/kiri-update.pot ($(grep -c '^msgid ' "$here/kiri-update.pot") entries)"
