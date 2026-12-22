"""QA 2026-12-12 afternoon: fingerprint offered only where the device can do it, wallet card nowhere until
Google Wallet is ready, reminder month with its year, lifetime heading. Run against the local server,
freshly seeded (see ux-review)."""
import os, pathlib, re, subprocess, sys
from playwright.sync_api import sync_playwright
SERVER = pathlib.Path(__file__).resolve().parent.parent / "server"
B = os.environ.get("QA_BASE", "http://localhost:8765")
ANDROID = "Mozilla/5.0 (Linux; Android 15; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
LINUX_FF = "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0"
results = []
def check(name, ok, detail=""):
    results.append(ok); print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
def token(email):
    out = subprocess.run([sys.executable, "manage.py", "signin_link", email], cwd=SERVER, capture_output=True, text=True, check=True).stdout
    return re.search(r"#link:(\S+)", out).group(1)
def vauth(pg):
    cdp = pg.context.new_cdp_session(pg); cdp.send("WebAuthn.enable")
    cdp.send("WebAuthn.addVirtualAuthenticator", {"options": {"protocol": "ctap2", "transport": "internal",
        "hasResidentKey": True, "hasUserVerification": True, "isUserVerified": True, "automaticPresenceSimulation": True}})
def signin(pg, email):
    pg.goto(f"{B}/members/#link:{token(email)}"); pg.wait_for_timeout(500)
    pg.click("#link-signin"); pg.wait_for_timeout(1500)
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/chromium")
    # A. Linux desktop, no reader (no virtual authenticator)
    c = b.new_context(viewport={"width": 1280, "height": 900}, user_agent=LINUX_FF); pg = c.new_page()
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(f"{B}/members/#renew"); pg.wait_for_timeout(700)
    check("no reader: platform check says no", pg.evaluate("PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable()") is False)
    check("no reader: sign-in has no fingerprint button or 'or'", not pg.is_visible("#signin-bio") and not pg.is_visible("#signin-or"))
    check("no reader: emailed code shown", pg.is_visible("#email-link-card"))
    signin(pg, "robert.hennessey@example.com")
    check("no reader: no fingerprint offer after code sign-in", not pg.is_visible("#view-passkey"), pg.evaluate("location.hash"))
    pg.goto(f"{B}/members/#profile"); pg.wait_for_timeout(800)
    sec = pg.inner_text("#security-card")
    check("no reader: Profile has no Set up button", pg.locator("[data-sec=on]").count() == 0)
    check("no reader: Profile says to use an emailed code here", "doesn't have a fingerprint reader" in sec and "this computer" in sec, sec[:200])
    pg.goto(f"{B}/members/#meetings"); pg.wait_for_timeout(600)
    check("computer: no wallet card", pg.locator("#wallet-card").count() == 0)
    # Scanning a card needs a camera, so on a computer Meetings points to a phone or tablet on purpose (D28).
    # "Phone number" isn't a device word: Your people can say what's shared with them (D33).
    txt = pg.inner_text("#view-meetings").replace("open My club on your phone or tablet", "open My club").replace("phone number", "number")
    check("computer: Meetings doesn't say phone or tap", not re.search(r"\bphone\b|\btap\b", txt, re.I), re.findall(r"[^.]*\b(?:phone|tap)\b[^.]*", txt, re.I))
    pg.goto(f"{B}/members/#renew"); pg.wait_for_timeout(600)
    rt = pg.inner_text("#view-renew")
    m = re.search(r"reminder in (\w+ \d{4})", rt)
    check("Renew: reminder month has its year", bool(m), m.group(1) if m else rt[:300])
    check("no script errors (computer)", not errs, errs)
    # B. Computer with a reader (virtual authenticator): offered as before
    c = b.new_context(viewport={"width": 1280, "height": 900}, user_agent=LINUX_FF); pg = c.new_page(); vauth(pg)
    pg.goto(f"{B}/members/#renew"); pg.wait_for_timeout(700)
    check("reader: fingerprint button shown (secondary)", pg.is_visible("#signin-bio"))
    signin(pg, "denise.rowan@example.com")
    check("reader: fingerprint offer after code sign-in", pg.is_visible("#view-passkey"))
    ot = pg.inner_text("#view-passkey")
    check("offer screen: no 'phone' on a computer", "phone" not in ot.lower() and "computer" in ot, ot[:250])
    # C. Android phone with a reader: wallet card present, says phone
    c = b.new_context(viewport={"width": 390, "height": 844}, user_agent=ANDROID, is_mobile=True, has_touch=True); pg = c.new_page(); vauth(pg)
    e3 = []; pg.on("pageerror", lambda e: e3.append(str(e)))
    signin(pg, "robert.hennessey@example.com")
    ot = pg.inner_text("#view-passkey") if pg.is_visible("#view-passkey") else ""
    check("Android: offer screen says phone", "your phone" in ot or "this phone" in ot, ot[:150])
    pg.click("#passkey-no"); pg.wait_for_timeout(500)
    pg.goto(f"{B}/members/#meetings"); pg.wait_for_timeout(600)
    # Google Wallet is hidden until the issuer account and real passes exist (owner, 2026-12-15).
    check("Android: no wallet card until Google Wallet is ready", pg.locator("#wallet-card").count() == 0)
    check("no script errors (Android)", not e3, e3)
    # D. iPhone: Home Screen tip, no Google Wallet button
    c = b.new_context(viewport={"width": 390, "height": 844}, user_agent=IPHONE, is_mobile=True, has_touch=True); pg = c.new_page()
    signin(pg, "robert.hennessey@example.com")
    if pg.is_visible("#view-passkey"): pg.click("#passkey-no")
    pg.goto(f"{B}/members/#meetings"); pg.wait_for_timeout(600)
    check("iPhone: no Google Wallet button", pg.locator("[data-wallet=google]").count() == 0)
    # E. Lifetime member: no renewal or reminder words
    c = b.new_context(viewport={"width": 390, "height": 844}, user_agent=ANDROID, is_mobile=True, has_touch=True); pg = c.new_page()
    signin(pg, "walt.brenner@example.com")
    for r in ["renew", "meetings", "profile"]:
        pg.goto(f"{B}/members/#{r}"); pg.wait_for_timeout(600)
        t = pg.inner_text(f"#view-{r}")
        bad = re.findall(r"[^.\n]*\b(?:remind\w*|renew\w*|due)\b[^.\n]*", t, re.I)
        bad = [x for x in bad if "Renewal date" not in x]
        check(f"lifetime #{r}: no renewal or reminder words", not bad, bad)
    b.close()
print(f"\n{sum(results)} of {len(results)} passed")
