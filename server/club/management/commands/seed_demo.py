"""Fictional sample members for the proof of concept, dated relative to today
so the statuses (current, due, grace, lapsed...) always look right.
Every sample address ends in @example.com. Real people are never seeded."""
import hashlib
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from club import geo, website
from club.models import CheckIn, Person, SiteEvent, WelcomeCall

D = lambda n: timezone.localdate() + timedelta(days=n)
SAMPLE = [
    # name, nickname, days until term end (None: special), since, interests, extra
    ("Robert Hennessey", "Bob", 43, 2017, ["Vintage Gear", "Vinyl Collecting", "Room Acoustics & DSP"], {"phone": "623-555-0182"}),
    ("Gary Morales", "", 260, 2021, ["Vintage Gear", "Vinyl Collecting"], {}),
    ("Walt Brenner", "", None, 2004, ["DIY Audio", "Headphones", "Tube Amplification"], {"lifetime": True}),
    ("Denise Rowan", "", -21, 2022, ["Vinyl Collecting", "Tube Amplification", "Live Music"], {"phone": "623-555-0119"}),
    ("Frank Delgado", "", -124, 2018, ["CD/SACD Collecting", "Vinyl Collecting"], {}),
    ("Ray Lindqvist", "", 127, 2020, ["Vintage Gear", "Live Music"], {}),
    ("Arturo Villalobos", "", 209, 2023, ["Room Acoustics & DSP", "Lossless Streaming", "DIY Audio"], {"phone": "623-555-0164"}),
    ("Pat and Lynn Okafor", "", 89, 2024, ["Home Cinema / Atmos"], {}),
    ("Linda Park", "", 315, 2017, ["Lossless Streaming", "Headphones"], {}),
    ("Hal Simmons", "", 56, 2016, ["Tube Amplification", "Vinyl Collecting"], {}),
    ("Marjorie Tate", "", 276, 2019, ["Live Music", "Vinyl Collecting"], {}),
    ("Doug Pruitt", "", -42, 2021, ["DIY Audio"], {}),
    ("Ed Kowalski", "", -337, 2012, ["Vintage Gear"], {}),
    ("Steve Ng", "", 165, 2025, ["Headphones", "Lossless Streaming"], {}),
]
CANDIDATES = [
    ("Tom Reyes", -3, ["Vinyl Collecting", "Home Cinema / Atmos"], "(480) 555-0142"),
    ("Sandra Liu", -2, ["Headphones", "Lossless Streaming"], "(602) 555-0177"),
    ("Mike Brandt", -11, ["DIY Audio", "Tube Amplification"], "(623) 555-0131"),
]


# Made-up West Valley cities, so the public "members near you" examples have something to show.
# Peoria, Sun City West and Glendale have 3 or more members, so they can be named; the rest can't.
CITIES = {
    "Robert Hennessey": "Peoria", "Gary Morales": "Sun City West", "Walt Brenner": "Glendale",
    "Denise Rowan": "Glendale", "Frank Delgado": "Peoria", "Ray Lindqvist": "Sun City West",
    "Arturo Villalobos": "Surprise", "Pat and Lynn Okafor": "Litchfield Park", "Linda Park": "Peoria",
    "Hal Simmons": "Sun City West", "Marjorie Tate": "Glendale", "Doug Pruitt": "Surprise",
    "Ed Kowalski": "Goodyear", "Steve Ng": "Peoria",
    "Tom Reyes": "Avondale", "Sandra Liu": "Peoria", "Mike Brandt": "Glendale",
}
ZIPS = {"Peoria": "85383", "Sun City West": "85375", "Glendale": "85308", "Surprise": "85374",
        "Litchfield Park": "85340", "Goodyear": "85395", "Avondale": "85323"}


# Rough middles of those cities, so sample members get drive times without a lookup (their
# street addresses are made up and wouldn't match).
CENTERS = {"Peoria": (33.640, -112.260), "Sun City West": (33.665, -112.355), "Glendale": (33.640, -112.190),
           "Surprise": (33.630, -112.375), "Litchfield Park": (33.495, -112.360), "Goodyear": (33.445, -112.390),
           "Avondale": (33.440, -112.320)}
# What some sample members chose to share with other members.
SHARES = {
    "Walt Brenner": {"email": True, "days": ["Weekends"], "times": ["Afternoons"]},
    "Gary Morales": {"email": True, "days": ["Weekdays"], "times": ["Afternoons"]},
    "Denise Rowan": {"phone": True},
    "Arturo Villalobos": {"email": True, "phone": True, "days": ["Weekdays"], "times": ["Evenings"]},
    "Pat and Lynn Okafor": {"email": True},
}


