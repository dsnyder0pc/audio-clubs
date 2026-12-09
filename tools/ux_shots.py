"""Screenshots of the Members or SC app as one persona sees them, for the ux-review and
qa-test skills. Phone-sized (an Android Chrome user agent, like the owner's devices),
full page, in the dim or light palette, plus each screen's visible text for reading.

Run it against the local server only (fictional sample data):

  cd server && DB_ENGINE=sqlite DJANGO_DEBUG=1 POC=1 SITE_URL=http://localhost:8765 \\
      python manage.py migrate && python manage.py seed_demo && python manage.py runserver 8765

  python tools/ux_shots.py --as robert.hennessey@example.com --out /some/dir members card profile

With no --as, the pages are seen by a visitor who isn't signed in. Needs Playwright
(pip install playwright) and a Chromium; --chromium points at one, default /usr/bin/chromium.
"""
import argparse
import os
import pathlib
import re
import subprocess
import sys

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
ANDROID = ("Mozilla/5.0 (Linux; Android 15; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) "
           "Chrome/131.0.0.0 Mobile Safari/537.36")
TEST_ENV = {"DB_ENGINE": "sqlite", "DJANGO_DEBUG": "1", "POC": "1", "SITE_URL": "http://localhost:8765"}


def signin_token(email):
    """A one-time link from the local server's own signin_link command (no email sent)."""
    out = subprocess.run([sys.executable, "manage.py", "signin_link", email], cwd=ROOT / "server",
                         env={**os.environ, **TEST_ENV}, capture_output=True, text=True, check=True).stdout
    return re.search(r"#link:(\S+)", out).group(1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("routes", nargs="*", default=["join", "renew", "members", "card", "profile"],
                    help="hash routes to visit, such as members or profile (default: the five tabs)")
    ap.add_argument("--as", dest="email", help="sign in as this sample member first")
    ap.add_argument("--app", default="members", choices=["members", "sc"])
    ap.add_argument("--base", default="http://localhost:8765")
    ap.add_argument("--room", default="dim", choices=["dim", "light"])
    ap.add_argument("--width", type=int, default=390, help="CSS pixels; 360 is a small phone, 800 a tablet")
    ap.add_argument("--out", required=True, help="folder for the PNG and TXT files")
    ap.add_argument("--chromium", default="/usr/bin/chromium")
    a = ap.parse_args()
    if not re.match(r"https?://(localhost|127\.0\.0\.1)(:\d+)?$", a.base):
        sys.exit("ux_shots only runs against the local server, which holds fictional sample data.")
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    who = (a.email or "visitor").split("@")[0]
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=a.chromium)
        page = browser.new_page(viewport={"width": a.width, "height": 844}, user_agent=ANDROID,
                                device_scale_factor=2, is_mobile=True, has_touch=True)
        page.add_init_script(f"try {{ localStorage.setItem('azav-display', '{a.room}') }} catch (e) {{}}")
        if a.email:
            page.goto(f"{a.base}/members/#link:{signin_token(a.email)}")
            page.click("#link-signin")
            page.wait_for_load_state("networkidle")
        for r in a.routes:
            page.goto(f"{a.base}/{a.app}/#{r}")
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(400)  # let renders that follow an API reply settle
            name = f"{who}-{a.app}-{r}-{a.room}-{a.width}"
            page.screenshot(path=out / f"{name}.png", full_page=True)
            text = page.evaluate("() => [...document.querySelectorAll('.view:not([hidden])')].map(v => v.innerText).join('\\n')")
            (out / f"{name}.txt").write_text(text)
            print(out / f"{name}.png")
        browser.close()


if __name__ == "__main__":
    main()
