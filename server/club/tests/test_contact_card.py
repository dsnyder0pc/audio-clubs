"""Saving a fellow member to my contacts (D41)."""
import base64
import io
import shutil
import tempfile
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image

from club import portraits, rules
from club.member_views.contact_card import _filename, vcard
from club.models import AuditEntry, Person
from club.tests.base import Base


class ContactCardTests(Base):
    """D41: a member saves another to their contacts as a vCard, with the name, the portrait and only
    what that member shares with them (club-wide or personally, D33). Someone who shares neither an
    email nor a phone gives no file at all, so a name and a face never leave the app on their own."""

    def setUp(self):
        super().setUp()
        self.media = tempfile.mkdtemp()
        self.enterContext(override_settings(MEDIA_ROOT=Path(self.media)))
        self.linda = Person.objects.get(email="linda.park@example.com")
        st = {p: rules.status(p) for p in Person.objects.all()}
        self.candidate = next(p for p in st if not rules.welcomed(p) and st[p] == "current")
        self.lapsed = next(p for p, s in st.items() if s == "lapsed")
        # Bob has a phone number and shares nothing with the club.
        self.sign_in_as(self.linda)

    def tearDown(self):
        shutil.rmtree(self.media, ignore_errors=True)

    def as_(self, p):
        self.client.cookies.clear()
        self.sign_in_as(p)

    def vcf(self, p=None):
        return self.client.get(f"/api/member/{(p or self.bob).pk}/contact.vcf")

    def share_club_wide(self, p, **kw):
        p.sharing = dict(p.sharing if isinstance(p.sharing, dict) else {}, **kw)
        p.save()

    def give_bob_a_portrait(self):
        img = Image.new("RGB", (600, 800), (120, 90, 60))
        f = io.BytesIO()
        img.save(f, format="JPEG")
        portraits.store(self.bob, SimpleUploadedFile("selfie.jpg", f.getvalue(), content_type="image/jpeg"))
        self.bob.refresh_from_db()

    def test_nothing_shared_means_no_file(self):
        self.give_bob_a_portrait()
        r = self.vcf()
        self.assertEqual(r.status_code, 404)
        self.assertNotIn(self.bob.name, r.content.decode())
        self.assertFalse(AuditEntry.objects.filter(action="contact-save").exists())

    def test_club_wide_phone_gives_name_phone_and_picture_only(self):
        self.give_bob_a_portrait()
        self.share_club_wide(self.bob, phone=True)
        r = self.vcf()
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r["Content-Type"].startswith("text/vcard"))
        self.assertIn("attachment", r["Content-Disposition"])
        self.assertEqual(r["Cache-Control"], "private, no-store")
        text = r.content.decode()
        self.assertTrue(text.startswith("BEGIN:VCARD\r\nVERSION:3.0\r\n"))
        self.assertIn(f"FN:{self.bob.name}\r\n", text)
        self.assertIn("TEL;TYPE=CELL:623-555-0182", text)
        self.assertNotIn("EMAIL", text, "Bob shares only his phone")
        for never in ("ADR", "NOTE", "GEO", self.bob.card_token):
            self.assertNotIn(never, text)
        # The picture is a real JPEG, and every line stays within 75 octets.
        unfolded = text.replace("\r\n ", "")
        photo = next(x for x in unfolded.split("\r\n") if x.startswith("PHOTO"))
        self.assertEqual(Image.open(io.BytesIO(base64.b64decode(photo.split(":", 1)[1]))).format, "JPEG")
        self.assertTrue(all(len(x.encode()) <= 75 for x in text.split("\r\n")))
        self.assertTrue(AuditEntry.objects.filter(actor=self.linda, action="contact-save", subject=self.bob,
                                                  detail="phone, picture").exists())

    def test_shared_personally_counts_and_reaches_only_that_member(self):
        self.as_(self.bob)
        self.post(f"/api/met/person/{self.linda.pk}/share", {"email": True})
        self.as_(self.linda)
        text = self.vcf().content.decode()
        self.assertIn(f"EMAIL;TYPE=INTERNET:{self.bob.email}", text)
        self.assertNotIn("TEL", text)
        walt = Person.objects.get(email="walt.brenner@example.com")
        self.as_(walt)
        self.assertEqual(self.vcf().status_code, 404, "Bob shared with Linda, not Walt")

    def test_only_welcomed_members_in_good_standing_get_files_of_named_members(self):
        self.share_club_wide(self.bob, phone=True, email=True)
        self.client.cookies.clear()
        self.assertEqual(self.vcf().status_code, 401)
        for who in (self.candidate, self.lapsed):
            self.as_(who)
            self.assertEqual(self.vcf().status_code, 403)
        self.as_(self.linda)
        self.share_club_wide(self.candidate, phone=True, email=True)
        self.share_club_wide(self.lapsed, phone=True, email=True)
        for p in (self.candidate, self.lapsed, self.linda):
            self.assertEqual(self.vcf(p).status_code, 404, p.name)
        self.assertEqual(self.client.get("/api/member/999999/contact.vcf").status_code, 404)
        self.assertEqual(self.post(f"/api/member/{self.bob.pk}/contact.vcf", {}).status_code, 405)

    def test_typed_names_cant_add_fields(self):
        card = {"name": "Eve\r\nEMAIL:evil@example.com; Jones, Jr\\", "phone": "555\nNOTE:x", "portrait": None}
        text = vcard(card)
        lines = text.split("\r\n")
        self.assertEqual([x.split(":")[0].split(";")[0] for x in lines if x],
                         ["BEGIN", "VERSION", "N", "FN", "ORG", "TEL", "END"])
        self.assertIn("FN:Eve EMAIL:evil@example.com\\; Jones\\, Jr\\\\", text)
        self.assertEqual(_filename('../../etc/"passwd"\r\n'), "etcpasswd.vcf")
        self.assertEqual(_filename("Žžž"), "member.vcf")
