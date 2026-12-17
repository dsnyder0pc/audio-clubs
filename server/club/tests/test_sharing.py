"""Scanning cards, notes, My system, sharing with one member, phone numbers (D28, D31 to D35)."""
import json
from datetime import date, timedelta

from club import rules, wording
from club.models import AuditEntry, Met, Payment, Person, Role
from club.tests.base import HOME, Base


def my_people(client):
    """Who the signed-in member has starred on the Members tab: the finder rows that are theirs (D33)."""
    return [m["pid"] for m in client.get("/api/finder").json()["members"] if "id" in m]


class MetTests(Base):
    """Scanning another member's club card (DESIGN.md D28): an approved member sees what the Members
    tab would show them, keeps a private note, and learns nothing the tab wouldn't tell them."""
    def setUp(self):
        super().setUp()
        st = {p: rules.status(p) for p in Person.objects.all()}
        approved = ("current", "soon", "grace", "lifetime")
        self.friend = Person.objects.get(email="linda.park@example.com")
        self.candidate = next(p for p in st if not rules.welcomed(p) and st[p] == "current")  # joined, not yet welcomed (D19)
        self.lapsed = next(p for p, s in st.items() if s == "lapsed")
        self.assertIn(st[self.bob], approved)
        self.assertIn(st[self.friend], approved)
        self.sign_in_as(self.bob)

    def scan(self, code):
        return self.post("/api/met/scan", {"code": code})

    def test_scanning_a_member_shows_their_card_and_remembers_them(self):
        r = self.scan(self.friend.card_token).json()
        m = r["met"]
        self.assertEqual(m["name"], self.friend.name)
        self.assertFalse(r["again"])
        for never in ("addresses", "city", "email_address", "card_token", "home_lat", "status"):
            self.assertNotIn(never, m)
        self.assertNotIn(self.friend.card_token, json.dumps(r))
        # The card's QR code as the app draws it, lower case and all, finds them too.
        r = self.scan("AZAVClub card " + self.friend.card_token.lower()).json()
        self.assertTrue(r["again"])
        self.assertEqual(Met.objects.filter(owner=self.bob).count(), 1)
        self.assertTrue(AuditEntry.objects.filter(actor=self.bob, action="met-scan", subject=self.friend).exists())
        self.assertEqual(my_people(self.client), [self.friend.pk])

    def test_cards_that_arent_current_tell_nothing(self):
        self.assertEqual(self.scan(self.candidate.card_token).json(), {"new": True})
        self.assertEqual(self.scan(self.bob.card_token).json(), {"self": True})
        unknown = [self.scan(c).json() for c in (self.lapsed.card_token, "ZZZZ-ZZZZ", "", "x" * 5000)]
        self.assertTrue(all(u == {"unknown": True} for u in unknown), unknown)
        self.assertFalse(Met.objects.exists())
        self.friend.removed_on = date(2026, 12, 1)
        self.friend.save()
        self.assertEqual(self.scan(self.friend.card_token).json(), {"unknown": True})

    def test_only_approved_members_scan(self):
        self.client.post("/api/auth/signout")
        self.assertEqual(self.scan(self.friend.card_token).status_code, 401)
        for who in (self.candidate, self.lapsed):
            self.client.post("/api/auth/signout")
            self.sign_in_as(who)
            self.assertEqual(self.scan(self.friend.card_token).status_code, 403)
        self.assertEqual(self.client.get("/api/met/scan").status_code, 405)
        self.assertEqual(self.client.get("/api/met").status_code, 404, "the old list endpoint is gone")

    def test_notes_are_private_to_whoever_wrote_them(self):
        mid = self.scan(self.friend.card_token).json()["met"]["id"]
        r = self.post(f"/api/met/{mid}/note", {"note": "  Has a pair of Quads.\x00 "})
        self.assertEqual(r.json()["note"], "Has a pair of Quads.")
        self.assertEqual(self.post(f"/api/met/{mid}/note", {"note": "x" * 9000}).json()["note"], "x" * 2000)
        self.assertEqual(self.post(f"/api/met/{mid}/note", {"note": ["x"]}).status_code, 400)
        # Someone else can neither read nor change it, and the friend never learns of it.
        self.client.post("/api/auth/signout")
        self.sign_in_as(self.friend)
        self.assertEqual(self.post(f"/api/met/{mid}/note", {"note": "mine now"}).status_code, 404)
        self.assertEqual(self.post(f"/api/met/{mid}/forget").status_code, 404)
        self.assertEqual(my_people(self.client), [])
        self.assertNotIn("x" * 50, self.client.get("/api/me").content.decode())
        self.client.post("/api/auth/signout")
        self.sign_in_as(self.bob)
        self.assertEqual(self.post(f"/api/met/{mid}/forget").status_code, 200)
        self.assertFalse(Met.objects.exists())

    def test_someone_who_lapses_drops_off_the_list(self):
        self.scan(self.friend.card_token)
        Payment.objects.filter(person=self.friend).delete()
        self.friend.lifetime = False
        self.friend.term_end = date(2020, 1, 1)
        self.friend.household_of = None
        self.friend.save()
        self.assertNotIn(rules.status(self.friend), ("current", "soon", "grace", "lifetime"))
        self.assertEqual(my_people(self.client), [])
        self.assertEqual(Met.objects.count(), 1, "kept, in case they renew")

    def test_guessing_card_codes_is_cut_off(self):
        for i in range(12):
            self.assertEqual(self.scan(f"ZZZZ-ZZ{i:02d}").status_code, 200)
        self.assertEqual(self.scan(self.friend.card_token).status_code, 429)

    def test_erasing_a_duplicate_takes_notes_about_them(self):
        self.scan(self.friend.card_token)
        officer = Person.objects.get(email="hal.simmons@example.com")
        Role.objects.create(person=officer, role="secretary", start=date(2026, 1, 1))
        self.client.post("/api/auth/signout")
        self.sign_in_as(officer)
        self.assertEqual(self.post(f"/api/sc/person/{self.friend.pk}/remove", {"reason": "duplicate"}).status_code, 200)
        self.assertFalse(Met.objects.exists())



