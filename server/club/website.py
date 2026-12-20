"""The public site (the Communications app, DESIGN.md D39): static pages built from the database.

build() writes each page into MEDIA_ROOT/site/, which Nginx serves at /, and writes a page only
when it would change. It runs when an editor puts something on the website, and each morning
(`manage.py build_site`), so an event moves from upcoming to past the day after it.

Each page keeps its path from the club's old GoDaddy site (/calendar, /join, /upcoming-events,
/past-events, /2026-event-reviews, /2026-newsletters, /steering-committee), so bookmarks and search
results keep working after the move (ops/README.md, the cutover checklist).

Uploaded public files (review PDFs, covers, event pictures) live in MEDIA_ROOT/files/, served at
/files/. Real content lives only in the database, never in this public repo.
"""
import hashlib
import os
import re
import secrets
import shutil
import subprocess
import tempfile
from datetime import date
from html import escape
from pathlib import Path

import nh3
from django.conf import settings

from . import rules
from .models import Newsletter, Role, SiteDocument, SiteEvent

# ---------- Cleaning what editors write ----------

# Only what the editor's toolbar can make (D39). Everything else, scripts and event handlers
# included, is dropped, and pictures may come only from this site's own uploads.
TAGS = {"p", "div", "br", "strong", "b", "em", "i", "a", "h2", "h3", "ul", "ol", "li", "blockquote",
        "figure", "figcaption", "img"}
ATTRS = {"a": {"href"}, "img": {"src", "alt", "width", "height"}}


def _attr(tag, attr, value):
    if tag == "img" and attr == "src" and not re.fullmatch(r"/files/pictures/[\w-]+\.jpg", value):
        return None
    return value


def clean_html(html):
    out = nh3.clean(html or "", tags=TAGS, attributes=ATTRS, url_schemes={"https", "http", "mailto"},
                    link_rel="noopener noreferrer", attribute_filter=_attr)
    return re.sub(r"<img(?![^>]*\bsrc=)[^>]*>", "", out).strip()  # a picture from elsewhere lost its src


# ---------- Files ----------

def site_dir():
    return settings.MEDIA_ROOT / "site"


def files_dir(sub):
    d = settings.MEDIA_ROOT / "files" / sub
    d.mkdir(mode=0o750, parents=True, exist_ok=True)  # the group (Nginx) reads; no one else
    return d


def _swap_in(tmp, dest):
    os.chmod(tmp, 0o640)  # Nginx reads it through the folder's group
    os.replace(tmp, dest)


def _token():
    return secrets.token_urlsafe(9).replace("_", "x").replace("-", "y")


def save_picture(src):
    """Check, re-encode and resize a picture, as portraits are (D27): anything hidden in the file is
    dropped. Returns (file name under files/pictures/, width, height)."""
    from PIL import Image, ImageOps
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((1200, 1200))
        name = f"{_token()}.jpg"
        tmp = files_dir("pictures") / f".{name}.part"
        im.save(tmp, "JPEG", quality=85, optimize=True)
        _swap_in(tmp, files_dir("pictures") / name)
        return name, im.width, im.height


def is_pdf(path):
    with open(path, "rb") as f:
        return f.read(5) == b"%PDF-"


def store_document(src, title):
    """Copy a PDF into files/docs/ under a readable name with a random part. Returns the name."""
    if not is_pdf(src):
        raise ValueError(f"{src} isn't a PDF")
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60] or "document"
    name = f"{slug}-{_token()}.pdf"
    tmp = files_dir("docs") / f".{name}.part"
    shutil.copyfile(src, tmp)
    _swap_in(tmp, files_dir("docs") / name)
    return name


