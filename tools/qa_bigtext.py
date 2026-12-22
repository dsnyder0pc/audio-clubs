"""Large text: does every line still fit inside its card when a member has turned the text size up?

Many members are older and set their phone's text larger. On iPhone, Safari's text size (the aA
button) and Larger Text make the words bigger while the cards stay the same width, so any line
that can't wrap spills past its card's edge. This check does the same in Chromium: it makes every
font larger by a factor, leaves box sizes alone, then reports any text that pokes out of the
card, button or field around it, and any page that scrolls sideways.

Run it against the local server only (fictional sample data; see ux_shots.py for the setup):

  python tools/qa_bigtext.py --as robert.hennessey@example.com
  python tools/qa_bigtext.py --shots /some/dir      # also save a screenshot of each failure

The signed-in member needs an SC role for the SC screens (manage.py grant_role EMAIL admin).
It exits 1 if anything spills. The cases cover two ways text gets bigger. Safari's aA zoom
enlarges the whole page, which lays it out as if the screen were narrower: an iPhone Pro Max (430
CSS pixels) at 150% acts like 288, at 175% like 250. Text-only enlargement (Chrome's text scaling,
iOS's larger text sizes where a browser honors them) keeps the width and grows the words: 1.35 is
about iOS's largest standard size, 2 its accessibility sizes.
"""
import argparse
import os
import pathlib
import re
import subprocess
import sys

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
IPHONE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
          "Version/18.0 Mobile/15E148 Safari/604.1")
TEST_ENV = {"DB_ENGINE": "sqlite", "DJANGO_DEBUG": "1", "POC": "1", "SITE_URL": os.environ.get("QA_BASE", "http://localhost:8765")}

VISITOR = [("members", "join"), ("members", "signin"), ("site", "")]
MEMBER = [("members", r) for r in ("renew", "members", "meetings", "profile")]
SC = [("sc", r) for r in ("door", "members", "payments", "newsletter", "more", "settings")]

# Make every font bigger without touching any box: work out all the new sizes first, then set
# them, so a child's size isn't scaled twice through its parent's.
SCALE_JS = """k => {
  const els = [...document.querySelectorAll('body, body *')];
  const sizes = els.map(e => parseFloat(getComputedStyle(e).fontSize));
  els.forEach((e, i) => e.style.setProperty('font-size', (sizes[i] * k) + 'px', 'important'));
}"""

# Text that pokes out of the nearest box drawn around it (a background or a border), or that is
# cut off by a box that hides its overflow.
FIND_JS = r"""() => {
  const out = [], seen = new Set();
  const vw = document.documentElement.clientWidth;
  const drawn = e => {
    const s = getComputedStyle(e);
    return (s.backgroundColor !== 'rgba(0, 0, 0, 0)' && s.backgroundColor !== 'transparent')
      || s.backgroundImage !== 'none' || parseFloat(s.borderLeftWidth) > 0 || parseFloat(s.borderRightWidth) > 0;
  };
  const label = e => {
    let s = e.tagName.toLowerCase();
    if (e.id) s += '#' + e.id;
    const c = [...e.classList].slice(0, 3).join('.');
    if (c) s += '.' + c;
    return s;
  };
  const visible = e => e.offsetParent !== null || getComputedStyle(e).position === 'fixed';
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n; (n = walker.nextNode());) {
    if (!n.textContent.trim()) continue;
    const el = n.parentElement;
    if (!el || !visible(el) || el.closest('.sr-only, [aria-hidden="true"], script, style, template')) continue;
    const r = document.createRange(); r.selectNodeContents(n);
    const rects = [...r.getClientRects()].filter(x => x.width > 0);
    if (!rects.length) continue;
    const left = Math.min(...rects.map(x => x.left)), right = Math.max(...rects.map(x => x.right));
    let box = el;
    while (box && box !== document.body && !drawn(box)) box = box.parentElement;
    const text = n.textContent.trim().replace(/\s+/g, ' ').slice(0, 60);
    let why = '';
    if (right > vw + 1 || left < -1) why = 'past the screen edge';
    else if (box && box !== document.body) {
      const b = box.getBoundingClientRect();
      if (right > b.right + 1 || left < b.left - 1) why = 'past its ' + label(box);
    }
    // Past any box around it, drawn or not: two neighbors in a row then overlap.
    for (let a = el; !why && a && a !== document.body; a = a.parentElement) {
      if (getComputedStyle(a).display === 'inline') continue;
      const b = a.getBoundingClientRect();
      if (right > b.right + 1 || left < b.left - 1) why = 'past its own ' + label(a);
    }
    if (!why) {
      for (let a = el; a && a !== document.body; a = a.parentElement) {
        const s = getComputedStyle(a);
        if (s.overflowX === 'hidden' || s.overflowX === 'clip' || s.textOverflow === 'ellipsis') {
          const b = a.getBoundingClientRect();
          if (right > b.right + 1 || left < b.left - 1 || (a === el && a.scrollWidth > a.clientWidth + 1)) {
            why = 'cut off by ' + label(a); break;
          }
        }
      }
    }
    if (why) {
      const key = label(el) + '|' + why;
      if (seen.has(key)) continue;
      seen.add(key);
      out.push({el: label(el), why, text});
    }
  }
  if (document.documentElement.scrollWidth > vw + 1)
    out.push({el: 'page', why: 'scrolls sideways', text: `${document.documentElement.scrollWidth}px wide on a ${vw}px screen`});
  return out;
}"""


