"""QA for sharing with one member, Your people (the star and filter), texting and calling by device (DESIGN.md D33, D34).
Browser checks the Django tests can't make. Run against the local server from a fresh seed_demo, as
in the qa-test skill (it changes data, so reseed before running it again):

  python tools/qa_share.py
"""
import json, os, pathlib, re, subprocess, sys
from playwright.sync_api import sync_playwright

B = os.environ.get("QA_BASE", "http://localhost:8765")
SERVER = pathlib.Path(__file__).resolve().parent.parent / "server"
UA = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"
UA_TAB = "Mozilla/5.0 (Linux; Android 14; SM-X710) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
DEV = {"phone": dict(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, user_agent=UA),
       "tablet": dict(viewport={"width": 800, "height": 1280}, screen={"width": 800, "height": 1280}, is_mobile=True, has_touch=True, user_agent=UA_TAB),
       "computer": dict(viewport={"width": 1280, "height": 900})}
res = []


def check(name, ok, detail=""):
    res.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))


def token(email):
    out = subprocess.run([sys.executable, "-W", "ignore", "manage.py", "signin_link", email], cwd=SERVER,
                         capture_output=True, text=True).stdout
    return re.search(r"#link:(\S+)", out).group(1)


def session(b, email, dev="phone"):
    ctx = b.new_context(**DEV[dev])
    pg = ctx.new_page()
    pg.errs = []
    pg.on("pageerror", lambda e: pg.errs.append(str(e)))
    pg.goto(f"{B}/members/#link:{token(email)}"); pg.click("#link-signin"); pg.wait_for_load_state("networkidle")
    return pg


