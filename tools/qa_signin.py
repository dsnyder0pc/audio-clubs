"""QA of the sign-in order and fingerprint failure messages (2026-12-12). Run against the local server,
freshly seeded (see ux-review). It sets up and removes a fingerprint for Robert, so reseed before running again."""
import os, pathlib, re, subprocess, sys
from playwright.sync_api import sync_playwright
SERVER = pathlib.Path(__file__).resolve().parent.parent / "server"
B = os.environ.get("QA_BASE", "http://localhost:8765")
ANDROID = "Mozilla/5.0 (Linux; Android 15; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
DESKTOP = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
results = []
def check(name, ok, detail=""):
    results.append(ok); print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
def token(email):
    out = subprocess.run([sys.executable, "manage.py", "signin_link", email], cwd=SERVER, capture_output=True, text=True, check=True).stdout
    return re.search(r"#link:(\S+)", out).group(1)
def order(pg):  # 'email-first' or 'bio-first'
    return pg.evaluate("""() => { const w = document.querySelector('#signin-bio-wrap'), c = document.querySelector('#email-link-card');
      return (w.compareDocumentPosition(c) & Node.DOCUMENT_POSITION_FOLLOWING) ? 'bio-first' : 'email-first'; }""")
def state(pg):
    return {"order": order(pg), "primary": pg.eval_on_selector("#signin-bio", "b => b.classList.contains('btn-primary')"),
            "note": pg.is_visible("#signin-bio-note"), "err": pg.is_visible("#signin-bio-err")}
