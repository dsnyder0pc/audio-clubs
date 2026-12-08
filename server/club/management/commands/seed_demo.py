"""Fictional sample members for the proof of concept, dated relative to today
so the statuses (current, due, grace, lapsed...) always look right.
Every sample address ends in @example.com. Real people are never seeded."""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from club.models import CheckIn, Person, WelcomeCall

D = lambda n: timezone.localdate() + timedelta(days=n)
SAMPLE = [
    # name, nickname, days until term end (None: special), since, interests, extra
    ("Robert Hennessey", "Bob", 43, 2017, ["Vintage Gear", "Vinyl Collecting", "Room Acoustics & DSP"], {"phone": "(623) 555-0182"}),
    ("Gary Morales", "", 260, 2021, ["Vintage Gear", "Vinyl Collecting"], {}),
    ("Walt Brenner", "", None, 2004, ["DIY Audio", "Headphones", "Tube Amplification"], {"lifetime": True}),
    ("Denise Rowan", "", -21, 2022, ["Vinyl Collecting", "Tube Amplification", "Live Music"], {"phone": "(623) 555-0119"}),
    ("Frank Delgado", "", -124, 2018, ["CD/SACD Collecting", "Vinyl Collecting"], {}),
    ("Ray Lindqvist", "", 127, 2020, ["Vintage Gear", "Live Music"], {}),
    ("Arturo Villalobos", "", 209, 2023, ["Room Acoustics & DSP", "Lossless Streaming", "DIY Audio"], {"phone": "(623) 555-0164"}),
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


def email_for(name):
    words = name.lower().replace(" and ", " ").split()
    return f"{words[0]}.{words[-1]}@example.com"


class Command(BaseCommand):
    help = "Add (or refresh) fictional sample members. Touches only @example.com records."

    def handle(self, *args, **opts):
        today = timezone.localdate()
        for name, nick, days, since, interests, extra in SAMPLE:
            p, _ = Person.objects.get_or_create(email=email_for(name), defaults={"name": name})
            p.name, p.nickname, p.member_since, p.interests = name, nick, since, interests
            p.phone = extra.get("phone", "")
            p.lifetime = bool(extra.get("lifetime"))
            p.awaiting_welcome = False
            if days is not None:
                p.term_end = D(days)
                p.term_start = p.term_end.replace(year=p.term_end.year - 1)
            p.save()
        for name, paid_days, interests, phone in CANDIDATES:
            p, _ = Person.objects.get_or_create(email=email_for(name), defaults={"name": name})
            p.name, p.interests, p.phone, p.awaiting_welcome = name, interests, phone, True
            p.term_start = p.term_end = None
            p.paid_on = timezone.now() + timedelta(days=paid_days)
            p.member_since = today.year
            p.save()
        mike = Person.objects.get(email=email_for("Mike Brandt"))
        if not mike.calls.exists():
            hal = Person.objects.get(email=email_for("Hal Simmons"))
            WelcomeCall.objects.create(person=mike, by=hal, outcome="Left a message", at=timezone.now() - timedelta(days=8))
        if not CheckIn.objects.filter(kind="guest", guest_name="Ken Albright").exists():
            CheckIn.objects.create(kind="guest", guest_name="Ken Albright", guest_email="ken.albright@example.com",
                                   day=today - timedelta(days=36), at=timezone.now() - timedelta(days=36))
        self.stdout.write(self.style.SUCCESS(f"Sample data ready: {Person.objects.filter(email__endswith='@example.com').count()} fictional people."))
