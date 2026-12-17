"""Stamp each app page's own CSS and JS links with a hash of the file: app.css?v=3f9a0c1d2e.

Why: the apps notice a new version by the page's ETag (DESIGN.md D30), and browsers may keep a
script or style sheet they fetched before. A changed file changes its stamp, so the page changes
too: the apps reload by themselves and fetch the new file. There is no build step; the stamps are
committed with the pages.

  python tools/stamp.py          # update the stamps in members/index.html and sc/index.html
  python tools/stamp.py --check  # exit 1 if any stamp is stale (deploy.sh runs this)

The public site's pages are built on the server (server/club/website.py), which stamps site.css and switch.js itself.
"""
import hashlib
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGES = ["members/index.html", "sc/index.html"]
LINK = re.compile(r'((?:src|href)=")([^"?#]+\.(?:js|css))\?v=([^"]*)(")')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()[:10]


def stamped(page):
    text = page.read_text()

    def fix(m):
        url = m.group(2)
        f = ROOT / url.lstrip("/") if url.startswith("/") else page.parent / url
        if not f.is_file():
            sys.exit(f"{page.relative_to(ROOT)} links to {url}, which isn't there.")
        return f"{m.group(1)}{url}?v={digest(f)}{m.group(4)}"

    return text, LINK.sub(fix, text)


def main():
    check = "--check" in sys.argv[1:]
    stale = []
    for p in PAGES:
        page = ROOT / p
        old, new = stamped(page)
        if old != new:
            stale.append(p)
            if not check:
                page.write_text(new)
    if check and stale:
        sys.exit("Stale version stamps in " + ", ".join(stale) + ". Run: python tools/stamp.py")
    if not check:
        print("Stamped: " + (", ".join(stale) if stale else "nothing changed"))


if __name__ == "__main__":
    main()
