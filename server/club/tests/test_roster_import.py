"""Loading the membership spreadsheet (D15)."""
import io
from datetime import date, datetime

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from club import rules
from club.models import AuditEntry, Payment, Person


HEADER_2026 = ["First Name", "Last Name", "Display Name", "Amount Paid", "Payment Method", "SC 2026", "Business",
               "EMAIL", "Update Email", "PHONE", "STREET ADDRESS", "CITY/STATE/ZIP", "Date Paid"]



HEADER_2025 = ["First Name", "Last Name", "Display Name", "Amount Paid", "Payment Method", "SC 2025", "Business",
               "EMAIL", "PHONE", "STREET ADDRESS", "CITY/STATE/ZIP", "Date Paid"]



def roster_book(path, rows_2026, rows_2025=(), rows_2021=()):
    """A made-up workbook shaped like the club's: one tab per year, newest first."""
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "2026"
    ws.append(HEADER_2026)
    for r in rows_2026:
        ws.append([r.get(k) for k in ("first", "last", "display", "amount", "method", "sc", "biz", "email",
                                      "new_email", "phone", "street", "csz", "date")])
    ws = wb.create_sheet("2025")
    ws.append(HEADER_2025)
    for r in rows_2025:
        ws.append([r.get(k) for k in ("first", "last", "display", "amount", "method", "sc", "biz", "email",
                                      "phone", "street", "csz", "date")])
    ws = wb.create_sheet("2021")
    ws.append(["First Name", "Last Name", "2021 Paid Member", "EMAIL"])
    for r in rows_2021:
        ws.append([r["first"], r["last"], "Yes", r["email"]])
    wb.create_sheet("former members").append(["FORMER MEMBERS", "EMAIL"])
    wb.save(path)



def zoe(**kw):
    return {"first": "Zoë ", "last": "Quill", "amount": 35, "method": "Paypal", "email": " Zoe.Quill@Example.com",
            "phone": "‭602-555-0101‬", "street": "1 Example Way", "csz": "Sun City West Az 85375",
            "date": datetime(2026, 1, 9), **kw}



