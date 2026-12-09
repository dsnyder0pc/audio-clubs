"""QA for the SC app fixes from the 2026-12-09 UX review: the door puts its real work first,
welcome calls lead with the call (and approve within it), risky changes ask in the app's own
panel, a member's record leads with what their status calls for, and Payments shows only real
totals. Run against the local server, freshly seeded, with these roles given:

  manage.py grant_role gary.morales@example.com greeter
  manage.py grant_role linda.park@example.com welcome_caller
  manage.py grant_role hal.simmons@example.com treasurer
  manage.py grant_role ray.lindqvist@example.com president

  python tools/qa_sc_review.py
It changes the local data (approves the first new member waiting, ends Gary's role, records a payment), so
reseed before running it again.
"""
import pathlib, re, subprocess, sys
from playwright.sync_api import sync_playwright

BASE = "http://localhost:8765"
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
    dialogs = []

    def session(email):
        pg = b.new_context(viewport={"width": 390, "height": 844}).new_page()
        pg.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
        pg.goto(f"{BASE}/members/#link:{token(email)}"); pg.click("#link-signin"); pg.wait_for_load_state("networkidle")
        return pg

    def go(pg, tab):
        pg.goto(f"{BASE}/sc/#{tab}"); pg.reload(); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(500)

    # 1 and 7. Door: real work first, one count, self check-in as one line.
    pg = session("gary.morales@example.com"); go(pg, "door")
    order = pg.evaluate("[...document.querySelectorAll('#view-door #self-line, #view-door #scan-card')].map(e => e.id)")
    check("door: self check-in line sits above scanning, in the header", order == ["self-line", "scan-card"], str(order))
    check("door: self check-in is a line, not a card", pg.locator("#self-card").count() == 0)
    check("door: one count line when empty", "No one has checked in" in pg.inner_text("#door-count") and pg.is_hidden("#checkin-card"), pg.inner_text("#door-count"))
    pg.click("#self-line-btn"); pg.wait_for_timeout(600)
    check("door: after checking in, the line says when", "You checked in at" in pg.inner_text("#self-line") and pg.is_hidden("#self-line-btn"), pg.inner_text("#self-line"))
    pg.locator('[data-tab="door"]').click(); pg.wait_for_timeout(600)
    check("door: the list shows once someone is in", pg.is_visible("#checkin-card") and "1 checked in" in pg.inner_text("#door-count"))
    go(pg, "settings")
    check("settings: no second Check myself in button", pg.locator("#view-settings [data-self-checkin]").count() == 0)

    # 2 and 3. Welcome: Log a call leads; nothing preselected; approve within the call.
    pg = session("linda.park@example.com"); go(pg, "welcome")
    first = pg.locator("#queue .btn-primary").first.inner_text()
    check("welcome: Log a call is the main button", first == "Log a call", first)
    pg.locator("#queue [data-q='call']").first.click(); pg.wait_for_timeout(300)
    check("call: nothing picked at first", pg.locator("#call-outcome [aria-checked='true']").count() == 0)
    check("call: Save waits for a pick", pg.is_disabled("#call-ok") and pg.is_visible("#call-pick"))
    pg.click("#call-outcome [data-outcome='Left a message']")
    check("call: a message doesn't offer approval", pg.is_hidden("#call-approve-row") and pg.inner_text("#call-ok") == "Save")
    pg.click("#call-outcome [data-outcome='Talked with them']")
    check("call: a talk offers approval, on by default", pg.is_visible("#call-approve-row") and pg.inner_text("#call-ok") == "Save and approve")
    check("call: the approval says when the year starts", "12 months start today" in pg.inner_text("#call-approve-row"))
    pg.click("#call-approve")
    check("call: turning approval off makes it a plain save", pg.inner_text("#call-ok") == "Save")
    pg.click("#call-approve")
    who = pg.inner_text("#call-title").replace("Call with ", "")
    before = pg.locator("#queue article").count()
    pg.click("#call-ok"); pg.wait_for_timeout(900)
    check("call: Save and approve approves them", pg.locator("#queue article").count() == before - 1 and "is a member through" in pg.inner_text("#toast-msg"), f"{who}: {pg.inner_text('#toast-msg')}")

    # 4 and 5. Officer: End role asks in the app's panel; a due member's record leads with renewal.
    pg = session("ray.lindqvist@example.com"); go(pg, "settings")
    # The Roles card lists people; End role lives on the person's record (ux-review 2026-12-09).
    check("roles card: no End role buttons in the list", pg.locator("#role-holders [data-end], #role-holders .btn").count() == 0)
    holders = pg.locator("#role-holders [data-id]").count()
    pg.locator("#role-holders [data-id]").first.click(); pg.wait_for_timeout(900)
    pg.locator("#member-body [data-m='end']").first.click(); pg.wait_for_timeout(300)
    check("end role: asks in the app's own panel", pg.is_visible("#ask-scrim") and not dialogs, pg.inner_text("#ask-title"))
    pg.click("#ask-no"); pg.wait_for_timeout(500)
    check("end role: Cancel keeps the role", pg.locator("#member-body [data-m='end']").count() >= 1 and pg.is_hidden("#ask-scrim"))
    pg.locator("#member-body [data-m='end']").first.click(); pg.wait_for_timeout(300); pg.click("#ask-ok"); pg.wait_for_timeout(1200)
    pg.keyboard.press("Escape"); go(pg, "settings")
    check("end role: confirming ends it", pg.locator("#role-holders [data-id]").count() == holders - 1, pg.inner_text("#toast-msg"))
    go(pg, "members")
    pg.locator("#member-list [data-id]").first.click(); pg.wait_for_timeout(600)
    main = pg.locator("#member-body .btn-primary").all_inner_texts()
    check("record: a due member's main button is the renewal link", main == ["Email a renewal link"], str(main))
    check("record: Edit is not the main button", pg.locator("#member-body [data-m='edit'].btn-secondary").count() == 1)
    pg.locator("#member-body [data-m='end'], #member-body [data-m='give']").count()  # present for officers

    # 6. Payments: Record first, no rows of zeros, real totals after a payment.
    pg = session("hal.simmons@example.com"); go(pg, "payments")
    check("payments: the title matches the tab", pg.inner_text("#payments-title") == "Payments")
    order = pg.evaluate("[...document.querySelectorAll('#view-payments #pay-search, #view-payments #pay-sums')].map(e => e.id)")
    check("payments: Record a payment comes first", order == ["pay-search", "pay-sums"], str(order))
    check("payments: no $0.00 rows when nothing came in", "$0.00" not in pg.inner_text("#view-payments"))
    pg.fill("#pay-search", "Denise"); pg.wait_for_timeout(800); pg.locator("#pay-results [data-id]").first.click(); pg.wait_for_timeout(400)
    pg.click("#pay-ok") if pg.locator("#pay-ok").count() else pg.locator("#pay-scrim .btn-primary").first.click()
    pg.wait_for_timeout(900)
    sums = pg.inner_text("#pay-sums")
    check("payments: one cash payment reads as a sentence", "Cash, 1 payment" in sums and "$35.00" in sums and "Total" not in sums, sums.replace("\n", " "))

    # 8. No role.
    pg = session("robert.hennessey@example.com"); go(pg, "door")
    check("no role: says officers give roles", "Club officers give roles" in pg.inner_text("body"))
    check("no browser pop-ups anywhere", not dialogs, str(dialogs))
    b.close()

print(f"\n{sum(results)} of {len(results)} passed")
sys.exit(0 if all(results) else 1)
