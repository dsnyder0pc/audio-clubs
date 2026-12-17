"""Member portraits (D27)."""
import io
from datetime import date
from pathlib import Path

from django.test import override_settings

from club import rules
from club.models import AuditEntry, CheckIn, Person, Role
from club.tests.base import Base


class PortraitTests(Base):
    """Member portraits (DESIGN.md D27): a face counts as a name. Officers add the drawing the member
    approved; it is shown to exactly the people who may see the name, and its file never leaves
    the server any other way."""
    def setUp(self):
        super().setUp()
        import tempfile
        self.media = tempfile.mkdtemp()
        self.enterContext(override_settings(MEDIA_ROOT=Path(self.media)))
        self.officer = Person.objects.get(email="hal.simmons@example.com")  # the Secretary makes the portraits
        Role.objects.create(person=self.officer, role="treasurer", start=date(2026, 1, 1))
        Role.objects.create(person=self.officer, role="secretary", start=date(2026, 1, 1))
        self.friend = Person.objects.get(email="linda.park@example.com")
        st = {p: rules.status(p) for p in Person.objects.all()}
        self.candidate = next(p for p in st if not rules.welcomed(p) and st[p] == "current")  # joined, not yet welcomed (D19)
        self.lapsed = next(p for p, s in st.items() if s == "lapsed")
        self.assertIn(st[self.bob], ("current", "soon", "grace", "lifetime"))
        self.assertIn(st[self.friend], ("current", "soon", "grace", "lifetime"))

    def tearDown(self):
        import shutil
        shutil.rmtree(self.media, ignore_errors=True)

    @staticmethod
    def picture(size=(600, 800), fmt="JPEG", gps=True):
        from PIL import Image
        img = Image.new("RGB", size, (120, 90, 60))
        out = io.BytesIO()
        kw = {}
        if gps and fmt == "JPEG":
            exif = Image.Exif()
            exif[0x010F] = "PhoneMaker"  # camera make
            exif[0x8825] = {1: "N", 2: (33.0, 36.0, 0.0)}  # where the photo was taken
            kw["exif"] = exif.tobytes()
        img.save(out, format=fmt, **kw)
        out.seek(0)
        out.name = f"selfie.{fmt.lower()}"
        return out

    def upload(self, person, f=None):
        return self.client.post(f"/api/sc/person/{person.pk}/portrait", {"file": f or self.picture()})

    def add_for_bob(self):
        self.sign_in_as(self.officer)
        r = self.upload(self.bob)
        self.assertEqual(r.status_code, 200, r.content)
        self.client.post("/api/auth/signout")
        return Person.objects.get(pk=self.bob.pk).portrait

    def get(self, token, size="s"):
        return self.client.get(f"/api/portrait/{token}/{size}")

    def test_officer_adds_it_cleaned_and_sized(self):
        from PIL import Image
        token = self.add_for_bob()
        self.assertTrue(token)
        folder = Path(self.media) / "portraits"
        files = sorted(f.name for f in folder.iterdir())
        self.assertEqual(files, sorted([f"{token}.jpg", f"{token}-s.webp", f"{token}-l.webp"]))
        for name, px in [(f"{token}-s.webp", 256), (f"{token}-l.webp", 1024), (f"{token}.jpg", 600)]:
            with Image.open(folder / name) as im:
                self.assertEqual(im.size, (px, px), name)  # square, cropped from the 600x800 selfie
                self.assertFalse(im.getexif(), f"{name} kept the photo's hidden details")
        self.assertEqual((folder / f"{token}.jpg").stat().st_mode & 0o777, 0o600)
        e = AuditEntry.objects.filter(action="member-edit", subject=self.bob).latest("id")
        self.assertEqual(e.detail, "picture added")

    def test_shown_only_to_those_who_see_the_name(self):
        token = self.add_for_bob()
        self.assertEqual(self.get(token).status_code, 401)  # the public
        self.sign_in_as(self.bob)  # their own
        r = self.get(token)
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "image/webp"))
        self.assertIn("private", r["Cache-Control"])
        self.assertEqual(self.client.get("/api/me").json()["person"]["portrait"], token)
        self.sign_in_as(self.friend)  # an approved member: in the finder, and the picture
        self.assertEqual(self.get(token, "l").status_code, 200)
        listed = {m["name"]: m["portrait"] for m in self.client.get("/api/finder").json()["members"]}
        self.assertEqual(listed[self.bob.name], token)
        for who in [self.candidate, self.lapsed]:  # no names for them, so no faces either
            self.sign_in_as(who)
            self.assertEqual(self.get(token).status_code, 404, rules.status(who))
        greeter = self.lapsed
        Role.objects.create(person=greeter, role="greeter", start=date(2026, 1, 1))
        self.sign_in_as(greeter)  # the door shows names, so it shows faces
        self.assertEqual(self.get(token).status_code, 200)
        found = self.client.get("/api/sc/search?q=robert").json()["people"]
        self.assertEqual(found[0]["portrait"], token)
        self.post("/api/sc/checkin", {"person_id": self.bob.pk})  # today's check-ins list, too
        rows = {c["name"]: c["portrait"] for c in self.client.get("/api/sc/checkins").json()["checkins"]}
        self.assertEqual(rows[self.bob.name], token)
        # The heading's "this morning" comes from each check-in's own hour in Arizona, not the clock now.
        from django.utils import timezone
        hours = {c["name"]: c["hour"] for c in self.client.get("/api/sc/checkins").json()["checkins"]}
        self.assertEqual(hours[self.bob.name], timezone.localtime(CheckIn.objects.get(person=self.bob).at).hour)
        Role.objects.create(person=self.bob, role="sc_member", start=date(2026, 1, 1))
        self.sign_in_as(self.officer)  # and the Roles list in Settings
        held = {h["name"]: h["portrait"] for h in self.client.get("/api/sc/roles").json()["holders"]}
        self.assertEqual(held[self.bob.name], token)

    def test_off_the_roster_shows_no_face(self):
        token = self.add_for_bob()
        self.sign_in_as(self.officer)
        self.assertEqual(self.post(f"/api/sc/person/{self.bob.pk}/remove", {"reason": "moved"}).status_code, 200)
        self.assertEqual(self.get(token).status_code, 404)
        self.assertIsNone(self.client.get(f"/api/sc/person/{self.bob.pk}").json()["person"]["portrait"])
        self.assertTrue((Path(self.media) / "portraits" / f"{token}.jpg").exists(), "kept in case they come back")

    def test_erasing_a_duplicate_deletes_it(self):
        token = self.add_for_bob()
        self.sign_in_as(self.officer)
        self.post(f"/api/sc/person/{self.bob.pk}/remove", {"reason": "duplicate"})
        self.assertEqual(Person.objects.get(pk=self.bob.pk).portrait, "")
        self.assertEqual(list((Path(self.media) / "portraits").iterdir()), [])

    def test_replace_and_remove_delete_the_old_files(self):
        old = self.add_for_bob()
        self.sign_in_as(self.officer)
        self.upload(self.bob)
        new = Person.objects.get(pk=self.bob.pk).portrait
        self.assertNotEqual(old, new)
        names = {f.name for f in (Path(self.media) / "portraits").iterdir()}
        self.assertFalse(any(n.startswith(old) for n in names))
        self.assertEqual(self.get(old).status_code, 404)
        r = self.post(f"/api/sc/person/{self.bob.pk}/portrait/remove")
        self.assertIsNone(r.json()["person"]["portrait"])
        self.assertEqual(list((Path(self.media) / "portraits").iterdir()), [])
        details = list(AuditEntry.objects.filter(action="member-edit", subject=self.bob).values_list("detail", flat=True))
        self.assertEqual(details, ["picture added", "picture replaced", "picture removed"])

    def test_only_real_pictures(self):
        self.sign_in_as(self.officer)
        for name, data in [("notes.txt", b"hello"), ("x.pdf", b"%PDF-1.4\n%%EOF"), ("x.jpg", b"\xff\xd8\xff" + b"0" * 500),
                           ("tiny.png", self.picture((100, 100), "PNG").read()), ("x.gif", self.picture((300, 300), "GIF").read())]:
            f = io.BytesIO(data)
            f.name = name
            r = self.upload(self.bob, f)
            self.assertEqual(r.status_code, 400, name)
        self.assertEqual(self.client.post(f"/api/sc/person/{self.bob.pk}/portrait", {}).status_code, 400)
        from unittest import mock
        with mock.patch("club.portraits.MAX_MB", 0):  # larger than the limit
            self.assertEqual(self.upload(self.bob).status_code, 400)
        self.assertEqual(Person.objects.get(pk=self.bob.pk).portrait, "")
        self.assertFalse((Path(self.media) / "portraits").exists() and any((Path(self.media) / "portraits").iterdir()))
        png = self.picture((400, 300), "PNG")  # a PNG is fine, and comes out square
        self.assertEqual(self.upload(self.bob, png).status_code, 200)

    def test_only_the_portrait_role_adds_one(self):
        """Only whoever holds PORTRAIT_ROLE (the Secretary for now), never another officer or SC member,
        and never a member changing their own (owner, 2026-12-15)."""
        self.sign_in_as(self.bob)  # a member, for their own picture
        self.assertEqual(self.upload(self.bob).status_code, 403)
        treasurer = Person.objects.get(email="walt.brenner@example.com")
        Role.objects.create(person=treasurer, role="treasurer", start=date(2026, 1, 1))
        Role.objects.create(person=treasurer, role="admin", start=date(2026, 1, 1))
        self.sign_in_as(treasurer)  # an officer with every other permission
        self.assertEqual(self.upload(self.bob).status_code, 403)
        self.assertEqual(self.post(f"/api/sc/person/{self.bob.pk}/portrait/remove").status_code, 403)
        self.assertFalse(self.client.get(f"/api/sc/person/{self.bob.pk}").json()["person"]["can_picture"])
        self.sign_in_as(self.officer)  # the Secretary, for someone else and for themselves
        self.assertTrue(self.client.get(f"/api/sc/person/{self.bob.pk}").json()["person"]["can_picture"])
        self.assertEqual(self.upload(self.bob).status_code, 200)
        self.assertEqual(self.upload(self.officer).status_code, 200)
        with override_settings(PORTRAIT_ROLE="webmaster"):  # the job moved to another role
            self.assertEqual(self.upload(self.bob).status_code, 403)
        self.assertEqual(self.client.post("/api/sc/person/999999/portrait", {"file": self.picture()}).status_code, 404)
        self.assertEqual(self.client.get(f"/api/sc/person/{self.bob.pk}/portrait").status_code, 405)

    def test_odd_paths_find_nothing(self):
        token = self.add_for_bob()
        self.sign_in_as(self.bob)
        for path in [f"{token}/original", f"{token}/x", "..%2f..%2fsettings/s", f"{token[:10]}/s",
                     "A" * 40 + "/s", f"{token}.jpg/s", "%00/s"]:
            r = self.client.get(f"/api/portrait/{path}")
            self.assertIn(r.status_code, (404,), path)
        self.assertEqual(self.client.post(f"/api/portrait/{token}/s").status_code, 405)

    @override_settings(PORTRAIT_ROLE="secretary")
    def test_selfies_go_to_the_role_holder(self):
        Role.objects.filter(role="secretary").delete()
        self.sign_in_as(self.bob)
        self.assertIsNone(self.client.get("/api/me").json()["portrait_contact"])  # no one has the role
        Role.objects.create(person=self.friend, role="secretary", start=date(2026, 1, 1))
        later = Person.objects.get(email="hal.simmons@example.com")
        Role.objects.create(person=later, role="secretary", start=date(2026, 6, 1))
        c = self.client.get("/api/me").json()["portrait_contact"]
        self.assertEqual(c, {"first": self.friend.first, "email": self.friend.email})  # longest held
        with override_settings(PORTRAIT_ROLE="webmaster"):
            self.assertIsNone(self.client.get("/api/me").json()["portrait_contact"])
        self.client.post("/api/auth/signout")
        self.assertIsNone(self.client.get("/api/me").json()["portrait_contact"])  # nothing for the public
        self.add_for_bob()
        self.sign_in_as(self.bob)  # with a portrait: whom to ask to change it
        self.assertEqual(self.client.get("/api/me").json()["portrait_contact"]["first"], self.friend.first)
