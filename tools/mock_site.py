#!/usr/bin/env python3
"""Build the public-site mock-up (the future Communications app) as static pages.

    python3 tools/mock_site.py        # writes index.html, site.css's pages and <route>/index.html

Each page keeps a path from today's GoDaddy site (/calendar, /join, /upcoming-events,
/past-events, /2026-event-reviews, /2026-newsletters, /steering-committee), so bookmarks
and search results keep working after the April 2027 cutover (CLAUDE.md, cutover checklist).

Newsletters and event reviews still live on GoDaddy's file server: the links open those
PDFs where they are. Only the small cover images (assets/newsletters/, assets/reviews/,
git-ignored) are copies, made once from each PDF's first page. Before GoDaddy is
cancelled, the PDFs themselves must be downloaded and rehosted.

Edit the content here, not in the generated pages.
"""
import hashlib
from datetime import date
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GD = "https://img1.wsimg.com/blobby/go/98f371a9-0161-4be0-b668-85bde512384d/"

NAV = [
    ("/calendar", "Calendar"),
    ("/join", "Join"),
    ("/upcoming-events", "Upcoming events"),
    ("/past-events", "Past events"),
    ("/2026-event-reviews", "Reviews"),
    ("/2026-newsletters", "Newsletters"),
    ("/steering-committee", "Steering Committee"),
]

NEWSLETTERS = [  # (month number, file on GoDaddy)
    (1, "January%202026%20AAVC%20Newsletter.pdf"),
    (2, "February%202026%20AAVC%20Newsletter.pdf"),
    (3, "March%202026%20AAVC%20Newsletter.pdf"),
    (4, "April%202026%20AAVC%20Newsletter.pdf"),
    (5, "May%202026%20AAVC%20Newsletter.pdf"),
    (6, "June%202026%20AAVC%20Newsletter.pdf"),
    (7, "July%202026%20AAVC%20Newsletter.pdf"),
    (8, "August%202026%20AAVC%20Newsletter.pdf"),
    (9, "September%202026%20AAVC%20Newsletter.pdf"),
    (10, "OCTOBER%202026%20AAVC%20Newsletter.pdf"),
    (11, "NOVEMBER%202026%20AAVC%20Newsletter-38b6d73.pdf"),
]

REVIEWS = {  # key: (title, date, file on GoDaddy[, caption in place of the date])
    "cameras": ("Cameras for Filming Audio Shows", date(2026, 1, 24), "Cameras%20for%20Filming%20Audio%20Shows.pdf",
                "A buying guide, January 2026"),
    "member-music-night": ("Member Music Night", date(2026, 2, 25), "Member%20Music%20Night.pdf"),
    "lmc-momentum-z": ("LMC Scottsdale Momentum Z Debut", date(2026, 3, 5), "LMC%20Momentum%20Z%20Debut%20Event.pdf"),
    "trinaural": ("The SST Trinaural Processor", date(2026, 3, 25), "The%20SST%20Trinaural%20Processor.pdf"),
    "axpona-2026": ("AXPONA 2026 Summary", date(2026, 4, 22), "AXPONA%202026%20Summary%20Event.pdf"),
    "vinyl-vino": ("Cinematic Home A/V Vinyl and Vino", date(2026, 5, 1), "Cinematic%20Home%20AV%20Vinyl%20%26%20Vino%20Event.pdf"),
    "ravenscroft": ("Chamber @ Ravenscroft: The Power of Six", date(2026, 5, 9), "Chamber%20%40%20Ravenscroft%20-%20The%20Power%20of%20Six.pdf"),
    "lmc-wilson": ("LMC Wilson Audio Autobiography", date(2026, 5, 22), "LMC%20Wilson%20Audio%20Autobiography%20Event-e04d705.pdf"),
    "lmc-tempe-amps": ("LMC Tempe Amp Comparison: Tube vs. Solid-State", date(2026, 6, 18), "LMC%20Tempe%20Amp%20Comparison%20Event.pdf"),
    "final-m35": ("Final Model M35+ Demo", date(2026, 7, 18), "Final%20Model%2035%20Demo%20Event-7bf4649.pdf"),
    "speaker-cables": ("Speaker Cable Comparison", date(2026, 8, 22), "Speaker%20Cable%20Comparison%20Event.pdf"),
    "cinematic-speakers": ("Cinematic Home A/V Speaker Comparison", date(2026, 9, 23), "Cinematic%20Home%20AV%20Speaker%20Comparison%20Event.pdf"),
    "multichannel-final": ("Multichannel Final Speaker Demo", date(2026, 10, 24), "Multichannel%20Final%20Speaker%20Demo%20Event.pdf"),
}

