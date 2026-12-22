"""When PayPal's answer about a payment never comes, the page says it's checking and finds out by itself,
with no second payment (pen test, 2026-12-21).

Run by tools/qa_all.py. By itself, from a fresh seed, against the local server only:

  cd server && python manage.py flush --no-input && python manage.py seed_demo
  python ../tools/qa_payment_lost.py

PayPal is never contacted: the page's calls to our server are answered here, as after a timeout. What
the server does is in LostAnswerTests (server/club/tests/test_payments.py).
"""
import json, os, pathlib, re, subprocess, sys
from playwright.sync_api import sync_playwright
BASE = os.environ.get("QA_BASE", "http://localhost:8765")
SERVER = pathlib.Path(__file__).resolve().parent.parent / "server"
AND = "Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"
SHOTS = os.environ.get("SHOTS")
ok = fail = 0


def check(name, cond, extra=""):
    global ok, fail
    ok += bool(cond); fail += not cond
    print(("PASS " if cond else "FAIL ") + name, "" if cond else extra)


def token(email):
    out = subprocess.run([sys.executable, "-W", "ignore", "manage.py", "signin_link", email], cwd=SERVER, capture_output=True, text=True).stdout
    return re.search(r"#link:(\S+)", out).group(1)


def visit(b, email=None):
    c = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, user_agent=AND)
    pg = c.new_page()
    pg.errs = []
    pg.on("pageerror", lambda e: pg.errs.append(str(e)))
    pg.answers, pg.asked = [], 0

    def answer(route):
        pg.asked += 1
        a = pg.answers.pop(0) if len(pg.answers) > 1 else pg.answers[0]
        route.abort() if a is None else route.fulfill(status=200, content_type="application/json", body=json.dumps({"next": a}))
    pg.route("**/api/pay/check", answer)
    if email:
        pg.goto(f"{BASE}/members/#link:{token(email)}"); pg.click("#link-signin"); pg.wait_for_load_state("networkidle")
    return pg


def main():
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/usr/bin/chromium"))

        # Joining: checking, a dropped connection, still checking, then nothing was taken.
        pg = visit(b)
        pg.answers = [None, "join-checking", "pay-problem"]
        pg.goto(f"{BASE}/members/#join-checking"); pg.wait_for_selector('[data-step="6"]:visible')
        text = pg.inner_text('[data-step="6"]')
        check("joining: says it's checking", "We're checking on your payment" in text, text)
        check("joining: says not to pay again", "Please don't pay again" in text)
        check("joining: no pay button in sight", not pg.is_visible('[data-paypal="join"]'))
        if SHOTS: pg.screenshot(path=f"{SHOTS}/checking-join.png")
        pg.wait_for_selector('[data-step="3"]:visible', timeout=30000)
        check("joining: asks until there's an answer", pg.asked == 3, pg.asked)
        check("joining: back at the payment step when nothing was taken", not pg.is_visible('[data-step="6"]'))
        check("joining: no page errors", not pg.errs, pg.errs)

        # Renewing: Renew has no pay button while it's checking, then the renewal shows.
        pg = visit(b, "robert.hennessey@example.com")
        pg.answers = ["renew-checking", "renew-done"]
        pg.evaluate("location.hash = 'renew-checking'"); pg.wait_for_timeout(1200)
        text = pg.inner_text("#view-renew")
        check("renewing: says it's checking", "PayPal hasn't told us yet" in text, text[:300])
        check("renewing: the badge agrees", "Checking your payment" in text)
        check("renewing: no pay button in sight", not pg.is_visible("#renew-pay"))
        if SHOTS: pg.screenshot(path=f"{SHOTS}/checking-renew.png")
        pg.wait_for_function("!document.querySelector('#view-renew').innerText.includes(\"hasn't told us yet\")", timeout=30000)
        check("renewing: moves on by itself", pg.asked == 2, pg.asked)
        check("renewing: no page errors", not pg.errs, pg.errs)
        b.close()
    print(f"\n{ok} of {ok + fail} passed")
    sys.exit(1 if fail else 0)


if __name__ == "__main__":
    main()
