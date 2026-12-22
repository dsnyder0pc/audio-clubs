"""QA 2026-12-16: scanning a club card is offered in both apps or in neither, by whether the device has a camera
(D28): the SC app's door and the Members app's Met someone?, on a computer and a phone, with Chromium's fake camera
and without one. Run against the local server, freshly seeded, with Hal holding an SC role (see ux-review)."""
import os, pathlib, re, subprocess, sys
from playwright.sync_api import sync_playwright
SERVER = pathlib.Path(__file__).resolve().parent.parent / "server"
B = os.environ.get("QA_BASE", "http://localhost:8765")
ANDROID = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"
R = []
def check(n, ok, d=""):
    R.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n + (f"  [{d}]" if d else ""))
def token(email):
    out = subprocess.run([sys.executable, "manage.py", "signin_link", email], cwd=SERVER, capture_output=True, text=True, check=True).stdout
    return re.search(r"#link:(\S+)", out).group(1)
def sign_in(pg, email):
    pg.goto(f"{B}/members/#link:{token(email)}"); pg.wait_for_timeout(600)
    pg.click("#link-signin"); pg.wait_for_timeout(1500)
    if pg.query_selector("#passkey-no") and pg.is_visible("#passkey-no"): pg.click("#passkey-no"); pg.wait_for_timeout(400)
FAKE = ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"]
DEVICES = {"computer": dict(viewport={"width": 1280, "height": 900}),
           "phone": dict(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, user_agent=ANDROID)}
with sync_playwright() as p:
    errs = []
    for cam in (True, False):
        br = p.chromium.launch(args=FAKE if cam else [])
        for dev, opts in DEVICES.items():
            if not cam and dev == "phone": continue  # a phone without a camera isn't a case worth faking
            ctx = br.new_context(**opts); pg = ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e)))
            label = f"{dev} {'with' if cam else 'without'} a camera"
            # Hal is a welcomed member with an SC role, so one person can use both apps.
            sign_in(pg, "hal.simmons@example.com")
            pg.goto(f"{B}/members/#meetings"); pg.wait_for_timeout(1200)
            m_scan = pg.is_visible("#met-scan-btn"); intro = pg.inner_text("#met-intro")
            pg.goto(f"{B}/sc/#door"); pg.wait_for_timeout(1500)
            s_scan = pg.is_visible("#scan-card")
            check(f"{label}: Members app offers scanning", m_scan == cam, f"members {m_scan}")
            check(f"{label}: SC door offers scanning", s_scan == cam, f"sc {s_scan}")
            check(f"{label}: both apps agree", m_scan == s_scan)
            check(f"{label}: Met someone? wording fits", ("open My club on your phone or tablet" in intro) != cam, intro[:80])
            check(f"{label}: name search always there", pg.is_visible("#door-search"))
            if cam:
                pg.click("#scan-start"); pg.wait_for_timeout(2000)
                check(f"{label}: the SC camera starts", pg.is_visible("#scanner") and not pg.is_visible("#scan-error"), pg.inner_text("#scan-error") if pg.is_visible("#scan-error") else "")
                pg.click("#scan-stop"); pg.wait_for_timeout(300)
                pg.goto(f"{B}/members/#meetings"); pg.wait_for_timeout(1200)
                pg.click("#met-scan-btn"); pg.wait_for_timeout(2000)
                check(f"{label}: the Members camera starts", pg.is_visible("#met-camera") and not pg.is_visible("#met-msg.bad"), pg.inner_text("#met-msg") if pg.is_visible("#met-msg") else "")
            ctx.close()
        br.close()
    check("no script errors", not errs, errs[:3])
print(f"{sum(R)}/{len(R)} passed")