def make_cover(pdf):
    """A 480-pixel-wide picture of a PDF's first page, or "" if it can't be made. pdftoppm runs with
    a time limit, and its output is re-encoded, since the PDF came from outside."""
    from PIL import Image
    if not shutil.which("pdftoppm"):
        return ""
    with tempfile.TemporaryDirectory() as tmpdir:
        try:
            subprocess.run(["pdftoppm", "-f", "1", "-l", "1", "-scale-to-x", "480", "-scale-to-y", "-1",
                            "-jpeg", "-singlefile", str(pdf), f"{tmpdir}/page"],
                           check=True, timeout=30, capture_output=True)
            with Image.open(f"{tmpdir}/page.jpg") as im:
                im = im.convert("RGB")
                im.thumbnail((480, 900))
                name = f"{_token()}.jpg"
                tmp = files_dir("covers") / f".{name}.part"
                im.save(tmp, "JPEG", quality=82, optimize=True)
                _swap_in(tmp, files_dir("covers") / name)
                return name
        except (subprocess.SubprocessError, OSError):
            return ""


def live_copy(e):
    """What "Put it on the website" saves as the event's live copy."""
    return {"day": e.day.isoformat(), "time": e.time, "title": e.title, "place": e.place,
            "summary": e.summary, "body": clean_html(e.body), "picture": e.picture,
            "picture_alt": e.picture_alt, "picture_w": e.picture_w, "picture_h": e.picture_h}


# ---------- What the pages show ----------

OFFICERS = ["president", "vice_president", "treasurer", "secretary"]
SHOWN_ROLES = OFFICERS + ["webmaster", "editor", "sc_member"]


def leaders(today):
    """Who runs the club, from the roles set in the SC app (D7): officers first. A test account or
    the Site admin role is never shown."""
    names = dict(Role.ROLES)
    held = {}
    for r in Role.objects.filter(role__in=SHOWN_ROLES, start__lte=today).select_related("person"):
        if (r.end is None or r.end >= today) and not r.person.test_account:
            held.setdefault(r.person, set()).add(r.role)
    out = []
    for p, roles in held.items():
        if roles & set(OFFICERS) and "sc_member" in roles:
            roles = roles - {"sc_member"}
        ordered = [x for x in SHOWN_ROLES if x in roles]
        labels = [names[x] for x in ordered]
        label = labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + " and " + labels[-1]
        out.append((SHOWN_ROLES.index(ordered[0]), p.name, label))
    return [(label, name) for _, name, label in sorted(out)]


def events(today):
    """Club events on the website, with their reviews: (upcoming, soonest first; past, newest first)."""
    reviews = {}
    for d in SiteDocument.objects.filter(kind="review", event__isnull=False):
        reviews.setdefault(d.event_id, d)
    out = []
    for e in SiteEvent.objects.filter(kind="event", live__isnull=False):
        x = dict(e.live)
        x["day"] = date.fromisoformat(x["day"])
        x["review"] = reviews.get(e.id)
        out.append(x)
    upcoming = sorted((x for x in out if x["day"] >= today), key=lambda x: x["day"])
    past = sorted((x for x in out if x["day"] < today), key=lambda x: x["day"], reverse=True)
    return upcoming, past


def newsletters():
    """Every issue on the website, newest first: those from before the app, and those the app has sent
    (an issue the app sends is listed once it has gone out, never before, D16)."""
    items = [{"month": d.day, "url": f"/files/docs/{d.file}", "cover": d.cover}
             for d in SiteDocument.objects.filter(kind="newsletter")]
    items += [{"month": n.month, "url": f"/newsletters/{n.file}", "cover": n.cover}
              for n in Newsletter.objects.filter(sent_at__isnull=False)]
    return sorted(items, key=lambda x: x["month"], reverse=True)


def reviews():
    return [{"title": d.title, "day": d.day, "caption": d.caption, "url": f"/files/docs/{d.file}", "cover": d.cover}
            for d in SiteDocument.objects.filter(kind="review").order_by("-day")]


def money(amount):
    return f"${amount:,.0f}" if amount == int(amount) else f"${amount:,.2f}"


# ---------- Page parts ----------

