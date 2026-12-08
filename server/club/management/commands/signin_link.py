"""Print a one-time sign-in code and link for someone, without email.
For bootstrapping (before club email is connected) and for helping a member
by phone. Works once, for 7 days, like an officer-sent link.
    manage.py signin_link someone@example.com [--next sc]"""
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from club.auth_views import issue, link_url
from club.models import Person


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("--next", default="", choices=["", "sc", "renew", "profile", "card"])

    def handle(self, email, next="", **_):
        p = Person.objects.filter(email=email.strip().lower()).first()
        if not p:
            raise CommandError("No one has that email address.")
        token, code = issue(p, p.email, "self", next, life=timedelta(days=settings.OFFICER_LINK_DAYS))
        self.stdout.write(f"{p.name}\n  code: {code}  (type it after asking for a code with {p.email})\n  link: {link_url(token)}\n")
