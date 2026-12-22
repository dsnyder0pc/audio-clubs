"""Changes made elsewhere show on the next tab tap, without a refresh (owner, 2026-12-20).

An officer logs a welcome call, corrects a name or gives a role, and the member's open app shows it on
their next tab tap or when they come back to the app, never while they're typing. Also checks that
saving one field doesn't put back an older copy of another (a name an officer corrected meanwhile).

Run it against the local server only, from a fresh seed (it changes the sample data):

  cd server && python manage.py flush --no-input && python manage.py seed_demo
  python ../tools/qa_fresh.py
"""
import os, re, subprocess, sys, pathlib
from playwright.sync_api import sync_playwright
BASE = os.environ.get("QA_BASE", "http://localhost:8765")
SERVER = pathlib.Path(__file__).resolve().parent.parent / "server"
AND = "Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"
def manage(*a, stdin=None):
    return subprocess.run([sys.executable, "-W", "ignore", "manage.py", *a], cwd=SERVER, capture_output=True, text=True, input=stdin).stdout
def shell(code): manage("shell", stdin=code)
def token(email): return re.search(r"#link:(\S+)", manage("signin_link", email)).group(1)
ok = fail = 0
def check(name, cond, extra=""):
    global ok, fail
    ok += bool(cond); fail += not cond; print(("PASS " if cond else "FAIL ") + name, "" if cond else extra)
def stale(pg): pg.evaluate("meAt = 0")
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/usr/bin/chromium"))
    c = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, user_agent=AND)
    pg = c.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(f"{BASE}/members/#link:{token('tom.reyes@example.com')}"); pg.click("#link-signin"); pg.wait_for_load_state("networkidle")
    if pg.is_visible("#view-passkey"): pg.click("#passkey-no")
    pg.goto(f"{BASE}/members/#members"); pg.wait_for_timeout(1200)
    check("new member sees counts, not names", pg.is_visible("#mf-candidate") and not pg.is_visible("#mf-finder"))
    pg.evaluate("window.__views = 0; document.addEventListener('view', () => window.__views++)")
    # Nothing changed: a tap asks, finds nothing new, and doesn't redraw twice.
    stale(pg); pg.click(".tab[data-tab=meetings]"); pg.wait_for_timeout(800)
    check("no change: one redraw only (the tab's own)", pg.evaluate("window.__views") == 1, pg.evaluate("window.__views"))
    # A welcome call logged in Running the club.
    shell("from club.models import Person; Person.objects.filter(email='tom.reyes@example.com').update(awaiting_welcome=False)")
    pg.click(".tab[data-tab=members]"); pg.wait_for_timeout(1000)
    check("within 20 seconds: not asked again", pg.is_visible("#mf-candidate"))
    stale(pg); pg.click(".tab[data-tab=meetings]"); pg.click(".tab[data-tab=members]"); pg.wait_for_timeout(1500)
    check("welcome call shows on the next tap", pg.is_visible("#mf-finder") and not pg.is_visible("#mf-candidate") and pg.locator("#mf-list .fc-name").count() > 0)
    # A name corrected by an officer, while the member is typing in My system: nothing redraws under them.
    pg.click(".tab[data-tab=profile]"); pg.wait_for_timeout(600)
    pg.click("#p-note"); pg.keyboard.type("Klipsch La Scala")
    shell("from club.models import Person; Person.objects.filter(email='tom.reyes@example.com').update(name='Tomas Reyes')")
    stale(pg); pg.evaluate("recheckMe()"); pg.wait_for_timeout(800)
    check("typing: no redraw, the note kept", pg.input_value("#p-note").endswith("Klipsch La Scala") and "Tomas" not in pg.inner_text("[data-me-fullname]"))
    pg.click(".tab[data-tab=meetings]"); pg.wait_for_timeout(1500)   # leaving Profile saves the note
    stale(pg); pg.click(".tab[data-tab=profile]"); pg.wait_for_timeout(1500)
    check("after the save, the new name shows", "Tomas Reyes" in pg.inner_text("[data-me-fullname]"), pg.inner_text("[data-me-fullname]"))
    check("and the note is still there", pg.input_value("#p-note").endswith("Klipsch La Scala"))
    # Coming back to the app.
    shell("from club.models import Person; Person.objects.filter(email='tom.reyes@example.com').update(nickname='Tommy')")
    stale(pg)
    pg.evaluate("Object.defineProperty(document, 'visibilityState', {value: 'visible', configurable: true}); document.dispatchEvent(new Event('visibilitychange'))")
    pg.wait_for_timeout(1500)
    check("coming back to the app shows it", "Tommy" in pg.inner_text("[data-me-fullname]"), pg.inner_text("[data-me-fullname]"))
    check("no page errors (My club)", not errs, errs)

    # Running the club: a role given elsewhere shows on the next tab tap.
    manage("grant_role", "robert.hennessey@example.com", "greeter")
    c2 = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, user_agent=AND)
    sc = c2.new_page(); e2 = []; sc.on("pageerror", lambda e: e2.append(str(e)))
    sc.goto(f"{BASE}/members/#link:{token('robert.hennessey@example.com')}"); sc.click("#link-signin"); sc.wait_for_load_state("networkidle")
    sc.goto(f"{BASE}/sc/"); sc.wait_for_timeout(1500)
    check("greeter: no Payments tab", not sc.is_visible(".tab[data-tab=payments]"))
    manage("grant_role", "robert.hennessey@example.com", "treasurer")
    sc.evaluate("meAt = 0"); sc.click(".tab[data-tab=settings]"); sc.wait_for_timeout(1500)
    check("treasurer role shows on the next tap", sc.is_visible(".tab[data-tab=payments]"))
    check("still on the tab tapped", sc.is_visible("#view-settings"))
    check("no page errors (Running the club)", not e2, e2)
print(f"{ok} of {ok + fail} passed")
sys.exit(1 if fail else 0)