def day(d):
    return f"{d:%A}, {d:%B} {d.day}, {d.year}"


def picture(x):
    if not x.get("picture"):
        return ""
    size = f' width="{x["picture_w"]}" height="{x["picture_h"]}"' if x.get("picture_w") else ""
    return (f'<img class="event-img" src="/files/pictures/{escape(x["picture"])}" alt="{escape(x.get("picture_alt", ""))}"'
            f'{size} loading="lazy">')


def event_card(x, full=True):
    """An event: its picture, date, title and place, the summary, and either the whole announcement
    (full) or, once it's past, a link to its review."""
    bits = [picture(x), f'<p class="when">{day(x["day"])}{", " + escape(x["time"]) if x["time"] else ""}</p>',
            f'<h3>{escape(x["title"])}</h3>']
    if x["place"]:
        bits.append(f'<p class="muted">{escape(x["place"])}</p>')
    for para in (x["summary"] or "").split("\n\n"):
        if para.strip():
            bits.append(f"<p>{escape(para.strip())}</p>")
    if full and x["body"]:
        bits.append(f'<div class="body">{clean_html(x["body"])}</div>')
    if x.get("review"):
        bits.append(f'<p><a href="/files/docs/{escape(x["review"].file)}">Read the review (PDF)</a></p>')
    return '<article class="card event">' + "".join(bits) + "</article>"


def zoom_card():
    if not settings.ZOOM_CHAT:
        return ""
    return f"""<article class="card event meeting">
      <p class="when">{escape(settings.ZOOM_CHAT)}</p>
      <h3>The club's weekly Zoom call</h3>
      <p>Open to everyone. Non-members are welcome too.</p>
      <p class="muted">Members find the Zoom link on the Meetings tab of My club.</p>
    </article>"""


def cover(href, img, title, sub=""):
    pic = f'<img src="/files/covers/{escape(img)}" alt="" loading="lazy" width="480" height="621">' if img else ""
    return (f'<a class="cover{"" if img else " no-cover"}" href="{escape(href)}">{pic}<span class="t">{escape(title)}</span>'
            + (f'<span class="s">{escape(sub)}</span>' if sub else "") + "</a>")


def newsletter_covers(items):
    return "".join(cover(n["url"], n["cover"], f"{n['month']:%B %Y}") for n in items)


def review_covers(items):
    return "".join(cover(r["url"], r["cover"], r["title"], r["caption"] or day(r["day"])) for r in items)


def year_links(years, current, suffix):
    others = [y for y in years if y != current]
    if not others:
        return ""
    links = ", ".join(f'<a href="/{y}-{suffix}">{y}</a>' for y in others)
    return f'<section><div class="card"><p>Other years: {links}.</p></div></section>'


def stamp(name):
    """The file's hash, so a browser fetches a changed copy (as tools/stamp.py does for the apps)."""
    f = Path(settings.WWW_ROOT) / name
    return f"?v={hashlib.sha256(f.read_bytes()).hexdigest()[:10]}" if f.is_file() else ""


THEME_JS = """<script>
  // Display: the visitor's choice (shared with the Members app), or the phone's setting.
  // Runs before the page draws, so it never flashes the wrong palette.
  (function () {
    var pref = 'auto';
    try { var s = localStorage.getItem('azav-display'); if (s === 'dim' || s === 'light') pref = s; } catch (e) {}
    var room = pref === 'auto' ? (matchMedia('(prefers-color-scheme: dark)').matches ? 'dim' : 'light') : pref;
    document.documentElement.dataset.room = room;
    window.azavPref = pref;
  })();
</script>
"""

