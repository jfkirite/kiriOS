#!/usr/bin/python3 -I
"""Turn the kiriOS user guide (docs/USER-GUIDE.md, copied here as user-guide.md)
into one offline HTML page, /usr/share/doc/kirios/user-guide.html, opened by
the Welcome window's Help page and its "Show me step by step" buttons.

    guide-html.py user-guide.md user-guide.html

Every "<!-- id: NAME -->" line becomes an anchor (#NAME) so links into the
guide keep working when the headings are translated. No scripts, no web
fonts, nothing from the internet.
"""

import re
import sys

import markdown

ID_LINE = re.compile(r"^<!-- id: ([a-z0-9-]{1,40}) -->$", re.M)
CSS = """
body { font-family: "Noto Sans", "DejaVu Sans", sans-serif; font-size: 1.05rem;
       line-height: 1.55; max-width: 46rem; margin: 2rem auto; padding: 0 1rem;
       color: #1b2733; background: #ffffff; }
h1, h2, h3 { color: #12507a; line-height: 1.25; }
h2 { border-bottom: 2px solid #d6e6f2; padding-bottom: .2rem; margin-top: 2.2rem; }
blockquote { margin: 1rem 0; padding: .6rem 1rem; background: #eef5fb;
             border-left: 4px solid #1d6fa5; }
code { background: #f1f3f5; padding: 0 .2rem; }
table { border-collapse: collapse; } td, th { border: 1px solid #ccd; padding: .3rem .5rem; }
@media (prefers-color-scheme: dark) {
  body { color: #e6edf3; background: #11181f; } h1, h2, h3 { color: #8cc4ec; }
  blockquote { background: #1a2733; } code { background: #22303c; } }
"""


def convert(text):
    text = ID_LINE.sub(lambda m: '<span id="%s"></span>' % m.group(1), text)
    body = markdown.markdown(text, extensions=["toc", "tables", "sane_lists"],
                             output_format="html")
    return ("<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            "<title>kiriOS user guide</title>\n<style>%s</style>\n</head>\n<body>\n%s\n"
            "</body>\n</html>\n" % (CSS, body))


def main(argv):
    if len(argv) != 3:
        sys.exit("usage: guide-html.py IN.md OUT.html")
    with open(argv[1], encoding="utf-8") as f:
        html = convert(f.read())
    with open(argv[2], "w", encoding="utf-8") as f:
        f.write(html)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