FAITH = "Faith Lutheran Church, Parish Hall, 801 E Camelback Rd, Phoenix"
# A description is one paragraph, or a list of them; a list inside it is shown as bullet points.
EVENTS = [  # (date, time, title, where, description, review key)
    (date(2027, 1, 27), "7 to 9 PM", "Budget Hi-Fi Showcase", FAITH, [
        "How good has modern budget hi-fi really gotten? Kick off 2027 with the club as we put today's most "
        "talked-about electronics under $300 to the test, hear the latest club news, and spend a relaxed evening "
        "enjoying great music with fellow audiophiles.",
        "We'll hear what gear under $300 a component can do in a real room. For the baseline system, David Snyder "
        "is bringing:",
        ["Topping Micro 500 balanced amplifier (about 100 watts a channel, $229)",
         "Topping DX5 II DAC and preamp ($299)",
         "Fritz Carrera 7 BE monitors with an SVS 3000 Micro R|Evolution subwoofer",
         "Roon and Diretta as the digital source, streaming from TIDAL and Qobuz"],
        "We'll also take a few minutes to finalize our officer elections and share the club's plans for the year "
        "ahead, so it's a great meeting to attend.",
        "We'd love another budget system or two for comparison, such as the popular Aiyima D20 and A20 monoblocks. "
        "The one rule: anything brought for comparison should be a budget component still on sale today, under $300 "
        "a component. If you have one you'd like to hear in the system, let David Snyder know so we can plan the setup.",
        "Come curious, bring a few favorite tracks to share, and join us for a fun night of music and conversation.",
    ], None),
    (date(2026, 12, 12), "3 to 9 PM", "Annual end-of-year club party (potluck)", "The Harvells' home. Members get the address by email.",
     "Club President John Harvell and his wife, Ginette, host this potluck in their home. Music on the CLX system in the family room and the Lilium system upstairs.", None),
    (date(2026, 11, 18), "7 to 9 PM", "Subwoofer setup and demo", FAITH,
     "Member David Snyder walks through choosing subwoofers to go with your main speakers, finding where to put them, and blending them in level and time. The main speakers are Barrett Strong's DIY speakers from the September newsletter.", None),
    (date(2026, 10, 24), "2 to 6 PM", "Multichannel Final speaker demo", "A member's home in Phoenix",
     "Native 5.1 SACD playback, Jim Fosgate's all-tube 7.1 processor, and time permitting a 7.6.4 Dolby Atmos demo, all on Final electrostatic panels.", "multichannel-final"),
    (date(2026, 9, 23), "6 to 9 PM", "Cinematic Home A/V speaker comparison", "Cinematic Home A/V, 10658 N 32nd St, Phoenix",
     "John Acres demonstrates entry-level speakers from Estelon, YG Acoustics, Fyne and Totem Acoustic.", "cinematic-speakers"),
    (date(2026, 8, 22), "2 PM", "Speaker cable comparison", FAITH,
     "A blind comparison of eight speaker cables, cheap and expensive, using Paul Johnson's ABX comparator switch.", "speaker-cables"),
    (date(2026, 7, 18), "2 to 6 PM", "Final Model M35+ demo", FAITH,
     "The flagship Final M35+ electrostatics against the M15, driven by Coda Class A amplification.", "final-m35"),
    (date(2026, 6, 18), "6 to 8:30 PM", "Amp comparison at LMC Tempe: tube vs. solid-state", "LMC Tempe, 1705 W Ruby Dr, Suite 109, Tempe", "", "lmc-tempe-amps"),
    (date(2026, 5, 22), "", "Wilson Audio Autobiography at LMC", "LMC Home Entertainment", "", "lmc-wilson"),
    (date(2026, 5, 9), "7 PM", "Chamber @ Ravenscroft: The Power of Six", "Ravenscroft Hall, Scottsdale",
     "String sextets by Brahms and Glière, with a club gathering in the lobby before and after.", "ravenscroft"),
    (date(2026, 5, 1), "", "Vinyl and Vino", "Cinematic Home A/V, Phoenix", "", "vinyl-vino"),
    (date(2026, 4, 22), "", "AXPONA 2026 summary", "", "", "axpona-2026"),
    (date(2026, 3, 25), "7 PM", "The SST Trinaural Processor", "",
     "James Bongiorno's three-channel processor, which spreads a stereo recording across left, center and right.", "trinaural"),
    (date(2026, 3, 5), "", "Momentum Z debut at LMC Scottsdale", "LMC Scottsdale", "", "lmc-momentum-z"),
    (date(2026, 2, 25), "", "Member music night", "", "", "member-music-night"),
]
# Pictures that go with an event on azavclub.com, by date: (file under /assets/events/, alt text).
EVENT_IMAGES = {
    date(2027, 1, 27): ("2027-01-budget-hifi.jpg", "A drawing of a club demo night: a member shows a small hi-fi "
                        "system on a table to members seated in a church fellowship hall."),
}
TODAY = date(2026, 12, 15)  # the mock-up's "today"; the real site will use the date