def sample_point(name):
    """A made-up point within a couple of miles of the member's city middle, the same every time."""
    h = hashlib.sha256(name.encode()).digest()
    lat, lon = CENTERS[CITIES[name]]
    return lat + (h[0] / 255 - 0.5) * 0.04, lon + (h[1] / 255 - 0.5) * 0.04


def place(p, name, i):
    """Give a sample member a made-up address and map point, unless they already have one."""
    p.addresses = p.addresses or sample_address(name, i)
    if p.home_lat is None:
        p.home_lat, p.home_lon = sample_point(name)
        a = geo.arizona_address(p)
        p.home_key = geo._key(a) if a else ""


def sample_address(name, i):
    city = CITIES[name]
    return [{"line1": f"{1200 + i * 137} W Example Ave", "line2": "", "city": city, "state": "AZ", "zip": ZIPS[city]}]


def email_for(name):
    words = name.lower().replace(" and ", " ").split()
    return f"{words[0]}.{words[-1]}@example.com"


# Fictional events for the public site, by days from today. Titles start "Sample" so they're never
# mistaken for real ones, and seed_demo touches no other events.
SAMPLE_EVENTS = [
    (20, "7 to 9 PM", "Sample: turntable setup night",
     "Bring a record you know well. We'll set up two turntables side by side and hear what alignment does.",
     "<p>We'll cover:</p><ul><li>Tracking force and anti-skate</li><li>Azimuth, by ear and by test record</li></ul>"),
    (48, "2 to 5 PM", "Sample: headphone afternoon",
     "A relaxed afternoon of headphones and amplifiers from members' own collections.", ""),
    (-25, "7 to 9 PM", "Sample: room treatment before and after",
     "We measured a member's room, added panels, and measured again.", ""),
    (-60, "7 PM", "Sample: streaming services compared",
     "Three streaming services, the same tracks, and a show of hands.", ""),
]


class Command(BaseCommand):
    help = ("Add (or refresh) fictional sample members and public-site events, then build the site. "
            "Touches only @example.com records and events marked as samples.")

    def add_arguments(self, parser):
        parser.add_argument("--no-site", dest="site", action="store_false", help="don't build the public site")

    def handle(self, *args, **opts):
        today = timezone.localdate()
        for i, (name, nick, days, since, interests, extra) in enumerate(SAMPLE):
            p, _ = Person.objects.get_or_create(email=email_for(name), defaults={"name": name})
            place(p, name, i)
            if name in SHARES and not p.sharing:
                p.sharing = {"email": False, "phone": False, "days": [], "times": [], **SHARES[name]}
            p.name, p.nickname, p.member_since, p.interests = name, nick, since, interests
            p.phone = extra.get("phone", "")
            p.lifetime = bool(extra.get("lifetime"))
            p.awaiting_welcome = False
            if days is not None:
                p.term_end = D(days)
                p.term_start = p.term_end.replace(year=p.term_end.year - 1)
            p.save()
        for i, (name, paid_days, interests, phone) in enumerate(CANDIDATES):
            p, _ = Person.objects.get_or_create(email=email_for(name), defaults={"name": name})
            place(p, name, 20 + i)
            p.name, p.interests, p.phone, p.awaiting_welcome = name, interests, phone, True
            p.paid_on = timezone.now() + timedelta(days=paid_days)
            p.approved_on = None
            p.term_start = timezone.localtime(p.paid_on).date()  # a member from the day they paid (D19)
            p.term_end = p.term_start.replace(year=p.term_start.year + 1)
            p.member_since = today.year
            p.save()
        mike = Person.objects.get(email=email_for("Mike Brandt"))
        if not mike.calls.exists():
            hal = Person.objects.get(email=email_for("Hal Simmons"))
            WelcomeCall.objects.create(person=mike, by=hal, outcome="Left a message", at=timezone.now() - timedelta(days=8))
        if not CheckIn.objects.filter(kind="guest", guest_name="Ken Albright").exists():
            CheckIn.objects.create(kind="guest", guest_name="Ken Albright", guest_email="ken.albright@example.com",
                                   day=today - timedelta(days=36), at=timezone.now() - timedelta(days=36))
        for days, time, title, summary, body in SAMPLE_EVENTS:
            e = SiteEvent.objects.filter(title=title).first() or SiteEvent(title=title)
            e.day, e.time, e.place = today + timedelta(days=days), time, "Sample Community Hall, 100 Example St, Phoenix"
            e.summary, e.body = summary, website.clean_html(body)
            e.save()
            e.live = website.live_copy(e)
            e.save(update_fields=["live"])
        if opts.get("site", True):
            website.build()
        self.stdout.write(self.style.SUCCESS(f"Sample data ready: {Person.objects.filter(email__endswith='@example.com').count()} fictional people."))