class SystemNoteTests(Base):
    """D31: "My system" on Profile, and the "usually busy" line, are shown to welcomed members
    with the writer's name, so they're checked first. A refused one keeps the saved text and
    says why, and the rest of the profile still saves. The bad words in these tests are built
    from pieces so this public file doesn't spell them out."""

    def setUp(self):
        super().setUp()
        self.linda = Person.objects.get(email="linda.park@example.com")
        self.sign_in_as(self.linda)

    def save(self, **kw):
        return self.post("/api/profile", {"name": "Linda Park", "email": "linda.park@example.com", **kw})

    def test_the_checks(self):
        ok = ["McIntosh MC275 into Klipsch RP-8000F horns, and a Thorens TD-124 I restored.",
              "Bass, class, assess, cocktails, Dickens, Hancock, Scunthorpe, spices and a raccoon.",
              "Magna cum laude in 1975 1982. Model 350 2000. A Pass XA30.8 and 2A3 SET amps.",
              "Sunday mornings", ""]
        for text in ok:
            self.assertIsNone(wording.problem(text), text)
        contact = ["Call 602-555-0123", "(602) 555 0123", "555.0123", "+1 602 555 0123", "6025550123",
                   "me@example.com", "me (at) example.com"]
        for text in contact:
            self.assertEqual(wording.problem(text), wording.CONTACT, text)
        for text in ["see https://example.com", "www.example.com", "example.com has deals"]:
            self.assertEqual(wording.problem(text), wording.LINKS, text)
        bad = "sh" + "it"
        for text in [bad, bad.upper(), "This is " + bad + "!", "SH" + "1T", "sh" + "iiit"]:
            self.assertEqual(wording.problem(text), wording.PROFANITY, text)
        self.assertEqual(wording.tidy("a\u200b\x07b\r\n\n\n\nc  ", 280), "ab\n\nc")
        self.assertEqual(len(wording.tidy("x" * 500, 280)), 280)

    def test_my_system_holds_500_characters(self):
        self.assertEqual(self.save(system_note="x" * 600).json()["problems"], {})
        self.assertEqual(len(Person.objects.get(pk=self.linda.pk).system_note), 500)

    def test_a_refused_note_keeps_the_old_one_and_the_rest_still_saves(self):
        self.assertEqual(self.save(system_note="Tubes and vinyl").json()["problems"], {})
        r = self.save(system_note="Tubes and " + "sh" + "it", interests=["Headphones"])
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["problems"], {"system_note": wording.PROFANITY})
        p = Person.objects.get(pk=self.linda.pk)
        self.assertEqual(p.system_note, "Tubes and vinyl")
        self.assertEqual(p.interests, ["Headphones"], "the rest of the profile still saves")
        self.assertEqual(self.save(system_note="  Tubes\n\n\n\nand horns \x00").json()["problems"], {})
        self.assertEqual(Person.objects.get(pk=self.linda.pk).system_note, "Tubes\n\nand horns")
        self.assertEqual(self.save(system_note="").json()["problems"], {})
        self.assertEqual(Person.objects.get(pk=self.linda.pk).system_note, "", "a member can clear it")

    def test_there_is_no_busy_line_any_more(self):
        # D34: "Usually busy" is gone, so nothing written there is stored or shown.
        r = self.save(sharing={"avail": True, "busy": "call 602-555-0123"}).json()
        self.assertEqual(r["problems"], {})
        self.assertNotIn("busy", Person.objects.get(pk=self.linda.pk).sharing)

    def test_welcomed_members_and_the_sc_see_it_new_members_dont(self):
        self.save(system_note="Tubes and vinyl")
        self.client.cookies.clear()
        self.sign_in_as(self.bob)
        cards = {m["name"]: m for m in self.client.get("/api/finder").json()["members"]}
        self.assertEqual(cards["Linda Park"]["system"], "Tubes and vinyl")
        tom = Person.objects.get(email="tom.reyes@example.com")
        self.assertFalse(rules.welcomed(tom))
        self.client.cookies.clear()
        self.sign_in_as(tom)
        r = self.client.get("/api/finder")
        self.assertEqual(r.status_code, 403)
        self.assertNotIn("Tubes", r.content.decode())
        self.client.cookies.clear()
        officer = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=self.bob, role="president")
        self.sign_in_as(self.bob)
        self.assertEqual(self.client.get(f"/api/sc/person/{officer.pk}").json()["person"]["system_note"], "Tubes and vinyl")



