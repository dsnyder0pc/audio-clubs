"""Keep track of the records made on the test site, so test accounts don't move to production.

Members loaded from the club's spreadsheet always move. Every other record was made on the test
site, by joining in the app, by a member adding a household member, or by an officer, and needs a
decision: a test account stays behind, a real person moves. Joining in the app on the test site
is marked as a test automatically. A household member a spreadsheet member added counts as real,
unless it looks made up (a +tag address, a domain like example.com, a name like "Test"), which
puts it on the list to check (owner, 2026-12-16). Any other household member follows its leader.

    manage.py test_accounts                  # the three lists: test, real, not sorted yet
    manage.py test_accounts --count          # the numbers only
    manage.py test_accounts --test EMAIL ... # these are test accounts
    manage.py test_accounts --keep EMAIL ... # these are real people, who move to production
    manage.py test_accounts --unsort EMAIL ...

The copy to production (ops/README.md) must take only spreadsheet members and records marked real,
and must refuse while any record is not sorted yet. This prints names, never email addresses, so
its output is safe to read aloud or paste into a note.
"""
import re

from django.core.management.base import BaseCommand, CommandError

from club.models import Person


def made_here():
    """Records not loaded from the spreadsheet, removed ones included (they hold payments)."""
    return Person.objects.filter(sheet_row={}).select_related("household_of").order_by("name")


# Addresses and names nobody real has. Kept short on purpose: a false alarm only asks the owner to
# look, and anything not caught here still defaults to real only inside a real member's household.
FAKE_DOMAINS = {"example.com", "example.org", "example.net", "test.com", "mailinator.com"}
FAKE_WORDS = {"test", "tester", "testing", "fake", "demo", "dummy", "sample", "asdf", "foo", "bar", "xxx"}


def looks_fake(p):
    """Why this record looks made up, or "" if it doesn't."""
    email = (p.email or "").lower()
    local, _, domain = email.partition("@")
    if "+" in local:
        return "a +tag address"
    if domain in FAKE_DOMAINS or domain.endswith((".test", ".example", ".invalid")):
        return f"an address at {domain}"
    words = set(re.findall(r"[a-z]+", p.name.lower()))
    if words & FAKE_WORDS:
        return "the name"
    if len(words) < 2:
        return "only one name"
    lead = p.household_of
    if lead and lead.email and email and email.split("@")[0].split("+")[0] == lead.email.lower().split("@")[0]:
        return "the leader's own address"
    return ""


def verdict(p):
    """True (test), False (real) or None (to check). A mark always wins. A spreadsheet member's
    household member counts as real unless it looks made up; any other household member follows
    its leader."""
    if p.test_account is not None:
        return p.test_account
    lead = p.household_of
    if lead is not None:
        if lead.sheet_row:
            return None if looks_fake(p) else False
        return verdict(lead) if lead.household_of_id is None else lead.test_account
    return None


def how(p):
    if p.household_of_id:
        return f"in {p.household_of.name}'s household"
    pay = p.payments.filter(purpose="join").order_by("paid_at").first()
    if pay:
        return f"joined with {pay.get_method_display()} on {pay.paid_at:%b %-d, %Y}"
    return f"added on {p.created:%b %-d, %Y}"


class Command(BaseCommand):
    help = "List and sort the records made on the test site: test accounts stay behind at the move to production."

    def add_arguments(self, parser):
        parser.add_argument("--count", action="store_true", help="Print the numbers only.")
        parser.add_argument("--test", nargs="+", metavar="EMAIL", help="Mark these as test accounts.")
        parser.add_argument("--keep", nargs="+", metavar="EMAIL", help="Mark these as real people, who move.")
        parser.add_argument("--unsort", nargs="+", metavar="EMAIL", help="Clear the mark.")

    def handle(self, *args, **o):
        for flag, value in (("test", True), ("keep", False), ("unsort", None)):
            for email in o[flag] or []:
                p = Person.objects.filter(email__iexact=email.strip()).first()
                if not p:
                    raise CommandError(f"No record has the email address {email}.")
                if p.sheet_row:
                    raise CommandError(f"{p.name} came from the club's spreadsheet and always moves to production.")
                p.test_account = value
                p.save(update_fields=["test_account"])
                word = {True: "a test account", False: "real", None: "not sorted"}[value]
                self.stdout.write(f"{p.name}: {word}.")
        if o["test"] or o["keep"] or o["unsort"]:
            return
        groups = {True: [], False: [], None: []}
        for p in made_here():
            groups[verdict(p)].append(p)
        sheet = Person.objects.exclude(sheet_row={}).count()
        if o["count"]:
            self.stdout.write(f"From the spreadsheet: {sheet}. Made on the test site: test {len(groups[True])}, "
                              f"real {len(groups[False])}, to check {len(groups[None])}.")
            return
        titles = {True: "Test accounts (stay behind)", False: "Real people made here (move to production)",
                  None: "To check (decide with --test or --keep)"}
        for key in (None, True, False):
            self.stdout.write(f"{titles[key]}: {len(groups[key])}")
            for p in groups[key]:
                gone = ", removed" if p.removed_on else ""
                why = looks_fake(p) if key is None and p.household_of_id else ""
                flag = f". Looks made up: {why}" if why else ""
                self.stdout.write(f"  {p.name}, {how(p)}{gone}{flag}")
        self.stdout.write(f"From the spreadsheet (always move): {sheet}")