@override_settings(MAIL_BACKEND="outbox", PAYPAL_MODE="pretend", POC=False, GEOCODER="off")
class RosterImportTests(TestCase):
    """Loading the club's membership spreadsheet must be safe to repeat with a newer copy (2026-12-09)."""

    def setUp(self):
        import tempfile
        self.dir = tempfile.mkdtemp()
        self.path = f"{self.dir}/roster.xlsx"

    def run_import(self, *args):
        out = io.StringIO()
        call_command("import_roster", self.path, *args, stdout=out)
        return out.getvalue()

    def test_dry_run_saves_nothing(self):
        roster_book(self.path, [zoe()])
        out = self.run_import()
        self.assertIn("Would add: 1", out)
        self.assertFalse(Person.objects.exists())

    def test_a_paid_member_is_current_through_december_with_the_payment_dated(self):
        roster_book(self.path, [zoe()], rows_2021=[zoe(email="zoe.quill@example.com")])
        self.run_import("--apply")
        p = Person.objects.get()
        self.assertEqual((p.name, p.email, p.phone), ("Zoë Quill", "zoe.quill@example.com", "602-555-0101"))
        self.assertEqual(p.addresses[0]["city"], "Sun City West")
        self.assertEqual(p.addresses[0]["state"], "AZ")
        self.assertEqual((p.term_start, p.term_end), (date(2026, 1, 1), date(2026, 12, 31)))
        self.assertEqual(p.member_since, 2021, "the first year on any tab")
        pay = Payment.objects.get(person=p)
        self.assertEqual((pay.source, pay.method, str(pay.amount)), ("sheet:2026", "paypal", "35.00"))
        self.assertEqual(timezone.localtime(pay.paid_at).date(), date(2026, 1, 9))
        self.assertTrue(AuditEntry.objects.filter(action="roster-import").exists())

    def test_members_from_the_sheet_count_as_already_welcomed(self):
        """Only people who join in the app get the welcome call (owner, 2026-12-09)."""
        roster_book(self.path, [zoe()], rows_2021=[zoe(email="zoe.quill@example.com", date=datetime(2021, 2, 3))])
        self.run_import("--apply")
        p = Person.objects.get()
        self.assertFalse(p.awaiting_welcome)
        self.assertEqual(p.approved_on, date(2021, 1, 1), "January 1 of their first year on any tab")
        # A member loaded before this rule gets it on the next import, once.
        Person.objects.update(approved_on=None)
        self.assertIn("welcomed (from the sheet)", self.run_import("--apply"))
        self.assertIn("Unchanged: 1", self.run_import("--apply"))
        # Someone who joined in the app and is waiting for their call is left waiting.
        Person.objects.update(approved_on=None, awaiting_welcome=True)
        self.run_import("--apply")
        self.assertIsNone(Person.objects.get().approved_on)

    def test_the_same_row_twice_is_skipped_and_a_household_member_is_added_once(self):
        roster_book(self.path, [zoe(), zoe(), zoe(first="Al", amount=None)])
        out = self.run_import("--apply")
        self.assertIn("same email as row 2", out)
        self.assertEqual(Person.objects.count(), 2)
        self.run_import("--apply")
        self.assertEqual(Person.objects.count(), 2, "importing again adds no one")

    def test_importing_again_changes_nothing(self):
        roster_book(self.path, [zoe()])
        self.run_import("--apply")
        out = self.run_import("--apply")
        self.assertIn("Unchanged: 1", out)
        self.assertEqual(Person.objects.count(), 1)
        self.assertEqual(Payment.objects.count(), 1)

    def test_a_newer_sheet_adds_people_and_applies_changes(self):
        roster_book(self.path, [zoe()])
        self.run_import("--apply")
        roster_book(self.path, [zoe(phone="623-555-0199", date=datetime(2026, 1, 10)),
                                {"first": "Abe", "last": "Lane", "amount": 35, "method": "Check",
                                 "email": "abe.lane@example.com", "date": datetime(2026, 3, 2)}])
        out = self.run_import("--apply")
        self.assertIn("Added: 1", out)
        p = Person.objects.get(email="zoe.quill@example.com")
        self.assertEqual(p.phone, "623-555-0199")
        pay = Payment.objects.get(person=p)
        self.assertEqual(timezone.localtime(pay.paid_at).date(), date(2026, 1, 10), "the payment is corrected, not doubled")

    def test_what_a_member_changed_in_the_app_is_kept(self):
        roster_book(self.path, [zoe()])
        self.run_import("--apply")
        p = Person.objects.get()
        p.phone = "(480) 555-0123"
        p.save()
        roster_book(self.path, [zoe(phone="623-555-0199")])
        out = self.run_import("--apply")
        p.refresh_from_db()
        self.assertEqual(p.phone, "480-555-0123")
        self.assertIn("phone: kept what's in the app", out)

    def test_a_term_is_never_shortened(self):
        roster_book(self.path, [zoe()])
        self.run_import("--apply")
        p = Person.objects.get()
        p.term_end = date(2027, 2, 3)  # renewed in the app
        p.save()
        self.run_import("--apply")
        p.refresh_from_db()
        self.assertEqual(p.term_end, date(2027, 2, 3))

    def test_unpaid_this_year_falls_back_to_the_last_year_paid(self):
        abe25 = {"first": "Abe", "last": "Lane", "amount": 35, "method": "PayPal", "email": "abe.lane@example.com",
                 "date": datetime(2025, 2, 1)}
        roster_book(self.path, [{"first": "Abe", "last": "Lane", "email": "abe.lane@example.com"},
                                {"first": "Cy", "last": "Moss", "email": "cy.moss@example.com"}], rows_2025=[abe25])
        out = self.run_import("--apply")
        abe = Person.objects.get()
        self.assertEqual(abe.term_end, date(2025, 12, 31))
        self.assertIn("Cy Moss: on the 2026 tab, but no dues paid on any tab", out)
        self.assertFalse(Payment.objects.exists(), "only the roster tabs' payments are recorded")

    def test_perpetual_membership_is_lifetime(self):
        roster_book(self.path, [zoe(amount=0, sc="Perpetual Membership")])
        self.run_import("--apply")
        p = Person.objects.get()
        self.assertTrue(p.lifetime)
        self.assertFalse(Payment.objects.exists())

    def test_industry_in_the_sc_column_makes_an_industry_member(self):
        """D36: no dues, so no payment and no "no dues paid" skip, and a later import never undoes it."""
        roster_book(self.path, [zoe(amount=0, sc="Industry", date=None)])
        out = self.run_import("--apply")
        p = Person.objects.get()
        self.assertTrue(p.industry and not p.lifetime)
        self.assertEqual(rules.status(p), "industry")
        self.assertNotIn("no dues paid", out)
        self.assertFalse(Payment.objects.exists())
        roster_book(self.path, [zoe(amount=0, sc="")])
        self.run_import("--apply")
        self.assertTrue(Person.objects.get().industry)

    def test_the_update_email_column_moves_the_account(self):
        roster_book(self.path, [zoe()])
        self.run_import("--apply")
        roster_book(self.path, [zoe(new_email="zq@example.org")])
        self.run_import("--apply")
        self.assertEqual(Person.objects.get().email, "zq@example.org")

    def test_sheet_problems_are_reported_not_guessed(self):
        roster_book(self.path, [zoe(date=None), zoe(email="zoe.quill@example.com", first="Twin"),
                                zoe(email="not an email", first="Nobody"),
                                zoe(email="b@example.com", first="Bea", method="Water Contributions", date=46078,
                                    csz="Somewhere")])
        out = self.run_import("--apply")
        self.assertIn("dues paid, but no date", out)
        # A second person on the tab with the same email is a household member who shares it (D25).
        twin = Person.objects.get(name="Twin Quill")
        self.assertIsNone(twin.email)
        self.assertEqual(twin.household_of.name, "Zoë Quill")
        self.assertIn("paid dues of their own", out)
        self.assertIn("no usable email address", out)
        self.assertIn("recorded as Other", out)
        self.assertIn("couldn't read the city", out)
        bea = Person.objects.get(email="b@example.com")
        self.assertEqual(timezone.localtime(Payment.objects.get(person=bea).paid_at).date(), date(2026, 2, 25))
        self.assertFalse(Payment.objects.filter(person__email="zoe.quill@example.com").exists())

    def test_a_row_carried_over_from_last_year_is_flagged(self):
        roster_book(self.path, [zoe(date=datetime(2025, 5, 23))], rows_2025=[zoe(date=datetime(2025, 5, 23))])
        out = self.run_import()
        self.assertIn("may be carried over and 2026 unpaid", out)

    def test_dues_from_2027_run_twelve_months_from_the_day_received(self):
        from club import roster
        row = roster.Row(year=2027, line=2, name="A B", email="a@example.com", new_email="", phone="", address=None,
                         amount=35, method="paypal", method_text="PayPal", paid=date(2026, 12, 20), sc="")
        self.assertEqual(roster.term_for(row), (date(2026, 12, 20), date(2027, 12, 20)))

    def test_renewing_a_calendar_year_membership_starts_the_anniversary_on_payment_day(self):
        """Transition clause: 2027 dues run twelve months from the day received (2026-12-09)."""
        roster_book(self.path, [zoe()])
        self.run_import("--apply")
        p = Person.objects.get()
        self.assertTrue(rules.calendar_term(p))
        for on in (date(2026, 12, 15), date(2027, 1, 20)):  # early, and in the grace period
            self.assertEqual(rules.renewal_term(p, on), (on, rules.add_year(on)))
        rules.apply_renewal(p, timezone.make_aware(datetime(2027, 1, 20, 10)))
        self.assertEqual(p.term_end, date(2028, 1, 20))
        self.assertFalse(rules.calendar_term(p), "from then on it's an anniversary term like any other")
        self.assertEqual(rules.renewal_term(p, date(2028, 1, 5)), (date(2028, 1, 20), date(2029, 1, 20)))

    @override_settings(POC=True, MAIL_ONLY_TO=[])
    def test_the_test_site_refuses_without_its_email_gate(self):
        roster_book(self.path, [zoe()])
        with self.assertRaisesMessage(CommandError, "MAIL_ONLY_TO is empty"):
            self.run_import("--apply", "--allow-test-site")
        self.assertFalse(Person.objects.exists())

    @override_settings(POC=True, MAIL_ONLY_TO=["tester@example.org"])
    def test_the_test_site_loads_with_its_gate_and_the_flag(self):
        roster_book(self.path, [zoe()])
        with self.assertRaises(CommandError):
            self.run_import("--apply")
        self.run_import("--apply", "--allow-test-site")
        self.assertEqual(Person.objects.count(), 1)