class MemberPanelNoteTests(Base):
    """D32: a member keeps a private note on anyone the Members tab shows them, scanned or not.
    The Members tab carries only their own notes. A note on someone never scanned goes when it's
    cleared, and scanning them later makes it a real meeting."""

    def setUp(self):
        super().setUp()
        self.linda = Person.objects.get(email="linda.park@example.com")
        self.tom = Person.objects.get(email="tom.reyes@example.com")
        self.sign_in_as(self.bob)

    def note(self, p, text):
        return self.post(f"/api/met/person/{p.pk}/note", {"note": text})

    def test_a_note_on_someone_never_scanned(self):
        r = self.note(self.linda, "  Ask about her Rega  ").json()["met"]
        self.assertEqual((r["note"], r["scanned"], r["name"], r["pid"]), ("Ask about her Rega", False, "Linda Park", self.linda.pk))
        card = {m["pid"]: m for m in self.client.get("/api/finder").json()["members"]}[self.linda.pk]
        self.assertEqual(card["note"], "Ask about her Rega")
        self.assertIn(self.linda.pk, my_people(self.client))
        self.note(self.linda, "Ask about her Rega P8")
        self.assertEqual(Met.objects.get(owner=self.bob, person=self.linda).note, "Ask about her Rega P8")
        self.assertEqual(self.note(self.linda, "").json()["met"], None)
        self.assertFalse(Met.objects.filter(owner=self.bob, person=self.linda).exists(), "cleared and never met: off the list")
        self.assertEqual(self.note(self.linda, "").json()["met"], None, "clearing nothing is fine")

    def test_only_my_own_notes_come_with_the_members_tab(self):
        self.note(self.linda, "Bob's private thought")
        self.client.cookies.clear()
        walt = Person.objects.get(email="walt.brenner@example.com")
        self.sign_in_as(walt)
        r = self.client.get("/api/finder")
        self.assertNotIn("private thought", r.content.decode())

    def test_scanning_after_a_note_makes_it_a_meeting(self):
        self.note(self.linda, "Ask about her Rega")
        r = self.post("/api/met/scan", {"code": self.linda.card_token}).json()
        self.assertFalse(r["again"], "a note isn't a meeting")
        self.assertTrue(r["met"]["scanned"])
        self.assertEqual(r["met"]["note"], "Ask about her Rega")
        self.note(self.linda, "")
        self.assertTrue(Met.objects.filter(owner=self.bob, person=self.linda).exists(), "met in person: stays on the list")

    def test_only_members_the_members_tab_shows(self):
        self.assertFalse(rules.welcomed(self.tom))
        self.assertEqual(self.note(self.tom, "x").status_code, 404, "not welcomed yet: no name, no note")
        self.assertEqual(self.note(self.bob, "x").status_code, 404, "not about yourself")
        self.assertEqual(self.post("/api/met/person/999999/note", {"note": "x"}).status_code, 404)
        self.assertEqual(self.post(f"/api/met/person/{self.linda.pk}/note", {"note": ["x"]}).status_code, 400)
        self.client.cookies.clear()
        self.sign_in_as(self.tom)
        self.assertEqual(self.note(self.linda, "x").status_code, 403, "a member not yet welcomed can't keep notes")
        self.assertFalse(Met.objects.filter(person=self.linda).exists())



