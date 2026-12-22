"""Sending a selfie for a drawn portrait (DESIGN.md D27)."""
from datetime import timedelta

from django.utils import timezone
from django.views.decorators.http import require_POST

from .. import mail, portraits
from ..models import AuditEntry
from ..util import audit, err, ok, signed_in

SELFIES_PER_DAY = 5
SENT_SHOWS_DAYS = 30  # how long Profile says "you sent one" instead of asking again


def selfie_sent(p):
    """The day this member last sent a selfie, if lately and it isn't a portrait yet, else None."""
    if not p or p.portrait:
        return None
    e = (AuditEntry.objects.filter(actor=p, action="selfie-sent", at__gte=timezone.now() - timedelta(days=SENT_SHOWS_DAYS))
         .order_by("-id").first())
    return timezone.localtime(e.at).date().isoformat() if e else None


@require_POST
@signed_in
def selfie(request):
    """Email a member's photo (multipart: file) to whoever draws the portraits. The one upload in the
    Members app: it goes to that person only, is never shown to anyone, and isn't stored here."""
    p, to = request.person, portraits.contact()
    if not to:
        return err("Nobody is drawing portraits just now.", 409)
    if p.portrait:
        return err(f"You already have a portrait. To change it, write to {to['first']}.", 409)
    if AuditEntry.objects.filter(actor=p, action="selfie-sent", at__gte=timezone.now() - timedelta(days=1)).count() >= SELFIES_PER_DAY:
        return err(f"You've sent several today. Please try again tomorrow, or write to {to['first']}.", 429)
    f = request.FILES.get("file")
    if not f:
        return err("Please take the picture first.")
    try:
        picture = portraits.selfie(f)
    except portraits.NotAPicture as e:
        return err(str(e))
    trouble = err(f"The club's email isn't working just now. Please try again later, or email your selfie to {to['first']}.", 502)
    if not mail.allowed(to["email"]):  # the test site emails only its testers: never say "sent" when it wasn't
        return trouble
    try:
        mail.send(to["email"], f"A selfie from {p.name} for a portrait", mail.Letter(to["first"])
                  .p(f"{p.name} took this in the club app and would like a drawn portrait. It's attached.")
                  .p(f"When the drawing is ready, reply to this email to send it to {p.first} to approve, before you add it in the club app."),
                  reply_to=p.inbox, jpeg=picture)
    except mail.MailError:
        return trouble
    audit(request, "members", "selfie-sent", p)
    return ok({"sent": selfie_sent(p)})
