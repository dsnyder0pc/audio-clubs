"""QA for the audit log's member filters (owner, 2026-12-18; DESIGN.md D21): everything one member
did ("Done by a member"), and everything done to one member's record ("Done to a member"), on a
phone, a tablet and a computer. Run against the local server, freshly seeded, with these roles given:

  manage.py grant_role linda.park@example.com secretary
  manage.py grant_role hal.simmons@example.com treasurer

  python tools/qa_audit_person.py [--shots DIR]
The Treasurer opens a member's record, then the Secretary looks for everything the Treasurer did.
It only reads records and the log (each look adds audit entries), so it can run again without reseeding.
"""
import argparse, os, pathlib, re, subprocess, sys
from playwright.sync_api import sync_playwright

BASE = os.environ.get("QA_BASE", "http://localhost:8765")
SERVER = pathlib.Path(__file__).resolve().parent.parent / "server"
ANDROID = "Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"
TABLET = "Mozilla/5.0 (Linux; Android 15; SM-X710) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
DEVICES = {
    "phone": dict(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, user_agent=ANDROID),
    "tablet": dict(viewport={"width": 800, "height": 1280}, screen={"width": 800, "height": 1280}, has_touch=True, user_agent=TABLET),
    "computer": dict(viewport={"width": 1280, "height": 900}),
}
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))


def token(email):
    out = subprocess.run([sys.executable, "manage.py", "signin_link", email], cwd=SERVER,
                         capture_output=True, text=True, check=True).stdout
    return re.search(r"#link:(\S+)", out).group(1)


ap = argparse.ArgumentParser()
ap.add_argument("--shots")
a = ap.parse_args()
shots = pathlib.Path(a.shots) if a.shots else None