def auth(pg, cred=True):
    cdp = pg.context.new_cdp_session(pg); cdp.send("WebAuthn.enable")
    r = cdp.send("WebAuthn.addVirtualAuthenticator", {"options": {"protocol": "ctap2", "transport": "internal",
        "hasResidentKey": True, "hasUserVerification": True, "isUserVerified": True, "automaticPresenceSimulation": True}})
    return cdp, r["authenticatorId"]
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/chromium")
    ctx = b.new_context(viewport={"width": 390, "height": 844}, user_agent=ANDROID, is_mobile=True, has_touch=True)
    pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    cdp, aid = auth(pg)
    # 1. Every signed-out entry point, fresh device
    for r in ["renew", "members", "card", "profile", "signin"]:
        pg.goto(f"{B}/members/#{r}"); pg.wait_for_timeout(500)
        s = state(pg)
        check(f"fresh device #{r}: code first, fingerprint secondary with note", s["order"] == "email-first" and not s["primary"] and s["note"] and not s["err"], s)
    pg.goto(f"{B}/members/?next=/sc/"); pg.wait_for_timeout(600)
    check("fresh device ?next=/sc/: code first", order(pg) == "email-first" and pg.is_visible("#view-signin"), pg.url)
    pg.goto(f"{B}/sc/"); pg.wait_for_timeout(600)
    pg.click("a.btn[href*=\"next=/sc/\"]"); pg.wait_for_timeout(800)
    check("SC Sign in lands on Members sign-in, code first", "/members/" in pg.url and order(pg) == "email-first", pg.url)
    # 2. Fingerprint pressed on a fresh device: inline first-timer message, no toast
    pg.goto(f"{B}/members/#renew"); pg.wait_for_timeout(400)
    pg.click("#signin-bio"); pg.wait_for_timeout(2000)
    msg = pg.inner_text("#signin-bio-err") if pg.is_visible("#signin-bio-err") else ""
    check("fresh device fingerprint fails: inline 'isn't set up' message", "isn't set up for the club on this phone yet" in msg, msg)
    check("no toast for that failure", not pg.is_visible("#toast"))
    pg.goto(f"{B}/members/#card"); pg.wait_for_timeout(300)
    check("message clears on another signed-out tab", not pg.is_visible("#signin-bio-err"))
    # 3. Sign in by link, set up fingerprint
    pg.goto(f"{B}/members/#link:{token('robert.hennessey@example.com')}"); pg.wait_for_timeout(500)
    pg.click("#link-signin"); pg.wait_for_timeout(1500)
    check("first link sign-in offers fingerprint setup", pg.is_visible("#view-passkey"))
    pg.click("#passkey-yes"); pg.wait_for_timeout(2000)
    pk = pg.evaluate("localStorage.getItem('azav-passkey')")
    check("setup stores the passkey id", bool(pk) and pk != 'here', pk)
    icon = pg.eval_on_selector("#toast use", "u => u.getAttribute('href')")
    check("success toast keeps the check mark", icon == "#i-check", icon)
    # 4. Sign out: fingerprint first
    pg.goto(f"{B}/members/#profile"); pg.wait_for_timeout(800)
    pg.click("[data-sec=out]"); pg.wait_for_timeout(1200)
    pg.goto(f"{B}/members/#renew"); pg.wait_for_timeout(500)
    s = state(pg)
    check("after sign out: fingerprint first and primary, no note", s["order"] == "bio-first" and s["primary"] and not s["note"], s)
    pg.click("#signin-bio"); pg.wait_for_timeout(2500)
    check("fingerprint sign-in works", not pg.is_visible("#view-signin") and pg.evaluate("location.hash") == "#renew", pg.evaluate("location.hash"))
    # 5. Cleared storage, credential still on device: code first, but fingerprint still works and flips order
    pg.evaluate("localStorage.removeItem('azav-passkey')")
    pg.goto(f"{B}/members/#profile"); pg.wait_for_timeout(800)
    pg.click("[data-sec=out]"); pg.wait_for_timeout(1200)
    pg.goto(f"{B}/members/#renew"); pg.wait_for_timeout(500)
    check("cleared storage: code first", order(pg) == "email-first")
    pg.click("#signin-bio"); pg.wait_for_timeout(2500)
    check("cleared storage: secondary fingerprint button still signs in", not pg.is_visible("#view-signin"))
    check("and remembers this device again", bool(pg.evaluate("localStorage.getItem('azav-passkey')")))
    # 6. Remembered but credential gone from the device: the 'removed' message
    cdp.send("WebAuthn.clearCredentials", {"authenticatorId": aid})
    pg.goto(f"{B}/members/#profile"); pg.wait_for_timeout(800)
    pg.click("[data-sec=out]"); pg.wait_for_timeout(1200)
    pg.goto(f"{B}/members/#renew"); pg.wait_for_timeout(500)
    pg.click("#signin-bio"); pg.wait_for_timeout(2500)
    msg = pg.inner_text("#signin-bio-err") if pg.is_visible("#signin-bio-err") else ""
    check("remembered device, credential gone: 'removed from this phone' message", "was removed from this phone" in msg, msg)
    # 7. Remove device in Profile: order goes back to code first
    pg.goto(f"{B}/members/#link:{token('robert.hennessey@example.com')}"); pg.wait_for_timeout(500)
    pg.click("#link-signin"); pg.wait_for_timeout(1500)
    if pg.is_visible("#view-passkey"): pg.click("#passkey-no"); pg.wait_for_timeout(500)
    pg.goto(f"{B}/members/#profile"); pg.wait_for_timeout(800)
    n = pg.locator("[data-sec=remove]").count()
    pg.locator("[data-sec=remove]").first.click(); pg.wait_for_timeout(300)
    pg.locator("[data-sec=remove-yes]").first.click(); pg.wait_for_timeout(1200)
    check("Remove clears this device's memory", pg.evaluate("localStorage.getItem('azav-passkey')") is None, n)
    pg.click("[data-sec=out]"); pg.wait_for_timeout(1200)
    pg.goto(f"{B}/members/#renew"); pg.wait_for_timeout(500)
    check("after Remove and sign out: code first", order(pg) == "email-first")
    check("no script errors (phone)", not errs, errs)
    # 9. Computer: no 'phone' or 'tap' words on the sign-in screen
    c2 = b.new_context(viewport={"width": 1280, "height": 900}, user_agent=DESKTOP)
    p2 = c2.new_page(); e2 = []; p2.on("pageerror", lambda e: e2.append(str(e)))
    auth(p2)
    p2.goto(f"{B}/members/#renew"); p2.wait_for_timeout(600)
    txt = p2.inner_text("#view-signin")
    check("computer: code first", order(p2) == "email-first")
    check("computer: no 'phone' or 'tap' on sign-in", not re.search(r"\bphone\b|\btap\b", txt, re.I), re.findall(r"[^.]*\b(?:phone|tap)\b[^.]*", txt, re.I))
    p2.click("#signin-bio"); p2.wait_for_timeout(2000)
    msg = p2.inner_text("#signin-bio-err") if p2.is_visible("#signin-bio-err") else ""
    check("computer: failure says 'this computer'", "this computer" in msg, msg)
    check("no script errors (computer)", not e2, e2)
    b.close()
print(f"\n{sum(results)} of {len(results)} passed")
