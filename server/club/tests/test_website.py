"""The public site's pages, built from the database (D39)."""
import shutil
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

from django.test import override_settings
from django.utils import timezone

from club import website
from club.models import Newsletter, Person, Role, SiteDocument, SiteEvent
from club.tests.base import Base


class WebsiteTests(Base):
    """Pages follow the date, show only what's on the website, and never pass on what an editor
    shouldn't be able to put there."""

    def setUp(self):
        super().setUp()
        self.media = Path(tempfile.mkdtemp())
        self.enterContext(override_settings(MEDIA_ROOT=self.media, SITE_LIVE=False, ZOOM_CHAT=""))
        SiteEvent.objects.all().delete()  # seed_demo's samples; each test makes its own

    def tearDown(self):
        shutil.rmtree(self.media, ignore_errors=True)

    def event(self, day, title, live=True, **kw):
        e = SiteEvent.objects.create(day=day, title=title, time=kw.pop("time", "7 to 9 PM"),
                                     place=kw.pop("place", "The Hall"), **kw)
        if live:
            e.live = website.live_copy(e)
            e.save()
        return e

    def read(self, path):
        f = self.media / "site" / ("index.html" if path == "/" else path.strip("/") + "/index.html")
        return f.read_text()

    def test_the_next_event_leads_and_moves_to_past_events_the_day_after(self):
        self.event(date(2027, 1, 27), "Budget Hi-Fi Showcase", summary="How good has budget hi-fi gotten?")
        self.event(date(2026, 11, 18), "Subwoofer night")
        website.build(date(2027, 1, 27))
        home = self.read("/")
        self.assertIn("Budget Hi-Fi Showcase", home.split("Coming up")[1].split("</div>")[0])
        self.assertIn("Wednesday, January 27, 2027, 7 to 9 PM", home)
        self.assertIn("Budget Hi-Fi Showcase", self.read("/upcoming-events"))
        self.assertNotIn("Budget Hi-Fi Showcase", self.read("/past-events"))

        changed = website.build(date(2027, 1, 28))
        self.assertIn("/", changed)
        self.assertIn("Budget Hi-Fi Showcase", self.read("/past-events"))
        self.assertNotIn("Budget Hi-Fi Showcase", self.read("/upcoming-events"))
        self.assertIn("will be announced here soon", self.read("/"))

    def test_a_morning_with_nothing_new_writes_nothing(self):
        self.event(date(2027, 1, 27), "Budget Hi-Fi Showcase")
        self.assertTrue(website.build(date(2027, 1, 20)))
        before = (self.media / "site" / "index.html").stat().st_mtime_ns
        self.assertEqual(website.build(date(2027, 1, 21)), [])
        self.assertEqual((self.media / "site" / "index.html").stat().st_mtime_ns, before)

    def test_a_draft_stays_off_the_site_and_the_live_copy_is_what_shows(self):
        self.event(date(2027, 2, 24), "Secret plans", live=False)
        e = self.event(date(2027, 3, 24), "Turntable night")
        e.title = "Half-typed titl"  # a draft change, not yet put on the website
        e.save()
        website.build(date(2027, 1, 1))
        page = self.read("/upcoming-events")
        self.assertNotIn("Secret plans", page)
        self.assertNotIn("Half-typed", page)
        self.assertIn("Turntable night", page)

    def test_what_an_editor_writes_is_cleaned_and_escaped(self):
        self.event(date(2027, 2, 1), "<b>Loud</b> & clear", summary="<script>alert(1)</script>",
                   place='"><img src=x onerror=alert(1)>',
                   body='<p onclick="x()">Hi <a href="javascript:alert(1)">there</a> <a href="https://example.com">ok</a>'
                        '<img src="https://evil.example/x.jpg"><img src="/files/pictures/abc.jpg" alt="ok">'
                        '<script>alert(2)</script><iframe src="https://evil.example"></iframe></p>')
        website.build(date(2027, 1, 1))
        page = self.read("/upcoming-events")
        main = page.split("<main")[1].split("</main>")[0]
        self.assertIn("&lt;b&gt;Loud&lt;/b&gt; &amp; clear", main)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", main)
        self.assertIn("&quot;&gt;&lt;img src=x onerror=alert(1)&gt;", main)  # the place, as plain text
        self.assertNotIn("<img>", main)  # a picture from elsewhere is dropped entirely
        main = main.replace("&lt;img src=x onerror=alert(1)&gt;", "")  # harmless as text; check the markup
        for bad in ("<script", "onclick", " onerror=", "<img src=x", "javascript:", "evil.example", "<iframe"):
            self.assertNotIn(bad, main, bad)
        self.assertIn('href="https://example.com"', main)
        self.assertIn('rel="noopener noreferrer"', main)
        self.assertIn('src="/files/pictures/abc.jpg"', main)

    def test_the_steering_committee_comes_from_the_roles(self):
        today = date(2027, 1, 5)
        linda = Person.objects.get(email="linda.park@example.com")
        hal = Person.objects.get(email="hal.simmons@example.com")
        Role.objects.create(person=linda, role="president", start=date(2026, 1, 1))
        Role.objects.create(person=linda, role="sc_member", start=date(2026, 1, 1))
        Role.objects.create(person=hal, role="vice_president", start=date(2026, 1, 1))
        Role.objects.create(person=hal, role="treasurer", start=date(2026, 1, 1))
        Role.objects.create(person=self.bob, role="admin", start=date(2026, 1, 1))
        Role.objects.create(person=self.bob, role="secretary", start=date(2025, 1, 1), end=date(2026, 12, 31))
        website.build(today)
        page = self.read("/steering-committee")
        self.assertIn("<span>President</span><span>Linda Park</span>", page)
        self.assertIn("<span>Vice President and Treasurer</span><span>Hal Simmons</span>", page)
        self.assertNotIn(self.bob.name, page)  # Site admin is never shown, and his term ended
        self.assertNotIn("Steering Committee member", page)
        self.assertIn("Club President Linda Park leads", self.read("/"))

    def test_test_site_banner_and_noindex_go_only_when_live(self):
        website.build(date(2027, 1, 1))
        self.assertIn("noindex", self.read("/"))
        self.assertIn("test copy of the club's", self.read("/"))
        self.assertIn("current club site", self.read("/past-events"))
        with override_settings(SITE_LIVE=True):
            website.build(date(2027, 1, 1))
        self.assertNotIn("noindex", self.read("/"))
        self.assertNotIn("test copy", self.read("/"))
        self.assertNotIn("current club site", self.read("/past-events"))

    def test_dues_come_from_settings(self):
        with override_settings(DUES="40.00"):
            website.build(date(2027, 1, 1))
        self.assertIn("$40 a year", self.read("/"))
        self.assertIn('<b class="num">$40</b>', self.read("/join"))

    def test_newsletters_show_once_sent_and_each_year_has_its_page(self):
        SiteDocument.objects.create(kind="newsletter", title="December 2026 newsletter", day=date(2026, 12, 1),
                                    file="december-2026-newsletter-abc.pdf")
        sent = Newsletter.objects.create(month=date(2027, 1, 1), file="2027-01-sent.pdf", send_at=timezone.now(),
                                         sent_at=timezone.now())
        Newsletter.objects.create(month=date(2027, 2, 1), file="2027-02-waiting.pdf",
                                  send_at=timezone.now() + timedelta(days=20))
        website.build(date(2027, 1, 20))
        y27 = self.read("/2027-newsletters")
        self.assertIn(f"/newsletters/{sent.file}", y27)
        self.assertNotIn("2027-02-waiting", y27)
        self.assertIn('href="/2026-newsletters"', y27)
        self.assertIn("/files/docs/december-2026-newsletter-abc.pdf", self.read("/2026-newsletters"))
        self.assertIn('href="/2027-newsletters"', self.read("/"))

    def test_a_review_shows_on_its_event_and_on_its_years_page(self):
        e = self.event(date(2026, 10, 24), "Multichannel demo")
        SiteDocument.objects.create(kind="review", title="Multichannel Final Speaker Demo", day=date(2026, 10, 24),
                                    file="multichannel-xyz.pdf", event=e)
        website.build(date(2027, 1, 1))
        self.assertIn('href="/files/docs/multichannel-xyz.pdf">Read the review (PDF)', self.read("/past-events"))
        self.assertIn("Multichannel Final Speaker Demo", self.read("/2026-event-reviews"))
        self.assertNotIn("edited by", self.read("/2026-event-reviews"))
        Role.objects.create(person=self.bob, role="webmaster", start=date(2026, 1, 1))
        Role.objects.create(person=self.bob, role="sc_member", start=date(2026, 1, 1))
        website.build(date(2027, 1, 1))
        self.assertIn(f"edited by {self.bob.name}, the club's Webmaster", self.read("/2026-event-reviews"))
        self.assertIn(f"<span>Webmaster and Steering Committee member</span><span>{self.bob.name}</span>",
                      self.read("/steering-committee"))
        SiteDocument.objects.all().delete()
        self.assertIn("/2026-event-reviews", website.build(date(2027, 1, 1)))
        self.assertFalse((self.media / "site" / "2026-event-reviews").exists())

    def test_pictures_are_re_encoded_and_files_are_readable_by_the_web_server_only_through_its_group(self):
        from PIL import Image
        src = self.media / "in.png"
        Image.new("RGB", (2400, 1600), "red").save(src)
        name, w, h = website.save_picture(src)
        self.assertRegex(name, r"^[\w]+\.jpg$")
        self.assertEqual((w, h), (1200, 800))
        f = self.media / "files" / "pictures" / name
        self.assertEqual(f.read_bytes()[:2], b"\xff\xd8")
        self.assertEqual(f.stat().st_mode & 0o777, 0o640)
        with self.assertRaises(ValueError):
            website.store_document(src, "Not a PDF")

    def test_the_loader_reads_a_content_file(self):
        import json
        from django.core.management import call_command
        content = self.media / "content.json"
        content.write_text(json.dumps({"events": [
            {"day": "2027-01-27", "time": "7 to 9 PM", "title": "Showcase", "place": "The Hall",
             "summary": "First paragraph.", "body": "<p>More <script>x()</script></p>"}]}))
        call_command("load_site_content", str(content), stdout=open("/dev/null", "w"))
        call_command("load_site_content", str(content), stdout=open("/dev/null", "w"))  # again: no duplicate
        e = SiteEvent.objects.get(title="Showcase")
        self.assertEqual(e.live["body"], "<p>More </p>")
        self.assertEqual(SiteEvent.objects.filter(title="Showcase").count(), 1)