class ShareWithOneMemberTests(Base):
    """D33: a member lets one member see their email or phone when they don't share it with the whole
    club. It puts that member on their list (D32), stays when club-wide sharing changes, goes when
    they're taken off the list, and the other member is told it was shared with them personally.
    D34: "can get texts", and days and times shared by picking them."""

    def setUp(self):
        super().setUp()
        self.linda = Person.objects.get(email="linda.park@example.com")
        self.walt = Person.objects.get(email="walt.brenner@example.com")
        self.sign_in_as(self.bob)  # Bob has a phone number and shares nothing with the club

    def as_(self, p):
        self.client.cookies.clear()
        self.sign_in_as(p)

    def share(self, p, **kw):
        return self.post(f"/api/met/person/{p.pk}/share", kw)

    def card_of(self, p, viewer):
        self.as_(viewer)
        return {m["pid"]: m for m in self.client.get("/api/finder").json()["members"]}.get(p.pk)

    def test_sharing_with_one_member(self):
        r = self.share(self.linda, phone=True).json()["met"]
        self.assertEqual((r["give_phone"], r["give_email"], r["scanned"]), (True, False, False))
        self.assertEqual(my_people(self.client), [self.linda.pk], "on Bob's list")
        self.assertTrue(AuditEntry.objects.filter(actor=self.bob, action="met-share", subject=self.linda, detail="phone on").exists())
        bob = self.card_of(self.bob, self.linda)
        self.assertEqual((bob["phone"], bob["personal"], bob["texts"]), ("623-555-0182", ["phone"], False))
        self.assertNotIn("email", bob)
        self.assertNotIn("phone", self.card_of(self.bob, self.walt), "nobody else sees it")
        # Once Bob says his phone gets texts, Linda may text him.
        self.as_(self.bob)
        self.post("/api/profile", {"texts": True})
        self.assertTrue(self.card_of(self.bob, self.linda)["texts"])

    def test_it_stays_when_club_wide_sharing_changes(self):
        self.share(self.linda, phone=True)
        self.post("/api/profile", {"sharing": {"phone": True}})
        bob = self.card_of(self.bob, self.linda)
        self.assertEqual(bob["phone"], "623-555-0182")
        self.assertNotIn("personal", bob, "shared with everyone, so not personally")
        self.assertIn("phone", self.card_of(self.bob, self.walt))
        self.as_(self.bob)
        self.post("/api/profile", {"sharing": {"phone": False}})
        self.assertEqual(self.card_of(self.bob, self.linda)["personal"], ["phone"], "Linda keeps it")
        self.assertNotIn("phone", self.card_of(self.bob, self.walt))

    def test_turning_it_off_and_taking_them_off_the_list(self):
        self.share(self.linda, phone=True, email=True)
        self.assertEqual(self.card_of(self.bob, self.linda)["personal"], ["email", "phone"])
        self.as_(self.bob)
        self.assertEqual(self.share(self.linda, phone=False).json()["met"]["give_email"], True)
        self.assertEqual(self.share(self.linda, email=False).json()["met"], None, "nothing left: off the list")
        self.assertFalse(Met.objects.filter(owner=self.bob).exists())
        # With a note, the row stays when sharing stops; clearing the note on a row that shares keeps it too.
        self.post(f"/api/met/person/{self.linda.pk}/note", {"note": "Rega"})
        self.share(self.linda, email=True)
        self.post(f"/api/met/person/{self.linda.pk}/note", {"note": ""})
        m = Met.objects.get(owner=self.bob, person=self.linda)
        self.post(f"/api/met/{m.pk}/forget")
        self.assertNotIn("email", self.card_of(self.bob, self.linda), "taken off the list: no longer shared")

    def test_it_waits_out_a_lapse_and_goes_with_an_erased_record(self):
        self.share(self.linda, phone=True)
        bob = Person.objects.get(pk=self.bob.pk)
        end = bob.term_end
        bob.term_end = rules.today() - timedelta(days=200)
        bob.save()
        self.assertIsNone(self.card_of(self.bob, self.linda), "a lapsed member isn't listed")
        bob.term_end = end
        bob.save()
        self.assertEqual(self.card_of(self.bob, self.linda)["personal"], ["phone"], "renewed: it's back")
        Role.objects.create(person=self.walt, role="admin")
        self.as_(self.walt)
        self.post(f"/api/sc/person/{self.linda.pk}/remove", {"reason": "duplicate"})
        self.assertFalse(Met.objects.filter(person=self.linda).exists())

    def test_only_welcomed_members_and_only_on_or_off(self):
        tom = Person.objects.get(email="tom.reyes@example.com")
        self.assertEqual(self.share(tom, phone=True).status_code, 404, "not welcomed: no name, nothing to share with")
        self.assertEqual(self.share(self.bob, phone=True).status_code, 404, "not with yourself")
        self.assertEqual(self.share(self.linda, phone="yes").status_code, 400)
        self.assertEqual(self.share(self.linda).status_code, 400)
        self.assertEqual(self.share(self.linda, phone=False).json()["met"], None, "turning off nothing is fine")
        self.as_(tom)
        self.assertEqual(self.share(self.linda, phone=True).status_code, 403)
        self.assertFalse(Met.objects.exists())

    def test_texts_needs_a_phone_and_only_the_site_admin_sets_it_for_someone(self):
        self.as_(self.linda)  # no phone number
        self.post("/api/profile", {"texts": True})
        self.assertFalse(Person.objects.get(pk=self.linda.pk).texts)
        Role.objects.create(person=self.linda, role="president")
        self.assertEqual(self.post(f"/api/sc/person/{self.bob.pk}/edit", {"texts": True}).status_code, 403)
        Role.objects.create(person=self.walt, role="admin")
        self.as_(self.walt)
        self.assertEqual(self.post(f"/api/sc/person/{self.bob.pk}/edit", {"texts": True}).status_code, 200)
        self.assertTrue(Person.objects.get(pk=self.bob.pk).texts)
        self.assertTrue(AuditEntry.objects.filter(action="member-edit", subject=self.bob, detail__contains="texts").exists())
        self.assertEqual(self.post(f"/api/sc/person/{self.linda.pk}/edit", {"texts": True}).status_code, 400, "no phone")
        self.post(f"/api/sc/person/{self.bob.pk}/edit", {"phone": ""})
        self.assertFalse(Person.objects.get(pk=self.bob.pk).texts, "no number, nothing to text")

    def test_days_and_times_are_shared_by_picking_them(self):
        self.post("/api/profile", {"sharing": {"days": ["Weekends"], "times": ["Evenings"]}})
        self.assertEqual(self.card_of(self.bob, self.linda)["avail"], "Weekends, evenings")

    def test_the_migration_clears_days_picked_with_the_switch_off(self):
        import importlib
        from django.apps import apps
        tidy = importlib.import_module("club.migrations.0024_sharing_one_member_texts").tidy_sharing
        Person.objects.filter(pk=self.bob.pk).update(sharing={"avail": False, "days": ["Weekends"], "busy": "x", "phone": True})
        Person.objects.filter(pk=self.linda.pk).update(sharing={"avail": True, "days": ["Weekends"], "times": [], "busy": "y"})
        tidy(apps, None)
        self.assertEqual(Person.objects.get(pk=self.bob.pk).sharing, {"email": False, "phone": True, "days": [], "times": []})
        self.assertEqual(Person.objects.get(pk=self.linda.pk).sharing, {"email": False, "phone": False, "days": ["Weekends"], "times": []})



