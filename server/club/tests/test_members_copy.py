"""Copying the real members from the test site to production (D15)."""
import io
import json
import os
import pathlib
import stat
import tempfile
from datetime import date, datetime
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from PIL import Image

from club import members_copy, portraits, rules
from club.models import AuditEntry, CheckIn, Met, OutboxEmail, Payment, Person, Role

from .test_roster_import import roster_book, zoe

def picture():
    out = io.BytesIO()
    Image.new("RGB", (600, 600), (120, 80, 40)).save(out, format="JPEG")
    return SimpleUploadedFile("p.jpg", out.getvalue(), content_type="image/jpeg")


AZ = {"line1": "9 Sample Rd", "line2": "", "city": "Sun City West", "state": "AZ", "zip": "85375", "season": ""}


@override_settings(MAIL_BACKEND="outbox", PAYPAL_MODE="pretend", POC=False, GEOCODER="off", MAIL_ONLY_TO=["t@example.org"])
class MembersCopyTests(TestCase):
    """One database plays both sites: export, empty it, import."""

    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), "roster.xlsx")
        roster_book(self.path, [zoe(), zoe(first="Al", amount=None),
                                zoe(first="Gone", last="Member", email="gone@example.com")])
        call_command("import_roster", self.path, "--apply", stdout=io.StringIO())
        self.zoe = Person.objects.get(email="zoe.quill@example.com")
        self.al = self.zoe.household.get()

    def export(self, *args):
        out, err = io.StringIO(), io.StringIO()
        call_command("export_members", *args, stdout=out, stderr=err)
        return (json.loads(out.getvalue()) if out.getvalue() else None), err.getvalue()

    def load(self, data, *args):
        out = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(data if isinstance(data, str) else json.dumps(data))):
            call_command("import_members", "-", *args, stdout=out)
        return out.getvalue()

    def empty(self):
        """The new production site: no one in it."""
        for m in (AuditEntry, CheckIn, Met, Payment, Role, Person):
            m.objects.all().delete()

    def household(self, **kw):
        # Everyone's sample address is at example.com, so a mark says this one is real.
        return Person.objects.create(**{"name": "Kim Quill", "email": "kim@example.com", "household_of": self.zoe,
                                        "member_since": 2026, "test_account": False, **kw})

    def test_details_and_choices_move_and_nothing_from_testing_does(self):
        self.zoe.nickname, self.zoe.phone, self.zoe.texts = "Zo", "602-555-0199", True
        self.zoe.addresses, self.zoe.interests = [AZ], ["Vinyl"]
        self.zoe.system_note, self.zoe.sharing = "Klipsch La Scala", {"email": True, "days": ["Mon"]}
        self.zoe.home_lat, self.zoe.home_lon, self.zoe.home_key, self.zoe.home_manual = 33.6, -112.3, "k", True
        self.zoe.auto_renew, self.zoe.lifetime = True, True
        self.zoe.save()
        kim = self.household()
        Role.objects.create(person=self.zoe, role="president")
        CheckIn.objects.create(person=self.zoe, kind="member")
        Met.objects.create(owner=self.zoe, person=kim, note="private")
        before = {f: getattr(self.zoe, f) for f in members_copy.FIELDS}
        card, handle = self.zoe.card_token, bytes(self.zoe.user_handle)
        data, report = self.export()
        self.assertNotIn("private", json.dumps(data))
        self.assertEqual(data["shares"], [], "a note or a scan alone shares nothing")
        self.assertIn("Lifetime or Industry here. Check each still is after import_roster: 1", report)
        self.empty()
        self.load(data, "--apply")
        z = Person.objects.get(email="zoe.quill@example.com")
        self.assertEqual({f: getattr(z, f) for f in members_copy.FIELDS}, before)
        self.assertEqual((z.term_start, z.term_end, z.member_since, z.approved_on, z.portrait), (None, None, None, None, ""))
        self.assertFalse(z.lifetime or z.industry or z.auto_renew or z.awaiting_welcome)
        self.assertNotEqual(z.card_token, card)
        self.assertNotEqual(bytes(z.user_handle), handle)
        self.assertEqual({h.name for h in z.household.all()}, {"Al Quill", "Kim Quill"})
        self.assertEqual(z.household.get(name="Kim Quill").member_since, 2026)
        self.assertIsNone(z.household.get(name="Al Quill").email, "still uses the leader's address")
        for m in (Role, CheckIn, Met, Payment):
            self.assertFalse(m.objects.exists(), m.__name__)
        self.assertFalse(OutboxEmail.objects.exists(), "nobody is emailed")

    def test_then_the_workbook_brings_the_dues_and_keeps_what_members_changed(self):
        self.zoe.phone = "602-555-0199"
        self.zoe.email = "zoe.new@example.com"
        self.zoe.save()
        self.household()
        data, _ = self.export()
        self.empty()
        self.load(data, "--apply")
        out = io.StringIO()
        call_command("import_roster", self.path, "--apply", stdout=out)
        self.assertIn("Added: 0", out.getvalue())
        z = Person.objects.get(email="zoe.new@example.com")
        self.assertEqual((z.phone, z.term_end, z.approved_on), ("602-555-0199", date(2026, 12, 31), date(2026, 1, 1)))
        self.assertEqual(z.payments.count(), 1)
        with mock.patch("club.rules.today", return_value=date(2026, 6, 1)):
            self.assertTrue(rules.named(z.household.get(name="Kim Quill")), "the household has the leader's membership")

    def test_a_shared_address_member_renamed_in_the_app_is_not_added_twice(self):
        self.al.name = "Alan Quill"
        self.al.save()
        call_command("import_roster", self.path, "--apply", stdout=io.StringIO())
        self.assertEqual([h.name for h in self.zoe.household.all()], ["Alan Quill"])

    def test_test_accounts_stay_and_unsorted_records_stop_it(self):
        t = Person.objects.create(name="App Joiner", email="joiner@example.org", test_account=True)
        Person.objects.create(name="Joiner Kid", email="kid@example.org", household_of=t)
        data, report = self.export()
        self.assertEqual(data["count"], 3)
        self.assertNotIn("Joiner", json.dumps(data))
        self.assertIn("Test accounts left behind: 2", report)
        Person.objects.create(name="Not Sorted", email="who@example.org")
        with self.assertRaisesMessage(CommandError, "aren't sorted"):
            self.export()

    def test_a_real_member_of_a_test_household_stops_it(self):
        t = Person.objects.create(name="App Joiner", email="joiner@example.org", test_account=True)
        Person.objects.create(name="Real Kid", email="kid@example.org", household_of=t, test_account=False)
        with self.assertRaisesMessage(CommandError, "leader who isn't moving"):
            self.export()

    def test_people_off_the_roster_stay_and_are_reported(self):
        Person.objects.filter(email="gone@example.com").update(removed_on=date(2026, 12, 1), removed_reason="moved")
        # An erased test record has no address left to sort it by, and must not block the move.
        Person.objects.create(name="Removed record", removed_on=date(2026, 12, 1), removed_reason="duplicate")
        data, report = self.export("--names")
        self.assertEqual(data["count"], 2)
        self.assertIn("Off the roster here", report)
        self.assertIn("  Gone Member", report)

    def test_check_writes_nothing_and_shows_no_details(self):
        n = AuditEntry.objects.count()
        data, report = self.export("--check")
        self.assertIsNone(data)
        self.assertIn("Would copy: 3", report)
        self.assertNotIn("Quill", report)
        self.assertNotIn("@", report)
        self.assertEqual(AuditEntry.objects.count(), n)

    def test_the_file_is_private_and_never_overwritten(self):
        path = os.path.join(tempfile.mkdtemp(), "m.json")
        data, _ = self.export("--out", path)
        self.assertIsNone(data, "nothing on the screen")
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        with self.assertRaisesMessage(CommandError, "already there"):
            self.export("--out", path)

    def test_a_dry_run_saves_nothing_and_a_second_run_changes_nothing(self):
        data, _ = self.export()
        self.empty()
        self.assertIn("Would add: 3", self.load(data))
        self.assertFalse(Person.objects.exists())
        self.assertFalse(AuditEntry.objects.exists())
        self.load(data, "--apply")
        Person.objects.filter(email="zoe.quill@example.com").update(nickname="Changed here")
        out = self.load(data, "--apply")
        self.assertIn("Added: 0", out)
        self.assertIn("left as they are: 3", out)
        self.assertEqual(Person.objects.count(), 3)
        self.assertEqual(Person.objects.get(email="zoe.quill@example.com").nickname, "Changed here")
        self.assertIsNone(AuditEntry.verify_chain()[1])

    def test_one_bad_record_saves_none_and_shows_no_details(self):
        data, _ = self.export()
        self.empty()
        data["people"][-1]["phone"] = "9" * 60
        with self.assertRaises(CommandError) as e:
            self.load(data, "--apply")
        self.assertIn("Check: phone. Nothing was saved.", str(e.exception))
        self.assertFalse(Person.objects.exists())

    def test_damaged_or_foreign_files_are_refused(self):
        data, _ = self.export()
        self.empty()
        whole = json.dumps(data)
        for bad in ("", whole[:-40], "[]", json.dumps({**data, "version": 99}),
                    json.dumps({**data, "people": data["people"][:-1]}),
                    json.dumps({**data, "people": [{**p, "lifetime": True} for p in data["people"]]}),
                    json.dumps({**data, "people": [{**p, "leader": 2} for p in data["people"]]}),
                    json.dumps({**data, "people": [data["people"][0]] * data["count"]}),
                    json.dumps({**data, "people": [{**p, "portrait": "bm90IGEgcGljdHVyZQ=="} for p in data["people"]]}),
                    *(json.dumps({**data, "shares": bad}) for bad in (
                        None, [{"from": 0, "to": 9, "email": True, "phone": False}],
                        [{"from": 0, "to": 0, "email": True, "phone": False}],
                        [{"from": 0, "to": 1, "email": "yes", "phone": False}],
                        [{"from": 0, "to": 1, "email": True, "phone": False, "note": "x"}]))):
            with self.assertRaises(CommandError):
                self.load(bad, "--apply")
        self.assertFalse(Person.objects.exists())

    def test_approved_portraits_move_with_a_new_name(self):
        with tempfile.TemporaryDirectory() as media, self.settings(MEDIA_ROOT=pathlib.Path(media)):
            portraits.store(self.zoe, picture())
            old = self.zoe.portrait
            data, report = self.export()
            self.assertIn("With a portrait, which moves with them: 1", report)
            self.assertNotIn(old, json.dumps(data))
            self.empty()
            portraits.discard(old)
            self.load(data)
            self.assertEqual(list(portraits.folder().iterdir()), [], "a dry run writes no file")
            self.assertIn("With a portrait: 1", self.load(data, "--apply"))
            z = Person.objects.get(email="zoe.quill@example.com")
            self.assertNotIn(z.portrait, ("", old))
            for size in portraits.SIZES:
                self.assertIsNotNone(portraits.path(z.portrait, size))
            self.assertEqual(Person.objects.exclude(portrait="").count(), 1, "nobody else gets one")

    def test_a_failed_import_leaves_no_pictures_behind(self):
        with tempfile.TemporaryDirectory() as media, self.settings(MEDIA_ROOT=pathlib.Path(media)):
            portraits.store(self.zoe, picture())
            data, _ = self.export()
            portraits.discard(self.zoe.portrait)
            self.empty()
            data["people"][-1]["phone"] = "9" * 60
            with self.assertRaises(CommandError):
                self.load(data, "--apply")
            self.assertEqual(list(portraits.folder().iterdir()), [])

    def test_a_missing_portrait_file_stops_the_export(self):
        with tempfile.TemporaryDirectory() as media, self.settings(MEDIA_ROOT=pathlib.Path(media)):
            Person.objects.filter(pk=self.zoe.pk).update(portrait="A" * 24)
            with self.assertRaisesMessage(CommandError, "Zoë Quill's portrait"):
                self.export("--check")

    def test_sharing_with_one_member_moves_only_between_people_who_move(self):
        kim = self.household()
        gone = Person.objects.get(email="gone@example.com")
        test = Person.objects.create(name="App Joiner", email="joiner@example.org", test_account=True)
        Met.objects.create(owner=self.zoe, person=kim, share_email=True, note="private")
        Met.objects.create(owner=kim, person=gone, share_phone=True)
        Met.objects.create(owner=self.zoe, person=test, share_email=True)
        Met.objects.create(owner=test, person=self.zoe, share_phone=True)
        gone.removed_on, gone.removed_reason = date(2026, 12, 1), "moved"
        gone.save()
        data, report = self.export()
        self.assertIn("between people who move: 1 (left behind, with a test account or someone off the roster: 3)", report)
        self.assertNotIn("private", json.dumps(data))
        self.empty()
        self.assertIn("one member: 1", self.load(data, "--apply"))
        m = Met.objects.get()
        self.assertEqual((m.owner.name, m.person.name, m.share_email, m.share_phone, m.note, m.scanned),
                         ("Zoë Quill", "Kim Quill", True, False, "", False))
        # She changes her mind on production: running the copy again must not share it again.
        m.delete()
        self.load(data, "--apply")
        self.assertFalse(Met.objects.exists())

    def ask(self, answers, *args):
        tty = io.StringIO(answers)
        tty.isatty = lambda: True
        with mock.patch("sys.stdin", tty):
            return self.export(*args)

    def test_it_asks_when_it_cannot_tell(self):
        a = Person.objects.create(name="Ann Real", email="ann@member.example")
        Person.objects.create(name="Ann Home", email="home@member.example", household_of=a)  # follows Ann
        b = Person.objects.create(name="Bo Tester", email="bo@member.example")
        data, report = self.ask("r\nwhat\nt\n")
        self.assertEqual({p["name"] for p in data["people"]}, {"Zoë Quill", "Al Quill", "Gone Member", "Ann Real", "Ann Home"})
        self.assertNotIn("Can't tell whether this is a real member: Ann Home", report)
        self.assertEqual(report.count("Can't tell whether this is a real member: Bo Tester"), 2, "asked again after nonsense")
        b.refresh_from_db()
        self.assertIs(b.test_account, True)
        self.assertNotIn("Can't tell", self.ask("")[1], "answers are remembered")

    def test_stopping_the_questions_copies_nothing(self):
        Person.objects.create(name="Bo Tester", email="bo@member.example")
        for answers in ("s\n", ""):
            with self.assertRaisesMessage(CommandError, "Nothing was copied"):
                self.ask(answers)

    @override_settings(POC=True)
    def test_never_into_the_test_site(self):
        with self.assertRaisesMessage(CommandError, "never to it"):
            self.load("{}", "--apply")