LEADERS = [
    ("President", "John Harvell"),
    ("Vice President and Treasurer", "Paul Johnson"),
    ("Secretary", "David Snyder"),
    ("Newsletter editor", "James Welby"),
    ("Event reviewer", "David Das"),
    ("Steering Committee member", "Joe Roberts"),
    ("Steering Committee member", "Ravi Velnati"),
]


def day(d):
    return f"{d:%A}, {d:%B} {d.day}, {d.year}"


def page(path, title, body, description=""):
    cur = ' aria-current="page"'
    links = "\n".join(f'      <a href="{href}"{cur if href == path else ""}>{label}</a>' for href, label in NAV)
    doc_title = "Arizona Audio/Video Club" if path == "/" else f"{title}, Arizona Audio/Video Club"
    forward = FORWARD if path == "/" else ""
    THEME, DISPLAY = THEME_JS, DISPLAY_JS
    # The logo's panel, stamped with its hash so browsers fetch a changed copy (as tools/stamp.py does for the apps).
    SWITCH_V = hashlib.sha256((Path(__file__).resolve().parent.parent / "switch.js").read_bytes()).hexdigest()[:10]
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#121417">
{THEME}<meta name="robots" content="noindex, nofollow">
<title>{escape(doc_title)}</title>
<meta name="description" content="{escape(description or 'A friendly club of music lovers, tinkerers and home-theater fans in the Phoenix area, meeting every month to listen, compare and learn.')}">
{forward}<link rel="icon" type="image/png" href="/assets/azav-logo-96.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Newsreader:opsz,wght@6..72,500;6..72,600&family=Source+Sans+3:wght@400;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/site.css">
</head>
<body>
<!-- Generated by tools/mock_site.py. Edit that, not this page. -->
<div class="mock"><div class="wrap">This is a mock-up of the club's future public site, on a test server. Newsletters and reviews open from the current site.</div></div>

<header>
  <div class="wrap">
    <a class="brand" href="/" data-switch="site" aria-label="AZAVClub, go to the website or an app"><img src="/assets/azav-logo-96.png" alt="">AZAVClub</a>
    <a class="btn btn-primary members" href="/members/">Members app</a>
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
      <a href="/members/">Members app</a>
      <a href="/sc/">Steering Committee app</a>
      <a href="/privacy.html">Privacy</a>
    </nav>
    <div class="display">
      <h2 id="display-title">Display</h2>
      <p>Changes right away on this <span data-device>device</span>, here and in the Members app.</p>
      <div role="radiogroup" aria-labelledby="display-title" id="display-choice" class="display">
        <button type="button" class="seg-option" role="radio" aria-checked="true" data-pref="auto"><span class="dot"></span><span><b>Match my <span data-device>device</span></b><span class="sub">Uses the light or dark setting on your device</span></span></button>
        <button type="button" class="seg-option" role="radio" aria-checked="false" data-pref="dim"><span class="dot"></span><span><b>Dim Room</b><span class="sub">Light text on a dark background, easy in a dim room</span></span></button>
        <button type="button" class="seg-option" role="radio" aria-checked="false" data-pref="light"><span class="dot"></span><span><b>Light Gallery</b><span class="sub">Dark text on a light background, easy in daylight</span></span></button>
      </div>
    </div>
  </div>