class PhoneNumberTests(Base):
    """Every phone number is written 602-555-0123 (owner, 2026-12-16), however it was typed, and
    only US numbers with an area code are taken, since calling abroad can be expensive."""

    def setUp(self):
        super().setUp()
        self.sign_in_as(self.bob)

    def test_full_width_digits_and_what_the_message_says(self):
        from club import phones
        self.assertEqual(phones.tidy("\uff16\uff10\uff12-\uff15\uff15\uff15-\uff10\uff11\uff12\uff13"), "602-555-0123")
        self.assertIsNone(phones.tidy("602-555-0123 x12"))
        self.assertIn("extension", phones.PROBLEM)

    def test_the_forms_members_typed(self):
        from club.phones import tidy
        for typed, want in [("16025550147", "602-555-0147"), ("(480) 555-0168", "480-555-0168"),
                            ("623-555-0135", "623-555-0135"), ("602.555.0123", "602-555-0123"),
                            ("+1 602 555 0123", "602-555-0123"), ("\u202d602-555-0101\u202c", "602-555-0101"),
                            ("", ""), ("  ", "")]:
            self.assertEqual(tidy(typed), want, typed)
        for bad in ["+44 20 7946 0958", "+33 1 23 45 67 89", "555-0123", "602-555-0123 x12", "602555012345", "call me"]:
            self.assertIsNone(tidy(bad), bad)

    def test_profile_tidies_and_refuses(self):
        self.assertEqual(self.post("/api/profile", {"phone": "16025550147"}).json()["person"]["phone"], "602-555-0147")
        r = self.post("/api/profile", {"phone": "+44 20 7946 0958", "interests": ["Headphones"]})
        self.assertEqual((r.status_code, r.json().get("field")), (400, "phone"))
        self.assertEqual(Person.objects.get(pk=self.bob.pk).phone, "602-555-0147", "a refused number changes nothing")

    def test_join_household_and_the_sc_app_refuse_too(self):
        r = self.post("/api/join", {"addresses": HOME, "name": "Hal Abroad", "email": "hal@example.org", "phone": "+44 20 7946 0958"})
        self.assertEqual((r.status_code, r.json().get("field")), (400, "phone"))
        r = self.post("/api/household/add", {"name": "Pat Hennessey", "email": "pat.h@example.org", "phone": "555-0123"})
        self.assertEqual((r.status_code, r.json().get("field")), (400, "phone"))
        self.assertEqual(self.post("/api/household/add", {"name": "Pat Hennessey", "email": "pat.h@example.org",
                                                          "phone": "(623) 555-0111"}).status_code, 200)
        self.assertEqual(Person.objects.get(email="pat.h@example.org").phone, "623-555-0111")
        walt = Person.objects.get(email="walt.brenner@example.com")
        Role.objects.create(person=walt, role="admin")
        self.client.cookies.clear()
        self.sign_in_as(walt)
        self.assertEqual(self.post(f"/api/sc/person/{self.bob.pk}/edit", {"phone": "+44 20 7946 0958"}).status_code, 400)
        self.assertEqual(self.post(f"/api/sc/person/{self.bob.pk}/edit", {"phone": "6025550199"}).json()["person"]["phone"], "602-555-0199")

    def test_the_migration_tidies_numbers_and_the_sheets_copy(self):
        import importlib
        from django.apps import apps
        one_way = importlib.import_module("club.migrations.0025_phone_numbers_one_way").one_way
        Person.objects.filter(pk=self.bob.pk).update(phone="(623) 555-0182", sheet_row={"phone": "(623) 555-0182", "name": "x"})
        walt = Person.objects.get(email="walt.brenner@example.com")
        Person.objects.filter(pk=walt.pk).update(phone="+44 20 7946 0958")
        one_way(apps, None)
        bob = Person.objects.get(pk=self.bob.pk)
        self.assertEqual((bob.phone, bob.sheet_row["phone"], bob.sheet_row["name"]), ("623-555-0182", "623-555-0182", "x"))
        self.assertEqual(Person.objects.get(pk=walt.pk).phone, "+44 20 7946 0958", "not a US number: kept as it was")