def go(pg, tab):
    pg.goto(f"{B}/members/#{tab}"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(500)


def panel(pg, name):
    pg.fill("#mf-search", name); pg.wait_for_timeout(400)
    pg.locator("#mf-list .fc-open").first.click(); pg.wait_for_timeout(400)


def api(pg, path):
    return pg.evaluate(f"fetch('/api/{path}').then(r => r.json())")


def finder(pg):
    return {m["name"]: m for m in api(pg, "finder")["members"]}


with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/chromium")
    bob = session(b, "robert.hennessey@example.com")
    go(bob, "members")

    # Round trip: share email and phone with Linda from her panel, then from Walt's: one tap each.
    panel(bob, "Linda")
    bob.locator("#met-give-phone-row").click(); bob.wait_for_timeout(600)
    bob.click("#met-close"); bob.fill("#mf-search", ""); bob.wait_for_timeout(400)
    rows = bob.locator("#mf-list .finder-card")
    starred = [bob.locator("#mf-list .finder-card").nth(i).locator(".fc-name").inner_text()
               for i in range(rows.count()) if rows.nth(i).locator(".fc-star").count()]
    check("star shows on the Members tab at once", starred == ["Linda Park"], str(starred))
    # Your people left Meetings (owner, 2026-12-16): the star and the Only your people filter cover it.
    go(bob, "meetings")
    check("no Your people list on Meetings", bob.locator("#met-list").count() == 0 and "Your people" not in bob.inner_text("#view-meetings"))
    w = bob.evaluate("[document.documentElement.scrollWidth, innerWidth]")
    check("Meetings fits the screen (no zoom out)", w == [390, 390], str(w))
    bob.click('.tab[data-tab="members"]'); bob.wait_for_timeout(500)
    panel(bob, "Linda")
    bob.locator("#met-give-email-row").click(); bob.wait_for_timeout(600)
    check("Members tab panel keeps both shares",
          bob.get_attribute("#met-give-email", "aria-checked") == "true" and bob.get_attribute("#met-give-phone", "aria-checked") == "true")
    # Clearing the note on a share-only row keeps it.
    bob.fill("#met-note", "Rega P8"); bob.wait_for_timeout(1200)
    bob.fill("#met-note", ""); bob.wait_for_timeout(1200)
    check("clearing the note keeps a row that shares", bob.locator("#met-person .fc-star").count() == 1)
    # Rapid double flip: the server ends where the screen does.
    bob.locator("#met-give-phone-row").click(); bob.locator("#met-give-phone-row").click(); bob.wait_for_timeout(1200)
    screen = bob.get_attribute("#met-give-phone", "aria-checked")
    server = next(m for m in api(bob, "finder")["members"] if m["name"] == "Linda Park").get("give_phone")
    check("double tap: screen and server agree", str(server).lower() == screen, f"screen {screen}, server {server}")
    bob.click("#met-close")

    # Linda sees both, personally; Walt sees neither.
    linda = session(b, "linda.park@example.com")
    go(linda, "members")
    bobcard = finder(linda)["Robert Hennessey"]
    check("Linda's API card: personal email and phone", bobcard.get("personal") == ["email", "phone"], json.dumps(bobcard.get("personal")))
    for k in ("give_email", "give_phone", "note", "id"):
        check(f"no {k} of Bob's in Linda's reply", k not in bobcard)
    panel(linda, "Robert")
    t = linda.inner_text("#met-person")
    check("personal line with both", "Bob shared an email address and phone number with you personally." in t, t[-120:])
    check("no Text without can-get-texts", linda.locator('#met-person a[href^="sms:"]').count() == 0)
    linda.click("#met-close")
    walt = session(b, "walt.brenner@example.com")
    w = finder(walt)["Robert Hennessey"]
    check("Walt sees no email or phone of Bob's", "email" not in w and "phone" not in w and "personal" not in w, json.dumps(w))

    # Club-wide on hides the switch; off again shows it still on.
    go(bob, "profile")
    bob.locator("#s-phone").click(); bob.wait_for_timeout(1500)
    go(bob, "members"); panel(bob, "Linda")
    check("phone switch hidden when shared with everyone", not bob.is_visible("#met-give-phone-row"))
    bob.click("#met-close")
    check("Linda: phone no longer personal", finder(linda)["Robert Hennessey"].get("personal") == ["email"])
    go(bob, "profile"); bob.locator("#s-phone").click(); bob.wait_for_timeout(1500)
    go(bob, "members"); panel(bob, "Linda")
    check("club-wide off again: one-member switch still on", bob.is_visible("#met-give-phone-row") and bob.get_attribute("#met-give-phone", "aria-checked") == screen)
    bob.click("#met-close")

    # Clearing the phone number turns texts off and drops the phone from Linda's card.
    go(bob, "profile")
    bob.locator("#s-texts-row").click(); bob.wait_for_timeout(1500)
    check("texts on", api(bob, "me")["person"]["texts"] is True)

    # Filters combine (owner, 2026-12-16).
    go(bob, "members")
    panel(bob, "Walt"); bob.locator("#met-give-email-row").click(); bob.wait_for_timeout(600); bob.click("#met-close")
    bob.fill("#mf-search", ""); bob.wait_for_timeout(300)
    bob.click("#mf-filter-btn"); bob.locator("#mf-mine").click(); bob.wait_for_timeout(300)
    names = lambda: bob.locator("#mf-list .fc-name").all_inner_texts()
    check("Only your people: Linda and Walt", sorted(names()) == ["Linda Park", "Walt Brenner"], str(names()))
    bob.locator('[data-pills="finder"] .pill', has_text="Tube Amplification").click(); bob.wait_for_timeout(300)
    check("plus an interest: only Walt", names() == ["Walt Brenner"], str(names()))
    bob.locator('[data-pills="finder"] .pill', has_text="Tube Amplification").click()
    bob.locator('[data-dist="30"]').click(); bob.wait_for_timeout(300)
    mins = {m["name"]: m["mins"] for m in api(bob, "finder")["members"]}
    want = sorted(n for n in ("Linda Park", "Walt Brenner") if mins[n] is not None and mins[n] <= 30)
    check("plus a distance: within it only", sorted(names()) == want, f"{names()} vs {want}")
    bob.click("#mf-filter-btn"); bob.wait_for_timeout(200)
    check("closed label says 3 on (yours, distance, Arizona)", bob.inner_text("#mf-filter-btn") == "Filters (3 on)", bob.inner_text("#mf-filter-btn"))
    bob.fill("#mf-search", "Gary"); bob.wait_for_timeout(400)
    check("a typed name still searches everyone", names() == ["Gary Morales"], str(names()))
    bob.fill("#mf-search", "")

    # A tap on the star opens the panel, like a tap on the name (ux-review 2026-12-16).
    bob.fill("#mf-search", "Walt"); bob.wait_for_timeout(400)
    bob.locator("#mf-list .fc-star").first.click(); bob.wait_for_timeout(400)
    check("tapping the star opens the panel", not bob.locator("#met-scrim").is_hidden() and "Walt" in bob.inner_text("#met-person"))
    bob.click("#met-close"); bob.fill("#mf-search", "")

    # Take Linda off the list: switches reset and she loses both.
    bob.click("#mf-filter-btn"); bob.locator("#mf-mine").click(); bob.click("#mf-filter-btn"); bob.wait_for_timeout(300)
    panel(bob, "Linda")
    bob.click("#met-forget"); q = bob.inner_text("#met-forget-q")
    bob.click("#met-forget-yes"); bob.wait_for_timeout(600)
    check("forget asks the right thing", "Linda won't see your email address" in q, q)
    check("Linda no longer sees Bob's contact", "personal" not in finder(linda)["Robert Hennessey"])
    panel(bob, "Linda")
    check("reopened: switches off, no star", bob.get_attribute("#met-give-email", "aria-checked") == "false" and bob.locator("#met-person .fc-star").count() == 0)
    bob.click("#met-close")

    # Devices: share phone with Linda again (texts on) and look from each device.
    panel(bob, "Linda"); bob.locator("#met-give-phone-row").click(); bob.wait_for_timeout(600); bob.click("#met-close")
    for dev in ("phone", "tablet", "computer"):
        pg = session(b, "linda.park@example.com", dev)
        go(pg, "members"); panel(pg, "Robert")
        tel = pg.locator('#met-person a[href^="tel:"]').count(); sms = pg.locator('#met-person a[href^="sms:"]').count()
        txt = pg.inner_text("#met-person")
        if dev == "phone":
            check("phone: Call and Text", tel == 1 and sms == 1)
        else:
            check(f"{dev}: number to copy, no links", tel == 0 and sms == 0 and "Texts are welcome." in txt, txt[-140:])
        pg.click("#met-close")
        if dev == "computer":
            words = []
            for tab in ("members", "card", "profile"):
                go(pg, tab)
                # "Phone number" and "phone can get texts" mean the member's own phone, not this device (D34).
                vis = re.sub(r"phone number|phone can get texts", "number", pg.inner_text("main"), flags=re.I).replace("open My club on your phone or tablet", "").replace("so use a phone or tablet", "")
                # Sign out everywhere else (D1) is about the member's other devices, so it names them.
                vis = re.sub(r"If you signed in on a computer at a library[^.]*\.", "", vis)
                words += [(tab, m) for m in re.findall(r"[^.\n]*\b(?:phone|tap)\b[^.\n]*", vis, re.I)]
            check("computer: no device words", not words, str(words[:4]))
        check(f"{dev}: no page errors", not pg.errs, str(pg.errs))

    # Denise shares her phone with everyone: her panel says why there's no phone switch.
    den = session(b, "denise.rowan@example.com")
    go(den, "members"); panel(den, "Robert")
    note = den.inner_text("#met-give-note") if den.is_visible("#met-give-note") else ""
    check("a missing switch is explained", note == "Every member already sees your phone number. You can change that on Profile.", note)
    check("Denise: no page errors", not den.errs, str(den.errs))

    # The SC app on a computer: no tel or mailto links on a member's record (D34).
    walt_pc = session(b, "walt.brenner@example.com", "computer")
    walt_pc.evaluate("fetch('/api/me')")
    sc_ok = subprocess.run([sys.executable, "-W", "ignore", "manage.py", "shell", "-c",
        "from club.models import Person, Role; from datetime import date; w = Person.objects.get(email='walt.brenner@example.com'); "
        "Role.objects.get_or_create(person=w, role='admin', defaults={'start': date(2026, 1, 1)})"], cwd=SERVER, capture_output=True, text=True)
    for dev, want in (("computer", 0), ("phone", 2)):
        pg = walt_pc if dev == "computer" else session(b, "walt.brenner@example.com", "phone")
        pg.goto(f"{B}/sc/#members"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(500)
        pg.fill("#member-search", "Hennessey"); pg.wait_for_timeout(700)
        pg.locator("#member-list button").first.click(); pg.wait_for_timeout(700)
        n = pg.locator('#mc-contact a[href^="tel:"], #mc-contact a[href^="mailto:"]').count()
        check(f"SC record on a {dev}: {want} contact links", n == want, str(n))
        check(f"SC {dev}: no page errors", not pg.errs, str(pg.errs))

    # My system with a typed list shows as a list, in the panel and the SC record (D31).
    go(bob, "profile")
    bob.fill("#p-note", "*Magnepan 20.7 Main Speakers\n*Sanders Magtech Stereo Amplifier\n*Kimber Kable(s)")
    bob.locator("#p-note").blur(); bob.wait_for_timeout(300)
    if bob.is_visible("#p-note-save"):
        bob.click("#p-note-save")
    bob.wait_for_timeout(1500)
    check("Profile preview shows a list", bob.locator("#share-preview .fc-system li").count() == 3)
    linda.reload(); go(linda, "members"); panel(linda, "Robert")
    items = linda.locator("#met-person .fc-system li").all_inner_texts()
    check("the panel shows the list, without stars", items == ["Magnepan 20.7 Main Speakers", "Sanders Magtech Stereo Amplifier", "Kimber Kable(s)"], str(items))
    linda.click("#met-close")

    # A phone number Profile can't take is said beside the box, and the card stays open (D35).
    go(bob, "profile")
    bob.click('#contact-card [data-act="edit-contact"]'); bob.fill("#pc-phone", "+44 20 7946 0958")
    bob.click('#contact-card [data-act="done-contact"]'); bob.wait_for_timeout(400)
    check("bad phone: message beside the box", bob.is_visible("#pc-phone-err") and "area code" in bob.inner_text("#pc-phone-err"))
    check("bad phone: nothing saved", api(bob, "me")["person"]["phone"] == "623-555-0182")
    bob.fill("#pc-phone", "16235550182"); bob.click('#contact-card [data-act="done-contact"]'); bob.wait_for_load_state("networkidle"); bob.wait_for_timeout(800)
    check("typed 16235550182, shown 623-555-0182", "623-555-0182" in bob.inner_text("#contact-card"), bob.inner_text("#contact-card")[:200])

    # Clearing the phone number in Profile: texts goes off, Linda's card drops the phone.
    go(bob, "profile")
    bob.click('#contact-card [data-act="edit-contact"]'); bob.fill("#pc-phone", "")
    bob.click('#contact-card [data-act="done-contact"]'); bob.wait_for_load_state("networkidle"); bob.wait_for_timeout(800)
    r = api(bob, "me")["person"]
    check("no phone: texts off", r["texts"] is False)
    c = finder(linda)["Robert Hennessey"]
    check("Linda: no phone and nothing personal", "phone" not in c and "personal" not in c, json.dumps(c))
    go(bob, "profile")
    check("Profile hides the texts switch with no number", not bob.is_visible("#s-texts-row"))

    # Lost browser state: nothing about sharing is kept in the browser.
    ls = bob.evaluate("JSON.stringify(Object.keys(localStorage))")
    check("nothing about sharing in localStorage", "share" not in ls and "met" not in ls, ls)
    check("Bob: no page errors", not bob.errs, str(bob.errs))
    check("Linda: no page errors", not linda.errs, str(linda.errs))

print(f"\n{sum(res)} of {len(res)} passed")
