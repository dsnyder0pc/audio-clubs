"""Take-out (D40): the club's records, to take to another service."""
from django.conf import settings
from django.http import FileResponse, HttpResponse
from django.utils import timezone
from django.views.decorators.http import require_GET

from .. import takeout
from ..util import audit, needs


def _no_store(r):
    r["Cache-Control"] = "no-store"
    r["X-Content-Type-Options"] = "nosniff"
    return r


@require_GET
@needs("takeout_members")
def takeout_members(request):
    """The officers' Excel file of every member record. Holds private details: never cached, and
    every download is in the audit log."""
    data, count = takeout.members_workbook()
    audit(request, "sc", "takeout-members", detail=f"{count} people")
    r = HttpResponse(data, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    r["Content-Disposition"] = f'attachment; filename="azavclub-members-{timezone.localdate():%Y-%m-%d}.xlsx"'
    return _no_store(r)


@require_GET
@needs("takeout_site")
def takeout_website(request):
    """The whole website as a ZIP. Built here in a few seconds; on a server Nginx sends it (an internal
    location), so a slow download isn't cut off by the app server's time limit."""
    path = takeout.website_zip()
    audit(request, "sc", "takeout-website", detail=f"{path.stat().st_size // 1_000_000} MB")
    nice = f"azavclub-website-{timezone.localdate():%Y-%m-%d}.zip"
    if settings.DEBUG:
        r = FileResponse(open(path, "rb"), as_attachment=True, filename=nice, content_type="application/zip")
    else:
        r = HttpResponse(content_type="application/zip")
        r["X-Accel-Redirect"] = f"/takeout-files/{path.name}"
        r["Content-Disposition"] = f'attachment; filename="{nice}"'
    return _no_store(r)
