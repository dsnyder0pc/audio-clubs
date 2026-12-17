"""Build the public site's pages (club/website.py, DESIGN.md D39). Run each morning by a systemd timer
(ops/templates/site.timer), and after a deploy; safe to run at any time. Writes only pages that change.
    python manage.py build_site"""
from django.core.management.base import BaseCommand

from club import newsletter, website
from club.models import Newsletter


class Command(BaseCommand):
    help = "Build the public site's pages, writing only those that change."

    def handle(self, *args, **opts):
        # A newsletter the app has sent gets its cover the first time the site is built after.
        for n in Newsletter.objects.filter(sent_at__isnull=False, cover=""):
            pdf = newsletter.folder() / n.file
            if pdf.is_file():
                n.cover = website.make_cover(pdf)
                if n.cover:
                    n.save(update_fields=["cover"])
        changed = website.build()
        self.stdout.write(f"Built: {', '.join(changed)}." if changed else "No page changed.")
