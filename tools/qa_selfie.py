"""Taking a selfie for a portrait on Profile (D27, 2026-12-21): the phone's camera is asked for its front
side, the picture is shown before it's sent, and a computer gets the email address instead.

Run by tools/qa_all.py (it needs someone with the Secretary role). Chromium has no camera app, so the
picture is handed to the page as the camera app would.
"""
import io, os, pathlib, re, subprocess, sys
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright
BASE = os.environ.get("QA_BASE", "http://localhost:8765")
SERVER = pathlib.Path(__file__).resolve().parent.parent / "server"
AND = "Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"
SHOTS = os.environ.get("SHOTS")
R = []


def check(name, ok, extra=""):
    R.append(bool(ok)); print(("PASS " if ok else "FAIL ") + name, "" if ok else extra)


def photo():
    img = Image.new("RGB", (3000, 4000), (150, 140, 125)); d = ImageDraw.Draw(img)
    d.ellipse((900, 900, 2100, 2500), fill=(214, 170, 140)); d.rectangle((700, 2600, 2300, 4000), fill=(60, 80, 110))
    out = io.BytesIO(); img.save(out, "JPEG"); return {"name": "IMG_1.jpg", "mimeType": "image/jpeg", "buffer": out.getvalue()}


def profile(b, email, **kw):
    out = subprocess.run([sys.executable, "-W", "ignore", "manage.py", "signin_link", email], cwd=SERVER, capture_output=True, text=True).stdout
    pg = b.new_context(**kw).new_page(); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)))
    pg.goto(f"{BASE}/members/#link:" + re.search(r"#link:(\S+)", out).group(1)); pg.click("#link-signin"); pg.wait_for_load_state("networkidle")
    pg.goto(f"{BASE}/members/#profile"); pg.wait_for_selector("#picture-card:visible"); pg.wait_for_timeout(500)
    return pg


def shoot(pg, name):
    if SHOTS: pg.wait_for_timeout(500); pg.screenshot(path=f"{SHOTS}/selfie-{name}.png")


def take(pg):
    with pg.expect_file_chooser() as fc: pg.click('[data-selfie="take"]')
    how = fc.value.element.get_attribute("capture"); fc.value.set_files(photo()); pg.wait_for_selector("img.selfie"); pg.wait_for_timeout(900); return how


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/usr/bin/chromium"), args=["--use-fake-device-for-media-stream"])
    phone = dict(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, user_agent=AND)
    pg = profile(b, "robert.hennessey@example.com", **phone)
    pg.locator("#picture-card").scroll_into_view_if_needed(); shoot(pg, "1-ask")
    check("a phone offers to take a selfie", pg.is_visible('[data-selfie="take"]'))
    sent = []
    pg.on("request", lambda r: sent.append(len(r.post_data_buffer or b"")) if r.url.endswith("/api/selfie") else None)
    check("it asks for the front camera", take(pg) == "user")
    shoot(pg, "2-look")
    top = pg.locator("#picture-card h3").bounding_box()["y"]
    check("its heading is in view, below the header", 75 < top < 300, top)
    check("the picture is shown, and nothing is sent yet", not sent and pg.is_visible('[data-selfie="send"]'))
    check("the picture isn't squashed", abs(pg.evaluate("(i => i.naturalWidth / i.naturalHeight)(document.querySelector('img.selfie'))") - 0.75) < 0.01)
    take(pg); check("they can take another", pg.is_visible("img.selfie") and not sent)
    pg.click('[data-selfie="drop"]'); check("or never mind", not pg.is_visible("img.selfie") and pg.is_visible('[data-selfie="take"]') and not sent)
    take(pg); pg.route("**/api/selfie", lambda r: r.abort()); pg.click('[data-selfie="send"]'); pg.wait_for_timeout(600)
    check("no connection: says so and keeps the picture", "couldn't reach" in pg.inner_text("#selfie-err") and pg.is_visible("img.selfie") and pg.is_enabled('[data-selfie="send"]'), pg.inner_text("#picture-card"))
    pg.unroute("**/api/selfie"); sent.clear(); pg.click('[data-selfie="send"]'); pg.wait_for_selector("text=Your selfie is on its way")
    pg.wait_for_timeout(900); shoot(pg, "3-sent")
    top = pg.locator("#picture-card h3").bounding_box()["y"]
    check("so is the last step's", 75 < top < 700, top)
    check("sent once, made small first", len(sent) == 1, sent)
    pg.reload(); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(500)
    check("after a reload it still says it was sent", "on its way" in pg.inner_text("#picture-card"))
    check("no page errors", not pg.errs, pg.errs)
    pg = profile(b, "linda.park@example.com", viewport={"width": 1280, "height": 900})
    check("a computer gets the email address, not the camera", not pg.is_visible('[data-selfie="take"]') and pg.is_visible('#picture-card a.btn[href^="mailto:"]'))
    b.close()
print(f"\n{sum(R)} of {len(R)} passed"); sys.exit(0 if all(R) else 1)