DISPLAY_JS = """<script>
  (function () {
    var root = document.documentElement, dark = matchMedia('(prefers-color-scheme: dark)');
    var pref = window.azavPref || 'auto';
    var buttons = document.querySelectorAll('#display-choice [data-pref]');
    // Phone, tablet or computer, worked out as the Members app does; "device" if the script can't run.
    var device = !matchMedia('(pointer: coarse)').matches ? 'computer' : Math.min(screen.width, screen.height) >= 600 ? 'tablet' : 'phone';
    document.querySelectorAll('[data-device]').forEach(function (s) { s.textContent = device; });
    // "Tap" reads "Click" without a touch screen.
    document.querySelectorAll('[data-tap]').forEach(function (s) { s.textContent = device === 'computer' ? 'Click' : 'Tap'; });
    function apply() {
      var room = pref === 'auto' ? (dark.matches ? 'dim' : 'light') : pref;
      root.dataset.room = room;
      document.querySelector('meta[name="theme-color"]').content = room === 'light' ? '#F6F2EB' : '#121417';
      buttons.forEach(function (b) { b.setAttribute('aria-checked', String(b.dataset.pref === pref)); });
    }
    buttons.forEach(function (b) {
      b.addEventListener('click', function () {
        pref = b.dataset.pref;
        try { pref === 'auto' ? localStorage.removeItem('azav-display') : localStorage.setItem('azav-display', pref); } catch (e) {}
        apply();
      });
    });
    dark.addEventListener('change', apply);
    apply();
  })();
</script>
"""

FORWARD = """<script>
  // Links from before the Members app moved to /members/ (sign-in links, card codes,
  // PayPal returns) carry the app's screen in the hash. Send them on, keeping it.
  (function () {
    function forward() {
      var h = location.hash;
      if (/^#(link:|passkey|signin|join|renew|members|meetings|card|profile|pay-)/.test(h) || /[?&]next=/.test(location.search)) {
        location.replace('/members/' + location.search + h);
      }
    }
    forward();
    window.addEventListener('hashchange', forward);
  })();
</script>
"""


def page(path, title, body, nav, description=""):
    cur = ' aria-current="page"'
    links = "\n".join(f'      <a href="{href}"{cur if href == path else ""}>{label}</a>' for href, label in nav)
    doc_title = "Arizona Audio/Video Club" if path == "/" else f"{title}, Arizona Audio/Video Club"
    forward = FORWARD if path == "/" else ""
    robots = "" if settings.SITE_LIVE else '<meta name="robots" content="noindex, nofollow">\n'
    banner = "" if settings.SITE_LIVE else ('<div class="mock"><div class="wrap">This is a test copy of the club\'s '
                                            'new website. The real one is at azavclub.com.</div></div>\n')
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#121417">
{THEME_JS}{robots}<title>{escape(doc_title)}</title>
<meta name="description" content="{escape(description or 'A friendly club of music lovers, tinkerers and home-theater fans in the Phoenix area, meeting every month to listen, compare and learn.')}">
{forward}<link rel="icon" type="image/png" href="/assets/azav-logo-96.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Newsreader:opsz,wght@6..72,500;6..72,600&family=Source+Sans+3:wght@400;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/site.css{stamp('site.css')}">
</head>
<body>
<!-- Built by the server (server/club/website.py) from the club's records. -->
{banner}
<header>
  <div class="wrap">
    <a class="brand" href="/" data-switch="site" aria-label="AZAVClub, go to the website or an app"><img src="/assets/azav-logo-96.png" alt=""><span class="brand-name">AZAVClub</span></a>
    <!-- Which part of the club this is; opens a panel about bookmarking it (switch.js, D38). -->
    <button type="button" class="here-btn" data-here hidden>Club website</button>
  </div>
  <details class="menu">
    <summary><span class="wrap">Menu</span></summary>
    <nav class="wrap" aria-label="Main">
{links}
    </nav>
  </details>
  <nav class="wide wrap" aria-label="Main">
{links}
  </nav>
</header>

<main class="wrap">
{body}
</main>

