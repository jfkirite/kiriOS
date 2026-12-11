#!/bin/bash
# Regenerate po/kiri-welcome.pot, the gettext template of the welcome app
# (domain kiri-welcome). Run on the builder (needs gettext's xgettext):
#   bash pkgs/kiri-welcome/po/update-pot.sh
# tests/test_texts.py fails when a translatable string is missing from the .pot.
# Translations (po/rar.po for Cook Islands Maori) come from a native speaker
# later; never machine translation.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
pkg=$(dirname "$here")
version=$(sed -n 's/^pkgver=//p' "$pkg/PKGBUILD")
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp "$pkg"/uitext.py "$pkg"/uiwindow.py "$pkg"/uimain.py "$tmp/"
# Names and notes in the data files, listed as Python strings so xgettext sees them.
python3 - "$pkg" > "$tmp/datafiles.py" <<'PY'
import json, os, sys
pkg = sys.argv[1]
def emit(where, s):
    print("# TRANSLATORS: %s" % where)
    print("_(%r)" % s)
apps = json.load(open(os.path.join(pkg, "apps.json"), encoding="utf-8"))["apps"]
for a in apps:
    emit("app name (apps.json, %s); keep the brand name" % a["id"], a["name"])
    emit("app note (apps.json, %s)" % a["id"], a["note"])
    emit("menu category (apps.json)", a["category"])
c = json.load(open(os.path.join(pkg, "countries.json"), encoding="utf-8"))
for x in c["countries"]:
    emit("country name (countries.json, %s)" % x["code"], x["name"])
for z, n in c["zone_names"].items():
    emit("time zone place name (countries.json, %s)" % z, n)
for l, n in c["locale_names"].items():
    emit("language name (countries.json, %s)" % l, n)
p = json.load(open(os.path.join(pkg, "printers.json"), encoding="utf-8"))["brands"]
for b in p:
    emit("printer brand (printers.json, %s)" % b["id"], b["name"])
    emit("printer help (printers.json, %s)" % b["id"], b["text"])
PY
cd "$tmp"
xgettext --language=Python --from-code=UTF-8 \
    --keyword=_ --keyword=N_ --keyword=ngettext:1,2 --keyword=pgettext:1c,2 \
    --add-comments=TRANSLATORS: --sort-by-file \
    --package-name=kiri-welcome --package-version="$version" \
    --copyright-holder="kiriOS project" \
    -o "$here/kiri-welcome.pot" \
    uitext.py uiwindow.py uimain.py datafiles.py
echo "wrote $here/kiri-welcome.pot ($(grep -c '^msgid ' "$here/kiri-welcome.pot") entries)"
