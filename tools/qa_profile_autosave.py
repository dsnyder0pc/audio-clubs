"""QA for My Profile: each change saves as soon as it's made (2026-12-09). Browser checks the
Django tests can't make. Run against the local server with seed_demo data, as in the qa-test
skill, using the Python that has Django and Playwright:

  python tools/qa_profile_autosave.py
"""
import os, pathlib, re, subprocess, sys
from playwright.sync_api import sync_playwright

BASE = os.environ.get("QA_BASE", "http://localhost:8765")
SERVER = pathlib.Path(__file__).resolve().parent.parent / "server"
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))


def token(email):
    out = subprocess.run([sys.executable, "manage.py", "signin_link", email], cwd=SERVER,
                         capture_output=True, text=True, check=True).stdout
    return re.search(r"#link:(\S+)", out).group(1)


with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/chromium")
    pg = b.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    posts = []
    pg.on("request", lambda r: posts.append(r) if r.method == "POST" and r.url.endswith("/api/profile") else None)
    pg.goto(f"{BASE}/members/#link:{token('robert.hennessey@example.com')}")
    pg.click("#link-signin"); pg.wait_for_load_state("networkidle")
    me = lambda: pg.evaluate("fetch('/api/me').then(r => r.json()).then(j => j.person)")
    toast = lambda: pg.inner_text("#toast-msg")

    def profile():
        pg.goto(f"{BASE}/members/#profile"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(300)

    profile()
    check("no Save changes button at the bottom", pg.locator("#p-save").count() == 0)

    # A. Done on an address saves it.
    pg.click('#address-card [data-act="edit-addr"][data-i="0"]')
    pg.fill("#pa0-l1", "13732 W Forest Pleasant Pl")
    pg.click('#address-card [data-act="done-addr"]'); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(300)
    check("Done on address saves", me()["addresses"][0]["line1"] == "13732 W Forest Pleasant Pl", toast())
    check("toast confirms the address", "Address saved" in toast(), toast())

    # B. Leaving the tab with an address open keeps it (the owner's case).
    pg.click('#address-card [data-act="edit-addr"][data-i="0"]')
    pg.fill("#pa0-l1", "100 N Leaving Tab Rd")
    pg.click('.tab[data-tab="members"]'); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(500)
    check("leaving Profile with an open address saves it", me()["addresses"][0]["line1"] == "100 N Leaving Tab Rd")

    # C. Quick pill taps are one save, and they stick.
    profile(); n = len(posts); before = set(me()["interests"])
    pills = pg.locator('[data-pills="profile"] .pill')
    pills.nth(3).click(); pills.nth(4).click(); pills.nth(5).click()
    pg.wait_for_timeout(1500)
    after = set(me()["interests"])
    check("three quick pill taps make one save", len(posts) - n == 1, f"{len(posts) - n} saves")
    check("pill changes are saved", after != before and len(after ^ before) == 3, f"{sorted(after ^ before)}")

    # D. A switch saves.
    was = me()["sharing"].get("phone", False)
    pg.click("#s-phone"); pg.wait_for_timeout(1500)
    check("a sharing switch saves", me()["sharing"].get("phone") == (not was))

    # E. The note: Save button appears, saves; and leaving the box saves.
    pg.fill("#p-note", "A Rega P3 and some Quads.")
    check("note Save button shows while there's something to save", pg.is_visible("#p-note-save"))
    pg.click("#p-note-save"); pg.wait_for_timeout(600)
    check("note Save button saves", me()["system_note"] == "A Rega P3 and some Quads.")
    check("note Save button hides after saving", not pg.is_visible("#p-note-save"))
    pg.fill("#p-note", "Changed, then tapped elsewhere.")
    pg.click("#profile-title"); pg.wait_for_timeout(600)
    check("leaving the note box saves it", me()["system_note"] == "Changed, then tapped elsewhere.")

    # F. A save doesn't wipe an address being typed.
    pg.click('#address-card [data-act="edit-addr"][data-i="0"]')
    pg.fill("#pa0-l1", "half typed")
    pills.nth(6).click(); pg.wait_for_timeout(1500)
    check("a pill save leaves the open address alone", pg.is_visible("#pa0-l1") and pg.input_value("#pa0-l1") == "half typed")
    pg.click('#address-card [data-act="cancel-addr"]')

    # G. Typing in the note while a pill save happens keeps the typing.
    pg.fill("#p-note", "typing")
    pg.evaluate("document.querySelector('#s-email').click()")  # no blur, like a save arriving mid-typing
    pg.wait_for_timeout(1500)
    check("a save mid-typing keeps the note text", pg.input_value("#p-note") == "typing", pg.input_value("#p-note"))

    # H. A refused email reopens the contact card with what was typed.
    pg.click('#contact-card [data-act="edit-contact"]')
    pg.fill("#pc-email", "gary.morales@example.com")  # someone else's
    pg.click('#contact-card [data-act="done-contact"]'); pg.wait_for_timeout(800)
    check("a refused email says why", "already uses" in toast(), toast())
    check("and reopens the card with it", pg.is_visible("#pc-email") and pg.input_value("#pc-email") == "gary.morales@example.com")
    check("the email wasn't changed", me()["email"] == "robert.hennessey@example.com")
    pg.fill("#pc-email", "robert.hennessey@example.com")
    pg.click('#contact-card [data-act="done-contact"]'); pg.wait_for_timeout(800)

    # I. Leaving with an incomplete address keeps the card open and says so.
    pg.click('#address-card [data-act="edit-addr"][data-i="0"]')
    pg.fill("#pa0-l1", "")
    pg.click('.tab[data-tab="meetings"]'); pg.wait_for_timeout(600)
    check("an incomplete address isn't saved", me()["addresses"][0]["line1"] == "100 N Leaving Tab Rd")
    check("and the member is told", "isn't saved yet" in toast(), toast())

    # K. A new email address waits for the code sent to it (DESIGN.md D14).
    def outbox_code(to):
        out = subprocess.run([sys.executable, "manage.py", "shell", "-c",
                              f"from club.models import OutboxEmail; print(OutboxEmail.objects.filter(to='{to}').order_by('-id').first().body)"],
                             cwd=SERVER, capture_output=True, text=True, check=True).stdout
        return re.search(r"\b(\d{6})\b", out).group(1)
    profile()
    pg.click('#contact-card [data-act="edit-contact"]')
    pg.fill("#pc-email", "bob.new@example.org")
    pg.click('#contact-card [data-act="done-contact"]'); pg.wait_for_timeout(900)
    check("a new email isn't used until confirmed", me()["email"] == "robert.hennessey@example.com" and me()["email_pending"] == "bob.new@example.org")
    check("the card asks for the code", pg.is_visible("#pc-code") and "bob.new@example.org" in pg.inner_text("[data-email-pending]"), toast())
    pg.fill("#pc-code", "000000"); pg.click('#contact-card [data-act="email-confirm"]'); pg.wait_for_timeout(600)
    check("a wrong code says so and changes nothing", "doesn't match" in toast() and me()["email"] == "robert.hennessey@example.com", toast())
    pg.fill("#pc-code", outbox_code("bob.new@example.org")); pg.click('#contact-card [data-act="email-confirm"]'); pg.wait_for_timeout(800)
    check("the right code switches the address", me()["email"] == "bob.new@example.org" and pg.locator("[data-email-pending]").count() == 0, toast())
    pg.click('#contact-card [data-act="edit-contact"]')
    pg.fill("#pc-email", "robert.hennessey@example.com")
    pg.click('#contact-card [data-act="done-contact"]'); pg.wait_for_timeout(900)
    pg.click('#contact-card [data-act="email-cancel"]'); pg.wait_for_timeout(600)
    check("Keep my old address cancels the change", me()["email"] == "bob.new@example.org" and not me()["email_pending"], toast())
    pg.click('#contact-card [data-act="edit-contact"]')
    pg.fill("#pc-email", "robert.hennessey@example.com")
    pg.click('#contact-card [data-act="done-contact"]'); pg.wait_for_timeout(900)
    pg.fill("#pc-code", outbox_code("robert.hennessey@example.com")); pg.click('#contact-card [data-act="email-confirm"]'); pg.wait_for_timeout(800)

    # J. Switching away from the app saves a pending change.
    profile(); n = len(posts)
    pills.nth(7).click()
    pg.evaluate("Object.defineProperty(document, 'hidden', {value: true, configurable: true}); document.dispatchEvent(new Event('visibilitychange'))")
    pg.wait_for_timeout(300)
    check("putting the app away saves at once", len(posts) - n == 1)
    b.close()

print(f"\n{sum(results)} of {len(results)} passed")
sys.exit(0 if all(results) else 1)
