"""Take-out (D40): the club can always take its records to another service."""
import io
import json
import os
import shutil
import tempfile
import time
import zipfile
from datetime import date
from pathlib import Path

from django.test import override_settings

from club import takeout, website
from club.models import AuditEntry, Payment, Person, Role, SiteDocument, SiteEvent
from club.tests.base import Base


class TakeoutTests(Base):
    def setUp(self):
        super().setUp()
        self.media = Path(tempfile.mkdtemp())
        self.www = Path(tempfile.mkdtemp())
        (self.www / "assets").mkdir()
        (self.www / "site.css").write_text("body{}")
        (self.www / "assets" / "azav-logo-96.png").write_bytes(b"png")
        self.enterContext(override_settings(MEDIA_ROOT=self.media, WWW_ROOT=self.www))
        self.officer = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=self.officer, role="secretary", start=date(2026, 1, 1))

    def tearDown(self):
        shutil.rmtree(self.media, ignore_errors=True)
        shutil.rmtree(self.www, ignore_errors=True)

    def as_role(self, role):
        p = Person.objects.get(email="hal.simmons@example.com")
        Role.objects.create(person=p, role=role, start=date(2026, 1, 1))
        self.sign_in_as(p)

    def test_officers_get_the_member_spreadsheet_and_it_is_in_the_audit_log(self):
        from openpyxl import load_workbook
        Payment.objects.create(person=self.bob, purpose="renew", amount=35, method="check", check_number="1042")
        Person.objects.create(name="Test Account", email="t@example.com", test_account=True)
        self.sign_in_as(self.officer)
        r = self.client.get("/api/sc/takeout/members.xlsx")
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment;", r["Content-Disposition"])
        self.assertEqual(r["Cache-Control"], "no-store")
        wb = load_workbook(io.BytesIO(r.content))
        self.assertEqual(wb.sheetnames, ["Read me", "Members", "Payments", "Roles", "Check-ins", "Welcome calls"])
        names = [row[0] for row in wb["Members"].iter_rows(min_row=2, values_only=True)]
        self.assertIn(self.bob.name, names)
        self.assertNotIn("Test Account", names)
        head = [c.value for c in wb["Members"][1]]
        bob = dict(zip(head, next(row for row in wb["Members"].iter_rows(min_row=2, values_only=True) if row[0] == self.bob.name)))
        self.assertEqual(bob["Email"], self.bob.email)
        self.assertNotIn("Card", " ".join(head))
        pay = [row for row in wb["Payments"].iter_rows(min_row=2, values_only=True) if row[1] == self.bob.name]
        self.assertEqual(pay[0][5], "1042")
        self.assertTrue(AuditEntry.objects.filter(action="takeout-members", actor=self.officer).exists())

    def test_what_members_type_never_becomes_a_formula(self):
        # Found by the pen test, 2026-12-18: an address line of "=HYPERLINK(...)" became a live
        # formula in the officers' spreadsheet.
        from openpyxl import load_workbook
        evil = '=HYPERLINK("http://x.example","Open")'
        self.sign_in_as(self.bob)
        self.post("/api/profile", {"addresses": [{"line1": evil, "city": "Mesa", "state": "AZ", "zip": "85201"}]})
        self.sign_in_as(self.officer)
        wb = load_workbook(io.BytesIO(self.client.get("/api/sc/takeout/members.xlsx").content))
        cells = [c for ws in wb for row in ws.iter_rows() for c in row]
        self.assertEqual([c.coordinate for c in cells if c.data_type == "f"], [])
        self.assertIn(evil, [c.value for c in cells])

    def test_only_officers_get_the_spreadsheet_and_the_webmaster_gets_the_website(self):
        self.as_role("webmaster")
        self.assertEqual(self.client.get("/api/sc/takeout/members.xlsx").status_code, 403)
        self.assertEqual(self.client.get("/api/sc/takeout/website.zip").status_code, 200)
        self.client.post("/api/auth/signout")
        self.sign_in_as(self.bob)  # a member with no role
        self.assertEqual(self.client.get("/api/sc/takeout/members.xlsx").status_code, 403)
        self.assertEqual(self.client.get("/api/sc/takeout/website.zip").status_code, 403)
        self.client.post("/api/auth/signout")
        self.assertEqual(self.client.get("/api/sc/takeout/members.xlsx").status_code, 401)
        self.assertEqual(self.client.get("/api/sc/takeout/website.zip").status_code, 401)

    def test_greeters_and_sc_members_get_neither(self):
        self.as_role("sc_member")
        self.assertEqual(self.client.get("/api/sc/takeout/members.xlsx").status_code, 403)
        self.assertEqual(self.client.get("/api/sc/takeout/website.zip").status_code, 403)

    def test_the_website_zip_is_the_site_as_served_plus_its_content(self):
        e = SiteEvent.objects.create(day=date(2026, 10, 24), title="Multichannel demo", summary="Native 5.1.")
        e.live = website.live_copy(e)
        e.save()
        (self.media / "files" / "docs").mkdir(parents=True)
        (self.media / "files" / "docs" / "multichannel-abc.pdf").write_bytes(b"%PDF-1.4 review")
        SiteDocument.objects.create(kind="review", title="Multichannel Final Speaker Demo", day=date(2026, 10, 24),
                                    file="multichannel-abc.pdf", event=e)
        SiteEvent.objects.create(day=date(2027, 3, 1), title="A draft not yet on the site")
        self.sign_in_as(self.officer)
        r = self.client.get("/api/sc/takeout/website.zip")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r["X-Accel-Redirect"].startswith("/takeout-files/azavclub-website-"))
        self.assertIn('filename="azavclub-website-', r["Content-Disposition"])
        path = self.media / "takeout" / r["X-Accel-Redirect"].rsplit("/", 1)[1]
        self.assertEqual(path.stat().st_mode & 0o777, 0o640)
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            for want in ["README.txt", "content.json", "index.html", "past-events/index.html", "steering-committee/index.html",
                         "files/docs/multichannel-abc.pdf", "site.css", "assets/azav-logo-96.png"]:
                self.assertIn(want, names)
            content = json.loads(z.read("content.json"))
            self.assertIn("Read the review", z.read("past-events/index.html").decode())
        titles = {x["title"]: x for x in content["events"]}
        self.assertTrue(titles["Multichannel demo"]["on_the_website"])
        self.assertFalse(titles["A draft not yet on the site"]["on_the_website"])
        self.assertEqual(content["reviews"][0]["file"], "files/docs/multichannel-abc.pdf")
        self.assertTrue(AuditEntry.objects.filter(action="takeout-website").exists())

    def test_old_take_out_files_are_cleared(self):
        d = takeout.takeout_dir()
        old, new = d / "old.zip", d / "new.zip"
        old.write_bytes(b"x")
        new.write_bytes(b"x")
        os.utime(old, (time.time() - 7200, time.time() - 7200))
        takeout.clear_old()
        self.assertFalse(old.exists())
        self.assertTrue(new.exists())

    def test_odd_requests_are_refused_politely(self):
        self.sign_in_as(self.officer)
        for url in ["/api/sc/takeout/members.xlsx", "/api/sc/takeout/website.zip"]:
            self.assertEqual(self.post(url, {"x": 1}).status_code, 405)
            for q in ["?a=<script>", "?" + "a=1&" * 300, "?file=../../etc/passwd"]:
                self.assertEqual(self.client.get(url + q).status_code, 200, q)
        self.assertEqual(self.client.get("/api/sc/takeout/other.zip").status_code, 404)
