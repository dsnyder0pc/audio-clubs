"""QA for D19 (2026-12-15): a new member is a full member from the day they pay, and sees other
members' names once the club has welcomed them, by a welcome call logged as "Talked with them" or
a greeter checking them in. Undoing that check-in takes the welcome back. Run against the local
server, freshly seeded, with these roles (as in the qa-test skill):

  manage.py grant_role gary.morales@example.com greeter
  manage.py grant_role linda.park@example.com welcome_caller
  manage.py grant_role hal.simmons@example.com secretary

  python tools/qa_welcome.py
It changes the local data (a new member joins, Mike is welcomed, Tom is checked in and undone), so
reseed before running it again.
"""
import os, pathlib, re, subprocess, sys, time
from playwright.sync_api import sync_playwright

BASE = os.environ.get("QA_BASE", "http://localhost:8765")
SERVER = pathlib.Path(__file__).resolve().parent.parent / "server"
ANDROID = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"
DEVICES = {"phone": dict(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, user_agent=ANDROID),
           "tablet": dict(viewport={"width": 800, "height": 1280}, has_touch=True, user_agent=ANDROID.replace(" Mobile", "")),
           "computer": dict(viewport={"width": 1280, "height": 900})}
# Words from the old candidate stage (A6) that must not reach a screen any more.
OLD = re.compile(r"candidate|\bA6\b|approve (them|you)|approved member|approval|12 months start|after your welcome call|year starts after", re.I)
R = []


def check(name, ok, detail=""):
    ok = bool(ok)
    R.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))


def token(email):
    out = subprocess.run([sys.executable, "manage.py", "signin_link", email], cwd=SERVER,
                         capture_output=True, text=True, check=True).stdout
    return re.search(r"#link:(\S+)", out).group(1)


def db(code):
    out = subprocess.run([sys.executable, "manage.py", "shell", "-c", code], cwd=SERVER,
                         capture_output=True, text=True, check=True).stdout.strip()
    return out.splitlines()[-1] if out else ""  # the last line: Django's shell may print a banner first


def welcomed(email):
    return db(f"from club.models import Person; from club import rules; "
              f"print(rules.welcomed(Person.objects.get(email='{email}')))") == "True"