<footer>
  <div class="wrap">
    <p>Arizona Audio/Video Club, Phoenix area.</p>
    <nav aria-label="Footer">
      <a href="/members/">My club</a>
      <a href="/sc/">Running the club</a>
      <a href="/privacy.html">Privacy</a>
    </nav>
    <div class="display">
      <h2 id="display-title">Display</h2>
      <p>Changes right away on this <span data-device>device</span>, here and in My club.</p>
      <div role="radiogroup" aria-labelledby="display-title" id="display-choice" class="display">
        <button type="button" class="seg-option" role="radio" aria-checked="true" data-pref="auto"><span class="dot"></span><span><b>Match my <span data-device>device</span></b><span class="sub">Uses the light or dark setting on your device</span></span></button>
        <button type="button" class="seg-option" role="radio" aria-checked="false" data-pref="dim"><span class="dot"></span><span><b>Dim Room</b><span class="sub">Light text on a dark background, easy in a dim room</span></span></button>
        <button type="button" class="seg-option" role="radio" aria-checked="false" data-pref="light"><span class="dot"></span><span><b>Light Gallery</b><span class="sub">Dark text on a light background, easy in daylight</span></span></button>
      </div>
    </div>
  </div>
</footer>
{DISPLAY_JS}<script src="/switch.js{stamp('switch.js')}" defer></script>
</body>
</html>
"""


# ---------- The pages ----------

def pages(today):
    """Every page, as {path: html}."""
    upcoming, past = events(today)
    issues, revs, people = newsletters(), reviews(), leaders(today)
    dues = money(rules.dues())
    zoom = zoom_card()
    old_site = not settings.SITE_LIVE  # the old site still holds earlier years until the move

    issue_years = sorted({n["month"].year for n in issues}, reverse=True)
    review_years = sorted({r["day"].year for r in revs}, reverse=True)
    nav = [("/calendar", "Calendar"), ("/join", "Join"), ("/upcoming-events", "Upcoming events"),
           ("/past-events", "Past events")]
    if review_years:
        nav.append((f"/{review_years[0]}-event-reviews", "Reviews"))
    if issue_years:
        nav.append((f"/{issue_years[0]}-newsletters", "Newsletters"))
    nav.append(("/steering-committee", "Steering Committee"))

    out = {}
    president = next((name for label, name in people if label.startswith("President")), "")
    if upcoming:
        nxt = upcoming[0]
        when = day(nxt["day"]) + (f", {escape(nxt['time'])}" if nxt["time"] else "")
        lead = (nxt["summary"] or "").split("\n\n")[0].strip()
        coming = f"""{picture(nxt)}
      <p class="when">{when}</p>
      <h3>{escape(nxt['title'])}</h3>
      {f'<p class="muted">{escape(nxt["place"])}</p>' if nxt['place'] else ''}
      {f'<p>{escape(lead)}</p>' if lead else ''}
      <p><a href="/upcoming-events">Read the whole announcement</a>. <a href="/calendar">See the calendar</a>.</p>"""
    else:
        coming = '<p>The next event will be announced here soon. <a href="/past-events">See what the club has done lately</a>.</p>'
    latest = "" if not issues else f"""
  <section>
    <div class="head"><h2>Latest newsletters</h2><a href="/{issue_years[0]}-newsletters">All {issue_years[0]} newsletters</a></div>
    <div class="covers">{newsletter_covers(issues[:3])}</div>
  </section>
"""
    recent = "" if not past else f"""
  <section>
    <div class="head"><h2>Recent events</h2><a href="/past-events">All past events</a></div>
    <div class="grid two">{"".join(event_card(x, full=False) for x in past[:2])}</div>
  </section>