def signin_token(email):
    out = subprocess.run([sys.executable, "manage.py", "signin_link", email], cwd=ROOT / "server",
                         env={**os.environ, **TEST_ENV}, capture_output=True, text=True, check=True).stdout
    return re.search(r"#link:(\S+)", out).group(1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--as", dest="email", help="also check the signed-in Members and SC screens as this sample member")
    ap.add_argument("--base", default=os.environ.get("QA_BASE", "http://localhost:8765"))
    ap.add_argument("--cases", default="430x1,360x1,288x1,250x1,430x1.35,390x1.35,360x1.35,430x2,390x2",
                    help="screen width in CSS pixels x text factor, comma separated")
    ap.add_argument("--room", default="dim", choices=["dim", "light"])
    ap.add_argument("--shots", help="folder for a screenshot of each screen that spills")
    ap.add_argument("--chromium", default="/usr/bin/chromium")
    a = ap.parse_args()
    if not re.match(r"https?://(localhost|127\.0\.0\.1)(:\d+)?$", a.base):
        sys.exit("qa_bigtext only runs against the local server, which holds fictional sample data.")
    shots = pathlib.Path(a.shots) if a.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    cases = [(int(w), float(k)) for w, k in (c.split("x") for c in a.cases.split(","))]
    failures = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=a.chromium)
        for signed_in in ([False, True] if a.email else [False]):
            ctx = browser.new_context(viewport={"width": cases[0][0], "height": 900}, user_agent=IPHONE,
                                      device_scale_factor=2, is_mobile=True, has_touch=True)
            ctx.add_init_script(f"try {{ localStorage.setItem('azav-display', '{a.room}') }} catch (e) {{}}")
            page = ctx.new_page()
            routes = VISITOR
            if signed_in:
                page.goto(f"{a.base}/members/#link:{signin_token(a.email)}")
                page.click("#link-signin")
                page.wait_for_load_state("networkidle")
                routes = MEMBER + SC
            for app, route in routes:
                for w, k in cases:
                    page.set_viewport_size({"width": w, "height": 900})
                    url = f"{a.base}/" if app == "site" else f"{a.base}/{app}/#{route}"
                    page.goto("about:blank")
                    page.goto(url)
                    page.wait_for_load_state("networkidle")
                    page.wait_for_timeout(300)
                    if k != 1:
                        page.evaluate(SCALE_JS, k)
                        page.wait_for_timeout(100)
                    found = page.evaluate(FIND_JS)
                    where = f"{app}/{route or 'home'} at {w}px, text x{k:g}"
                    if not found:
                        continue
                    failures += len(found)
                    print(f"SPILLS {where}")
                    for f in found:
                        print(f"    {f['el']}: {f['why']}  \"{f['text']}\"")
                    if shots:
                        name = f"{app}-{route or 'home'}-{w}-x{k:g}.png".replace("/", "_")
                        page.screenshot(path=shots / name, full_page=True)
            ctx.close()
        browser.close()
    print(f"{failures} spill(s)" if failures else "Every line fits.")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