with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/chromium")
    errs = []

    def session(email=None, device="phone"):
        pg = b.new_context(**DEVICES[device]).new_page()
        pg.on("pageerror", lambda e: errs.append(str(e)))
        if email:
            pg.goto(f"{BASE}/members/#link:{token(email)}"); pg.click("#link-signin"); pg.wait_for_load_state("networkidle")
        return pg

    def go(pg, app, tab):
        pg.goto(f"{BASE}/{app}/#{tab}"); pg.reload(); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(700)

    def visible_text(pg):
        return pg.evaluate("document.querySelector('main').innerText")

    # 1. Joining in the Members app: a member from today, with the welcome still to come.
    pg = session()
    pg.goto(f"{BASE}/members/#join"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(300)
    pg.locator("#view-join [data-next]:visible").first.click(); pg.wait_for_timeout(400)
    email = f"nora.{time.time_ns()}@example.org"
    pg.fill("#j-name", "Nora O'Brien"); pg.fill("#j-email", email); pg.fill("#j-phone", "(623) 555-0123")
    pg.fill("#j-a1", "1 Example Way"); pg.fill("#j-city", "Sun City West"); pg.fill("#j-zip", "85375")
    pg.locator("#view-join [data-next]:visible").first.click(); pg.wait_for_timeout(400)
    summary = pg.inner_text("#view-join [data-step='3']") if pg.locator("#view-join [data-step='3']").count() else ""
    check("join summary: no wait before the year starts", not OLD.search(summary), OLD.search(summary) and OLD.search(summary).group(0))
    pg.locator("[data-paypal='join']:visible").first.click(); pg.wait_for_timeout(800)
    nxt = pg.inner_text("#pp-next")
    check("pay sheet: next payment is a date a year out, not 'after your welcome call'", "welcome" not in nxt.lower(), nxt)
    pg.click("#pp-confirm"); pg.wait_for_timeout(1500)
    done = pg.inner_text("#view-join [data-step='4']")
    check("done screen: a member now, with an end date", "You're a member now" in done and re.search(r"runs through \w+ \d+, 20\d\d", done), done[:200])
    check("done screen: the welcome step is shown", pg.is_visible("[data-welcome-step]"))
    check("done screen: names after the welcome, by call or first meeting", "first meeting" in done)
    check("done screen: no old A6 words", not OLD.search(done), OLD.search(done) and OLD.search(done).group(0))
    check("new member: not welcomed yet", not welcomed(email))
    go(pg, "members", "members")
    check("Members tab: counts, not names, before the welcome", pg.is_visible("#mf-candidate") and pg.is_hidden("#mf-finder"))
    check("Members tab: says how the welcome comes", "first meeting" in pg.inner_text("#mf-candidate"), pg.inner_text("#mf-candidate")[:160])
    go(pg, "members", "card")
    card = pg.inner_text("#view-meetings")
    check("Meetings: a current member", "Current" in card or "Member through" in card, card[:200])
    check("Meetings: no scanner before the welcome", pg.is_hidden("#met-card"))
    check("Meetings: 'A member since', not 'Joined'", "A member since" in card)
    go(pg, "members", "renew")
    renew = pg.inner_text("#view-renew")
    check("Renew: an ordinary renewal date, no 'set at your welcome call'", re.search(r"\w+ \d+, 20\d\d", renew) and not OLD.search(renew), renew[:200])
    go(pg, "members", "profile")
    prof = visible_text(pg)
    check("Profile: no old A6 words", not OLD.search(prof), OLD.search(prof) and OLD.search(prof).group(0))

    # 2. A welcome caller talks with them: names unlock.
    sc = session("linda.park@example.com")
    go(sc, "sc", "welcome")
    q = sc.inner_text("#queue")
    check("Welcome tab: the new member is waiting", "Nora O'Brien" in q)
    check("Welcome tab: no A6 notice", sc.locator("#a6-on, #a6-off").count() == 0)
    intro = sc.inner_text("#calls-section")
    check("Welcome tab: no old A6 words", not OLD.search(intro), OLD.search(intro) and OLD.search(intro).group(0))
    card_btn = sc.locator("#queue article", has_text="Nora O'Brien").locator("[data-q='call']")
    card_btn.click(); sc.wait_for_timeout(300)
    sc.click("#call-outcome [data-outcome='Talked with them']")
    check("call panel: says what saving does", "other members' names" in sc.inner_text("#call-welcome-what"))
    check("call panel: no old A6 words", not OLD.search(sc.inner_text("#call-scrim")), sc.inner_text("#call-scrim")[:200])
    sc.click("#call-ok"); sc.wait_for_timeout(1000)
    check("call saved: welcomed, toast says so", "is welcomed" in sc.inner_text("#toast-msg"), sc.inner_text("#toast-msg"))
    check("call saved: off the waiting list, on Welcomed today",
          "Nora O'Brien" not in sc.inner_text("#queue") and "Nora O'Brien" in sc.inner_text("#approved-card"))
    check("new member: welcomed", welcomed(email))
    mail = db("from club.models import OutboxEmail; m = OutboxEmail.objects.order_by('-id').first(); print(m.to, '|', m.subject)")
    check("an email tells them", mail.startswith(email), mail)
    go(pg, "members", "members")
    # Nora's sample address has no map point (GEOCODER=off), so the list waits on her address.
    check("Members tab after the welcome: the finder, not counts", pg.is_hidden("#mf-candidate") and (pg.is_visible("#mf-finder") or pg.is_visible("#mf-missing")))
    go(pg, "members", "card")
    check("Meetings after the welcome: the scanner appears", pg.is_visible("#met-card"))

    # 3. The door: a greeter's check-in welcomes Tom; Undo takes it back.
    tom = "tom.reyes@example.com"
    check("Tom: not welcomed at the start", not welcomed(tom))
    door = session("gary.morales@example.com")
    go(door, "sc", "door")
    door.fill("#door-search", "Tom"); door.wait_for_timeout(900)
    door.locator("#door-results [data-id]").first.click(); door.wait_for_timeout(900)
    res = door.inner_text("#result")
    check("door: Tom comes in, as a new member to welcome", "Welcome in" in res and "say hello" in res.lower(), res[:240])
    check("door: no old A6 words", not OLD.search(res), OLD.search(res) and OLD.search(res).group(0))
    check("Tom: welcomed by the check-in", welcomed(tom))
    door.locator("#result [data-act='undo']").click(); door.wait_for_timeout(500)
    if door.is_visible("#ask-scrim"):
        door.click("#ask-ok"); door.wait_for_timeout(900)
    check("door undo: Tom's welcome is taken back", not welcomed(tom))
    t = session(tom)
    go(t, "members", "members")
    check("Tom after the undo: counts again, not names", t.is_visible("#mf-candidate"))

    # 4. The record and the Members list in the SC app.
    sec = session("hal.simmons@example.com")
    go(sec, "sc", "members")
    lst = sec.inner_text("#view-members")
    check("Members list: no 'New' filter left from A6", not re.search(r"\bNew\b", sec.inner_text("#view-members .filters") if sec.locator("#view-members .filters").count() else ""))
    check("Members list: no old A6 words", not OLD.search(lst), OLD.search(lst) and OLD.search(lst).group(0))
    sec.fill("#member-search", "Tom") if sec.locator("#member-search").count() else None
    sec.wait_for_timeout(800)
    sec.locator("#member-list [data-id]", has_text="Tom Reyes").first.click(); sec.wait_for_timeout(900)
    rec = sec.inner_text("#member-body")
    check("record: Member through is a date, editable", "Member through" in rec and "Starts at the welcome call" not in rec, rec[:300])
    check("record: says Tom isn't welcomed yet", "Not yet" in rec)

    # 5. Every persona and device: no script errors and no old A6 words on any Members tab.
    for device in DEVICES:
        for who in (tom, "robert.hennessey@example.com", "frank.delgado@example.com", "walt.brenner@example.com", "denise.rowan@example.com"):
            m = session(who, device)
            for tab in ("card", "renew", "members", "profile"):
                go(m, "members", tab)
                txt = visible_text(m)
                hit = OLD.search(txt)
                if hit:
                    check(f"{device} {who.split('.')[0]} {tab}: no old A6 words", False, hit.group(0))
            m.context.close()
        check(f"{device}: every persona's tabs free of old A6 words", True)
    check("no script errors anywhere", not errs, str(errs[:3]))
    b.close()
print(f"\n{sum(R)} of {len(R)} passed")
sys.exit(0 if all(R) else 1)
