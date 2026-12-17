"""Load the public site's content from a JSON file kept outside this public repo, with the PDFs and
pictures it names (DESIGN.md D39). For moving the old GoDaddy site's events, reviews and newsletters
in once; after that, editors use the website's editing screens. Safe to run again: an event is
matched by its date and title, a review by its title, an issue by its month.

    python manage.py load_site_content content.json --files DIR [--files DIR2 ...]

The JSON has three lists. Bodies are HTML, cleaned as the editor's would be; files are names found
in the --files folders.
    {"events": [{"day": "2027-01-27", "time": "7 to 9 PM", "title": "...", "place": "...",
                 "summary": "...", "body": "<p>...</p>", "picture": "x.jpg", "picture_alt": "...",
                 "review": "Review title"}],
     "reviews": [{"title": "...", "day": "2026-10-24", "caption": "", "pdf": "x.pdf"}],
     "newsletters": [{"month": "2026-01", "pdf": "x.pdf"}]}
"""
import json
from datetime import date
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from club import website
from club.models import SiteDocument, SiteEvent


class Command(BaseCommand):
    help = "Load the public site's events, reviews and old newsletters from a JSON file."

    def add_arguments(self, parser):
        parser.add_argument("content")
        parser.add_argument("--files", action="append", default=[], help="a folder holding the PDFs and pictures")

    def find(self, name, dirs):
        for d in dirs:
            f = Path(d).expanduser() / name
            if f.is_file():
                return f
        raise CommandError(f"Can't find {name} in {', '.join(dirs) or 'any --files folder'}.")

    @transaction.atomic
    def handle(self, *args, **opts):
        data = json.loads(Path(opts["content"]).read_text())
        dirs = opts["files"]
        reviews = {}
        for r in data.get("reviews", []):
            doc = SiteDocument.objects.filter(kind="review", title=r["title"]).first()
            if not doc:
                pdf = self.find(r["pdf"], dirs)
                doc = SiteDocument(kind="review", title=r["title"], file=website.store_document(pdf, r["title"]),
                                   cover=website.make_cover(pdf))
            doc.day, doc.caption = date.fromisoformat(r["day"]), r.get("caption", "")
            doc.save()
            reviews[r["title"]] = doc
        for n in data.get("newsletters", []):
            month = date.fromisoformat(n["month"] + "-01")
            if SiteDocument.objects.filter(kind="newsletter", day=month).exists():
                continue
            pdf = self.find(n["pdf"], dirs)
            title = f"{month:%B %Y} newsletter"
            SiteDocument.objects.create(kind="newsletter", title=title, day=month,
                                        file=website.store_document(pdf, title), cover=website.make_cover(pdf))
        for x in data.get("events", []):
            day = date.fromisoformat(x["day"])
            e = SiteEvent.objects.filter(kind="event", day=day, title=x["title"]).first() or SiteEvent(day=day)
            e.title, e.time, e.place = x["title"], x.get("time", ""), x.get("place", "")
            e.summary, e.body = x.get("summary", ""), website.clean_html(x.get("body", ""))
            if x.get("picture") and not e.picture:
                e.picture, e.picture_w, e.picture_h = website.save_picture(self.find(x["picture"], dirs))
            e.picture_alt = x.get("picture_alt", "")
            e.updated_at = e.published_at = timezone.now()
            e.save()
            e.live = website.live_copy(e)
            e.save(update_fields=["live"])
            if x.get("review"):
                doc = reviews.get(x["review"]) or SiteDocument.objects.filter(kind="review", title=x["review"]).first()
                if not doc:
                    raise CommandError(f"No review titled {x['review']!r} for {x['title']!r}.")
                doc.event = e
                doc.save(update_fields=["event"])
        self.stdout.write(f"Loaded {len(data.get('events', []))} events, {len(data.get('reviews', []))} reviews "
                          f"and {len(data.get('newsletters', []))} newsletters.")