"""
    led = f"Club President {escape(president)} leads the Steering Committee" if president else "The Steering Committee"
    out["/"] = ("Home", f"""  <div class="hero">
    <img src="/assets/axpona-open-baffle.jpg" alt="Open-baffle speakers and a tube amplifier in a listening room">
    <div class="hero-text">
      <h1>Arizona Audio/Video Club</h1>
      <p>A friendly group of Valley music lovers, tinkerers and home-theater fans. We meet every month to listen, compare and learn from each other. No sales pitch, no gear snobbery.</p>
      <div class="row">
        <a class="btn btn-primary" href="/members/#join">Join the club</a>
        <a class="btn btn-ghost" href="/members/#signin">Members: sign in</a>
      </div>
    </div>
  </div>

  <section class="grid two">
    <div class="card meeting">
      <h2>Coming up</h2>
      {coming}
    </div>
    <div class="card">
      <h2>Come as a guest</h2>
      <p>Your first visit is free. Tell the greeter at the door it's your first time.</p>
      <p class="muted">Dues are {dues} a year, and your year starts the day you join. One membership covers your household.</p>
      <div class="row"><a class="btn btn-primary" href="/join">How to join</a></div>
    </div>
  </section>
{latest}{recent}
  <section>
    <div class="head"><h2>Steering Committee</h2><a href="/steering-committee">Who's who</a></div>
    <div class="card">
      <p>The club is run by volunteers. {led}, which plans the meetings and looks after the club.</p>
    </div>
  </section>""", "")

    weekly = f'<section><h2>Every week</h2><div class="grid">{zoom}</div></section>' if zoom else ""
    soon = ("".join(event_card(x) for x in upcoming)
            or '<div class="card"><p>The next event will be announced here soon.</p></div>')
    earlier = "" if not past else (f'<section><div class="head"><h2>Recently</h2><a href="/past-events">All past events</a></div>'
                                   f'<div class="grid two">{"".join(event_card(x, full=False) for x in past[:4])}</div></section>')
    out["/calendar"] = ("Calendar", f"""  <h1 class="title">Calendar</h1>
  <p class="lede">Club meetings, demos and get-togethers. Most are in the Phoenix area{"; the weekly Zoom call is online" if zoom else ""}.</p>
  {weekly}
  <section><h2>Coming up</h2><div class="grid">{soon}</div></section>
  {earlier}""", "Club meetings, demos and get-togethers.")

    out["/join"] = ("Join", f"""  <h1 class="title">Join the club</h1>
  <p class="lede">Anyone who loves music and good sound is welcome, whatever system you have, or don't have yet.</p>
  <section class="grid two">
    <div class="card meeting">
      <h2>Join online</h2>
      <p>It takes about five minutes on your phone. Pay with PayPal or a card, and your club card is on your phone.</p>
      <div class="row"><a class="btn btn-primary" href="/members/#join">Join online</a></div>
      <p class="muted">Already a member? <a href="/members/#renew">Renew here</a>.</p>
    </div>
    <div class="card">
      <h2>Come as a guest first</h2>
      <p>Your first visit is free. Tell the greeter at the door it's your first time, and enjoy the evening.</p>
      <p class="muted">After that, we'll ask you to join. There are no guest fees.</p>
    </div>
  </section>
  <section>
    <h2>Dues</h2>
    <div class="card" style="margin-top:20px">
      <p>Dues are <b class="num">{dues}</b> a year. Your year starts the day you join, so there's no wrong time to sign up.</p>
      <p>We'll email you before your year is up, and renewing keeps the same date.</p>
      <p class="muted">One membership covers your household: your spouse, partner or family at home.</p>
    </div>
  </section>
  <section>
    <h2>Other ways to pay</h2>
    <div class="grid two" style="margin-top:20px">
      <div class="card"><h3>At a meeting</h3><p>Pay the Treasurer by cash or check at any meeting.</p></div>
      <div class="card"><h3>Away from Arizona?</h3><p>Join or renew in My club from anywhere, with PayPal or a card. It takes about five minutes.</p><div class="row"><a class="btn btn-ghost" href="/members/">Open the Members app</a></div></div>
    </div>
  </section>""", "How to join the Arizona Audio/Video Club: dues, guest visits and ways to pay.")

    out["/upcoming-events"] = ("Upcoming events", f"""  <h1 class="title">Upcoming events</h1>
  <p class="lede">Members get the details, and any changes, by email.</p>
  <section><div class="grid">{soon}{zoom}</div></section>""", "What's next at the Arizona Audio/Video Club.")

    older = ('<section><div class="card"><p>Earlier events, with photos, are still on the '
             '<a href="https://azavclub.com/past-events">current club site</a>.</p></div></section>') if old_site else ""
    out["/past-events"] = ("Past events", f"""  <h1 class="title">Past events</h1>
  <p class="lede">What the club has been up to, newest first. Most events have a full review with photos.</p>
  <section><div class="grid two">{"".join(event_card(x, full=False) for x in past)}</div></section>
  {older}""", "Club events, with links to the full reviews.")

    # The Webmaster writes the reviews or oversees those others write (owner, 2026-12-17).
    webmasters = [name for label, name in people if "Webmaster" in label]
    credit = f", edited by {escape(webmasters[0])}, the club's Webmaster" if len(webmasters) == 1 else ""
    for y in review_years:
        mine = [r for r in revs if r["day"].year == y]
        out[f"/{y}-event-reviews"] = (f"{y} event reviews", f"""  <h1 class="title">{y} event reviews</h1>
  <p class="lede">Write-ups and photos from each event{credit}. <span data-tap>Tap</span> one to open it.</p>
  <section><div class="covers">{review_covers(mine)}</div></section>
  {year_links(review_years, y, "event-reviews")}""", f"Reviews of {y} club events, with photos.")

    editors = [name for label, name in people if "Newsletter editor" in label]
    by = f", edited by {escape(editors[0])}" if len(editors) == 1 else ""
    for y in issue_years:
        mine = [n for n in issues if n["month"].year == y]
        out[f"/{y}-newsletters"] = (f"{y} newsletters", f"""  <h1 class="title">{y} newsletters</h1>
  <p class="lede">Every issue of the club newsletter{by}. <span data-tap>Tap</span> one to open it.</p>
  <section><div class="covers">{newsletter_covers(mine)}</div></section>
  {year_links(issue_years, y, "newsletters")}""", f"The Arizona Audio/Video Club's {y} newsletters.")

    rows = "".join(f"<div><span>{escape(label)}</span><span>{escape(name)}</span></div>" for label, name in people)
    out["/steering-committee"] = ("Steering Committee", f"""  <h1 class="title">Steering Committee</h1>
  <p class="lede">The volunteers who plan the meetings and look after the club. Officers are elected each December and take over on January 1.</p>
  {f'<section><div class="card"><div class="roles">{rows}</div></div></section>' if rows else ''}""",
                                 "Who runs the Arizona Audio/Video Club.")

    return {path: page(path, title, body, nav, desc) for path, (title, body, desc) in out.items()}


YEAR_PAGE = re.compile(r"^\d{4}-(newsletters|event-reviews)$")


def build(today=None):
    """Write every page that would change, and take down a year's page that has nothing left on it.
    Returns the paths written or removed; an unchanged site writes nothing."""
    today = today or rules.today()
    root = site_dir()
    root.mkdir(mode=0o750, parents=True, exist_ok=True)
    changed = []
    built = pages(today)
    for path, html in built.items():
        out = root / "index.html" if path == "/" else root / path.strip("/") / "index.html"
        data = html.encode()
        if out.is_file() and out.read_bytes() == data:
            continue
        out.parent.mkdir(mode=0o750, parents=True, exist_ok=True)
        tmp = out.parent / f".index.html.{secrets.token_hex(4)}.part"
        tmp.write_bytes(data)
        _swap_in(tmp, out)  # a visitor gets the old page or the new one, never half of one
        changed.append(path)
    for d in root.iterdir():
        if d.is_dir() and YEAR_PAGE.match(d.name) and f"/{d.name}" not in built:
            shutil.rmtree(d)
            changed.append(f"/{d.name}")
    return changed

