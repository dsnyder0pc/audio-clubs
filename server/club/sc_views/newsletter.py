"""The newsletter tab (D16)."""
import re
from datetime import date

from django.conf import settings
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .. import mail, newsletter, rules
from ..models import Newsletter
from ..util import audit, body, err, needs, ok
from .common import clock


# ---------- Newsletter (DESIGN.md D16) ----------

def _when(dt):
    t = timezone.localtime(dt)
    return f"{t:%A, %B} {t.day} at {clock(dt).lower()}"


def _issue_json(n):
    out = {"month": f"{n.month:%Y-%m}", "name": newsletter.month_name(n.month), "url": newsletter.url(n),
           "file_name": n.original_name, "uploaded": _when(n.uploaded_at),
           "sending": newsletter.sending(n), "problem": n.problem,
           "uploaded_by": n.uploaded_by.name if n.uploaded_by else "", "send_at": _when(n.send_at),
           "sent": _when(n.sent_at) if n.sent_at else None}
    if n.sent_at:
        out["counts"] = newsletter.counts(n)
    return out


@require_GET
@needs("newsletter")
def newsletter_state(request):
    open_months, this = newsletter.months_open(), newsletter.first_of(rules.today())
    waiting = {n.month: n for n in Newsletter.objects.filter(sent_at__isnull=True)}
    sent = Newsletter.objects.filter(sent_at__isnull=False).order_by("-month")[:12]
    return ok({
        "open": [{"month": f"{m:%Y-%m}", "name": newsletter.month_name(m),
                  "scheduled": _when(newsletter.send_time(m)), "late": newsletter.is_late(m), "early": m > this,
                  "issue": _issue_json(waiting[m]) if m in waiting else None} for m in open_months],
        "sent": [_issue_json(n) for n in sent],
        "recipients": len(newsletter.recipients()),
        # The SC count leaves the test site's test accounts out (D36); say so here, so the numbers agree.
        "test_recipients": sum(1 for x in newsletter.recipients() if x.test_account),
        "test_site": bool(settings.MAIL_ONLY_TO),
    })


def _open_month(raw):
    for m in newsletter.months_open():
        if raw == f"{m:%Y-%m}":
            return m
    return None


@require_POST
@needs("newsletter")
def newsletter_upload(request):
    """The editor uploads a month's PDF (multipart: month, file). It replaces an unsent copy."""
    raw = str(request.POST.get("month", ""))
    month = _open_month(raw)
    fix = None if month else Newsletter.objects.filter(sent_at__isnull=False).filter(
        month=_month_or_none(raw)).first()
    if fix:
        month = fix.month  # a corrected copy of a sent issue, at the same link
    if not month:
        return err("Please pick this month's or next month's issue.")
    f = request.FILES.get("file")
    if not f:
        return err("Please choose the newsletter's PDF file.")
    if f.size > settings.NEWSLETTER_MAX_MB * 1048576:
        return err(f"That file is larger than {settings.NEWSLETTER_MAX_MB} MB. Please save a smaller PDF.")
    head = f.read(5)
    f.seek(0)
    if not newsletter.is_pdf(head):
        return err("That file isn't a PDF. Please choose the newsletter's PDF file.")
    replaced = Newsletter.objects.filter(month=month).exists()
    n = newsletter.store(f, month, request.person)
    how = " (replaced after sending)" if fix else " (replaced)" if replaced else ""
    audit(request, "sc", "newsletter-upload", detail=f"{month:%Y-%m}{how}")
    return ok({"issue": _issue_json(n)})


def _month_or_none(raw):
    try:
        return date.fromisoformat(f"{raw}-01") if re.fullmatch(r"\d{4}-\d{2}", raw) else None
    except ValueError:
        return None


def _waiting(data):
    m = _open_month(str(data.get("month", "")))
    return Newsletter.objects.filter(month=m, sent_at__isnull=True).first() if m else None


@require_POST
@needs("newsletter")
def newsletter_test(request):
    """Email the waiting issue to the editor alone, to check it before members get it."""
    n = _waiting(body(request))
    if not n:
        return err("There's no waiting issue for that month.")
    me = request.person
    if not mail.allowed(me.email):
        return err("This test site emails only its testers.", 409)
    try:
        mail.send(me.email, "Test: " + newsletter.subject(n), newsletter.letter(n, me))
    except mail.MailError:
        return err("The club's email isn't working right now. Please try again later.", 502)
    return ok({"to": me.email})


@require_POST
@needs("newsletter")
def newsletter_send_now(request):
    """Send a waiting issue at the next run of the timer (within 15 minutes), instead of on schedule."""
    n = _waiting(body(request))
    if not n:
        return err("There's no waiting issue for that month.")
    n.send_at = timezone.now()
    n.save(update_fields=["send_at"])
    audit(request, "sc", "newsletter-send-now", detail=f"{n.month:%Y-%m}")
    return ok({"issue": _issue_json(n)})


@require_POST
@needs("newsletter")
def newsletter_remove(request):
    n = _waiting(body(request))
    if not n:
        return err("There's no waiting issue for that month.")
    if newsletter.sending(n):
        return err("It's already going out to members, so it can't be removed. You can still replace the PDF "
                   "with a corrected copy, at the same link.", 409)
    audit(request, "sc", "newsletter-remove", detail=f"{n.month:%Y-%m}")
    newsletter.remove(n)
    return ok()