</footer>
{DISPLAY}<script src="/switch.js?v={SWITCH_V}" defer></script>
</body>
</html>
"""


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


def event_image(d):
    if d not in EVENT_IMAGES:
        return ""
    f, alt = EVENT_IMAGES[d]
    return f'<img class="event-img" src="/assets/events/{f}" alt="{escape(alt)}" width="559" height="420" loading="lazy">'


def event_card(e, with_review=True):
    d, when, title, where, desc, review = e
    bits = [event_image(d), f'<p class="when">{day(d)}{", " + when if when else ""}</p>', f"<h3>{escape(title)}</h3>"]
    if where:
        bits.append(f'<p class="muted">{escape(where)}</p>')
    for para in ([desc] if isinstance(desc, str) else desc or []):
        if isinstance(para, list):
            bits.append("<ul>" + "".join(f"<li>{escape(x)}</li>" for x in para) + "</ul>")
        elif para:
            bits.append(f"<p>{escape(para)}</p>")
    if with_review and review:
        bits.append(f'<p><a href="{GD}{REVIEWS[review][2]}">Read the review (PDF)</a></p>')
    return '<article class="card event">' + "".join(bits) + "</article>"


ZOOM = """<article class="card event meeting">
      <p class="when">Every Friday, 7 PM Arizona time</p>
      <h3>Friday night Zoom call</h3>
      <p>Open to everyone. Non-members are welcome too.</p>
      <p class="muted">Members find the Zoom link on the Meetings tab of the Members app.</p>
    </article>"""


def cover(href, img, title, sub=""):
    return (f'<a class="cover" href="{href}"><img src="{img}" alt="" loading="lazy" width="480" height="621">'
            f'<span class="t">{escape(title)}</span>' + (f'<span class="s">{escape(sub)}</span>' if sub else "") + "</a>")


def newsletter_covers(items):
    return "".join(cover(GD + f, f"/assets/newsletters/2026-{m:02d}.jpg", f"{date(2026, m, 1):%B} 2026") for m, f in items)


def build():
    upcoming = [e for e in EVENTS if e[0] >= TODAY]
    upcoming.sort(key=lambda e: e[0])
    past = [e for e in EVENTS if e[0] < TODAY]
    nxt = upcoming[0]

    pages = {}
    lead = nxt[4] if isinstance(nxt[4], str) else nxt[4][0]  # the home page shows the first paragraph
    pages["/"] = ("Home", f"""  <div class="hero">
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
      {event_image(nxt[0])}
      <p class="when">{day(nxt[0])}, {nxt[1]}</p>
      <h3>{escape(nxt[2])}</h3>
      <p class="muted">{escape(nxt[3])}</p>
      <p>{escape(lead)}</p>
      <p><a href="/upcoming-events">Read the whole announcement</a>. <a href="/calendar">See the calendar</a>.</p>
    </div>
    <div class="card">
      <h2>Come as a guest</h2>
      <p>Your first visit is free. Tell the greeter at the door it's your first time.</p>
      <p class="muted">Dues are $35 a year, and your year starts the day you join. One membership covers your household.</p>
      <div class="row"><a class="btn btn-primary" href="/join">How to join</a></div>
    </div>
  </section>

  <section>
    <div class="head"><h2>Latest newsletters</h2><a href="/2026-newsletters">All 2026 newsletters</a></div>
    <div class="covers">{newsletter_covers(NEWSLETTERS[-1:-4:-1])}</div>
  </section>

  <section>
    <div class="head"><h2>Recent events</h2><a href="/past-events">All past events</a></div>
    <div class="grid two">{"".join(event_card(e) for e in past[:2])}</div>
  </section>

  <section>
    <div class="head"><h2>Steering Committee</h2><a href="/steering-committee">Who's who</a></div>
    <div class="card">
      <p>The club is run by volunteers. Club President John Harvell leads the Steering Committee, which plans the meetings and looks after the club.</p>
    </div>
  </section>""")

    pages["/calendar"] = ("Calendar", f"""  <h1 class="title">Calendar</h1>
  <p class="lede">Club meetings, demos and get-togethers. Most are in the Phoenix area; the Friday chat is online.</p>
  <section><h2>Every week</h2><div class="grid">{ZOOM}</div></section>
  <section><h2>Coming up</h2><div class="grid">{"".join(event_card(e) for e in upcoming)}</div></section>
  <section><div class="head"><h2>Earlier this year</h2><a href="/past-events">All past events</a></div><div class="grid two">{"".join(event_card(e) for e in past[:4])}</div></section>""",
        "Club meetings, demos and the weekly Friday Zoom call.")

    pages["/join"] = ("Join", """  <h1 class="title">Join the club</h1>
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
      <p>Dues are <b class="num">$35</b> a year. Your year starts the day you join, so there's no wrong time to sign up.</p>
      <p>We'll email you before your year is up, and renewing keeps the same date.</p>
      <p class="muted">One membership covers your household: your spouse, partner or family at home.</p>
    </div>
  </section>
  <section>
    <h2>Other ways to pay</h2>
    <div class="grid two" style="margin-top:20px">
      <div class="card"><h3>At a meeting</h3><p>Pay the Treasurer by cash or check at any meeting.</p></div>
      <div class="card"><h3>Away from Arizona?</h3><p>Join or renew in the Members app from anywhere, with PayPal or a card. It takes about five minutes.</p><div class="row"><a class="btn btn-ghost" href="/members/">Open the Members app</a></div></div>
    </div>
  </section>""", "How to join the Arizona Audio/Video Club: dues, guest visits and ways to pay.")

    pages["/upcoming-events"] = ("Upcoming events", f"""  <h1 class="title">Upcoming events</h1>
  <p class="lede">Members get the details, and any changes, by email.</p>
  <section><div class="grid">{"".join(event_card(e) for e in upcoming)}{ZOOM}</div></section>""",
        "What's next at the Arizona Audio/Video Club.")

    pages["/past-events"] = ("Past events", f"""  <h1 class="title">Past events</h1>
  <p class="lede">What the club got up to in 2026. Most events have a full review with photos.</p>
  <section><div class="grid two">{"".join(event_card(e) for e in past)}</div></section>
  <section><div class="card"><p>Events from 2020 to 2025, with photos, are still on the <a href="https://azavclub.com/past-events">current club site</a>. They move here before it closes.</p></div></section>""",
        "Club events in 2026, with links to the full reviews.")

    rv = sorted(REVIEWS.items(), key=lambda kv: kv[1][1], reverse=True)
    pages["/2026-event-reviews"] = ("2026 event reviews", f"""  <h1 class="title">2026 event reviews</h1>
  <p class="lede">Write-ups and photos from each event, by David Das, the club's event reviewer. Tap one to open it.</p>
  <section><div class="covers">{"".join(cover(GD + r[2], f"/assets/reviews/2026-{k}.jpg", r[0], r[3] if len(r) > 3 else day(r[1])) for k, r in rv)}</div></section>
  <section><div class="card"><p>Reviews from 2024 and 2025 are on the <a href="https://azavclub.com/2025-event-reviews">current club site</a> for now.</p></div></section>""",
        "Reviews of 2026 club events, with photos.")

    pages["/2026-newsletters"] = ("2026 newsletters", f"""  <h1 class="title">2026 newsletters</h1>
  <p class="lede">Every issue of the club newsletter, edited by James Welby. Tap one to open it.</p>
  <section><div class="covers">{newsletter_covers(NEWSLETTERS[::-1])}</div></section>
  <section><div class="card"><p>Newsletters from 2022 to 2025 are on the <a href="https://azavclub.com/2025-newsletters">current club site</a> for now.</p></div></section>""",
        "The Arizona Audio/Video Club's 2026 newsletters.")

    rows = "".join(f'<div><span>{escape(role)}</span><span>{escape(name)}</span></div>' for role, name in LEADERS)
    pages["/steering-committee"] = ("Steering Committee", f"""  <h1 class="title">Steering Committee</h1>
  <p class="lede">The volunteers who plan the meetings and look after the club. Officers are elected each December and take over on January 1.</p>
  <section><div class="card"><div class="roles">{rows}</div></div></section>
  <section><div class="card"><p class="muted">On the finished site, this list comes straight from the roles set in the Steering Committee app, so it's always current.</p></div></section>""",
        "Who runs the Arizona Audio/Video Club.")

    for path, (title, body, *desc) in pages.items():
        out = ROOT / "index.html" if path == "/" else ROOT / path.strip("/") / "index.html"
        out.parent.mkdir(exist_ok=True)
        out.write_text(page(path, title, body, desc[0] if desc else ""))
        print(out.relative_to(ROOT))


if __name__ == "__main__":
    build()