with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/chromium")

    def session(email, device, tab):
        pg = b.new_context(**DEVICES[device]).new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(f"{BASE}/members/#link:{token(email)}"); pg.click("#link-signin"); pg.wait_for_load_state("networkidle")
        pg.goto(f"{BASE}/sc/#{tab}"); pg.reload(); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(500)
        return pg, errors

    def shot(pg, name):
        if shots:
            shots.mkdir(parents=True, exist_ok=True)
            pg.screenshot(path=str(shots / f"{name}.png"))

    # The Treasurer opens Robert's record: a view, which the Changes filter alone would hide.
    pg, _ = session("hal.simmons@example.com", "phone", "members")
    pg.locator("#member-list [data-id]", has_text="Robert Hennessey").first.click(); pg.wait_for_timeout(600)
    check("treasurer: the record has no audit log button (it lives in the log's filters)", pg.locator('#member-body [data-m="audit"]').count() == 0)
    pg.context.close()

    for device in DEVICES:
        pg, errors = session("linda.park@example.com", device, "settings")
        pg.click("[data-audit]"); pg.wait_for_timeout(600)
        check(f"{device}: the log opens on Changes, for everyone", pg.is_hidden("#audit-person") and pg.inner_text("#audit-filter-btn") == "Filters (1 on)")
        check(f"{device}: names in entries are plain text, not links", pg.locator("#audit-list button, #audit-list a").count() == 0)
        pg.click("#audit-filter-btn")
        check(f"{device}: Done by a member comes before Done to a member",
              pg.evaluate("[...document.querySelectorAll('[data-audit-who] h3')].map(h => h.textContent)") == ["Done by a member", "Done to a member"])
        # Typing a name asks nothing of the server, so it adds nothing to the log.
        asked = []
        pg.on("request", lambda r: asked.append(r.url) if "/api/" in r.url else None)
        pg.fill('[data-who-q="by"]', "ha"); pg.wait_for_timeout(300)
        check(f"{device}: typing a name asks the server nothing", not asked, str(asked[:2]))
        found = pg.locator('[data-who-results="by"] [data-who-pick]').all_inner_texts()
        check(f"{device}: matches come from people in the log", "Hal Simmons" in found, str(found))
        pg.fill('[data-who-q="by"]', "zzz"); pg.wait_for_timeout(200)
        check(f"{device}: no match says so", "No one by that name" in pg.inner_text('[data-who-results="by"]'))
        pg.fill('[data-who-q="by"]', "hal sim"); pg.wait_for_timeout(200)
        shot(pg, f"{device}-1-typing")
        pg.locator('[data-who-results="by"] [data-who-pick]', has_text="Hal Simmons").click(); pg.wait_for_timeout(700)
        texts = pg.locator("#audit-list li").all_inner_texts()
        check(f"{device}: only what Hal did", texts and all(t.startswith("Hal Simmons") for t in texts), f"{len(texts)} entries")
        check(f"{device}: views included (picking someone shows everything)", any("opened Robert Hennessey's record" in t for t in texts)
              and pg.locator('[data-audit-pills] [aria-pressed="true"]').count() == 0)
        check(f"{device}: the line above the list says whose", pg.inner_text("#audit-person-text") == "Only what Hal Simmons did.", pg.inner_text("#audit-person-text"))
        check(f"{device}: picking closes the filters, so the list shows", pg.is_hidden("#audit-filter") and pg.inner_text("#audit-filter-btn") == "Filters (1 on)"
              and pg.locator("#audit-list li").first.is_visible())
        shot(pg, f"{device}-2-done-by-hal")
        pg.click("#audit-filter-btn")
        check(f"{device}: the picked filter can be cleared", pg.locator('[data-who-clear="by"]').is_visible())
        # A kind within one member.
        pg.click('[data-audit-pills] [data-show="changes"]'); pg.wait_for_timeout(600)
        texts = pg.locator("#audit-list li:not(.empty)").all_inner_texts()
        empty = pg.locator("#audit-list li.empty").all_inner_texts()
        check(f"{device}: kinds work within one member", all(t.startswith("Hal Simmons") for t in texts) and not any("opened" in t for t in texts)
              and (texts or empty == ["No changes match these filters yet."]), (texts or empty)[:1])
        pg.click('[data-audit-pills] [data-show="changes"]'); pg.wait_for_timeout(600)
        # Both: what Hal did to Robert.
        pg.fill('[data-who-q="to"]', "rob"); pg.wait_for_timeout(200)
        pg.locator('[data-who-results="to"] [data-who-pick]', has_text="Robert Hennessey").click(); pg.wait_for_timeout(700)
        texts = pg.locator("#audit-list li").all_inner_texts()
        check(f"{device}: both filters together", texts and all(t.startswith("Hal Simmons") and "Robert Hennessey" in t for t in texts), str(texts[:1]))
        check(f"{device}: the line says both", pg.inner_text("#audit-person-text") == "Only what Hal Simmons did to Robert Hennessey's record, or saw of it.")
        pg.click("#audit-filter-btn"); pg.click('[data-who-clear="by"]'); pg.wait_for_timeout(700)
        texts = pg.locator("#audit-list li").all_inner_texts()
        check(f"{device}: clearing Done by leaves Done to", pg.inner_text("#audit-person-text") == "Only what was done to Robert Hennessey's record."
              and texts and all("Robert Hennessey" in t for t in texts))
        check(f"{device}: after clearing, the name box is back", pg.locator('[data-who-q="by"]').is_visible())
        pg.click("#audit-filter-btn"); pg.wait_for_timeout(200)
        check(f"{device}: with the filters closed, the line still shows", pg.is_visible("#audit-person") and pg.inner_text("#audit-filter-btn") == "Filters (1 on)")
        shot(pg, f"{device}-3-done-to-robert-closed")
        pg.click("[data-audit-everyone]"); pg.wait_for_timeout(600)
        check(f"{device}: Show everyone's entries clears the member filters", pg.is_hidden("#audit-person") and pg.inner_text("#audit-filter-btn") == "Filters")
        # The Secretary's own looks are recorded, in words.
        pg.click("#audit-filter-btn"); pg.click('[data-audit-pills] [data-show="views"]'); pg.wait_for_timeout(600)
        texts = pg.locator("#audit-list li").all_inner_texts()
        check(f"{device}: looking at what Hal did is itself listed", any("Linda Park looked at what Hal Simmons did, in the audit log" in t for t in texts))
        tap = pg.inner_text("[data-audit-tap]")
        check(f"{device}: says {'Click' if device == 'computer' else 'Tap'}", tap == ("Click" if device == "computer" else "Tap"), tap)
        # Reopening from Settings starts afresh.
        pg.click("#audit-scrim [data-close]"); pg.click("[data-audit]"); pg.wait_for_timeout(600)
        check(f"{device}: reopening starts on Changes, for everyone", pg.is_hidden("#audit-person") and pg.inner_text("#audit-filter-btn") == "Filters (1 on)")
        check(f"{device}: no script errors", not errors, "; ".join(errors[:2]))
        pg.context.close()
    b.close()

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
