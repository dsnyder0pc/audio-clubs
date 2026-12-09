"""Give someone an SC role (creating their record if needed):
    manage.py grant_role you@example.com admin --name "Your Name"
Roles: admin (proof of concept only), president, treasurer, secretary,
vice_president, greeter, welcome_caller, editor. Use --end to take a role away now."""
from django.core.management.base import BaseCommand, CommandError
from datetime import timedelta

from django.utils import timezone

from club.models import Person, Role


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("role", choices=[r for r, _ in Role.ROLES])
        parser.add_argument("--name")
        parser.add_argument("--end", action="store_true")

    def handle(self, email, role, name=None, end=False, **_):
        email = email.strip().lower()
        p = Person.objects.filter(email=email).first()
        if not p:
            if not name:
                raise CommandError("No one has that email yet. Add --name to create them.")
            p = Person.objects.create(email=email, name=name, member_since=timezone.localdate().year,
                                      term_start=timezone.localdate(), term_end=timezone.localdate().replace(year=timezone.localdate().year + 1))
        if end:
            n = Role.objects.filter(person=p, role=role, end__isnull=True).update(end=timezone.localdate() - timedelta(days=1))
            self.stdout.write(f"Ended {n} {role} role(s) for {p.name}.")
        else:
            Role.objects.get_or_create(person=p, role=role, end=None)
            self.stdout.write(f"{p.name} <{p.email}>: {', '.join(p.roles_now())}")
