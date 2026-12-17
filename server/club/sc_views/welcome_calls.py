"""Welcome calls (D17, D19)."""
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .. import geo, mail, rules
from ..models import Person, WelcomeCall
from ..util import as_id, audit, body, err, needs, ok
from .common import brief, full


# ---------- Welcome calls ----------

def _same_home(p):
    """Officers only (D25): members already at this new member's Arizona home, so the welcome
    caller can ask whether they meant to join that household. Never shown to the new member."""
    home = geo.arizona_address(p)
    if not home:
        return []
    key = geo._key(home)
    return [x.name for x in Person.objects.exclude(pk=p.pk).filter(awaiting_welcome=False, removed_on__isnull=True)
            if rules.status(x) in rules.MEMBER and geo.arizona_address(x)
            and geo._key(geo.arizona_address(x)) == key][:5]


@require_GET
@needs("welcome")
def candidates(request):
    people = Person.objects.filter(awaiting_welcome=True, removed_on__isnull=True).order_by("paid_on").prefetch_related("calls__by")
    audit(request, "sc", "welcome-list")
    today = rules.today()
    out = []
    for p in people:
        paid = timezone.localtime(p.paid_on).date() if p.paid_on else today
        last = p.payments.order_by("-paid_at").first()
        out.append({**full(p), "paid_on": paid.isoformat(), "waiting_days": (today - paid).days,
                    "same_home": _same_home(p),
                    "self": p.pk == request.person.pk,
                    "paid_how": last.get_method_display() if last else "",
                    "calls": [{"at": timezone.localtime(c.at).date().isoformat(), "outcome": c.outcome, "note": c.note,
                               "by": c.by.name if c.by else ""} for c in p.calls.order_by("at")]})
    welcomed = Person.objects.filter(approved_on=today, removed_on__isnull=True)
    return ok({"candidates": out, "approved_today": [brief(p) for p in welcomed]})


OWN_CALL = "Another welcome caller or officer has to make your own welcome call."


TALKED = "Talked with them"


@require_POST
@needs("welcome")
def log_call(request):
    data = body(request)
    p = Person.objects.filter(pk=as_id(data.get("person_id")), awaiting_welcome=True, removed_on__isnull=True).first()
    if not p:
        return err("Not found.", 404)
    if p.pk == request.person.pk:
        return err(OWN_CALL, 403)
    outcome = str(data.get("outcome", ""))[:40]
    with transaction.atomic():
        WelcomeCall.objects.create(person=p, by=request.person, outcome=outcome, note=str(data.get("note", ""))[:1000])
        # Talking with them is the welcome (D19): from now on they see other members' names.
        w = rules.welcome(p) if outcome == TALKED else None
        if w:
            w.save(update_fields=["awaiting_welcome", "approved_on"])
    audit(request, "sc", "welcome-call", p, detail=outcome)
    if w:
        _welcomed_email(p)
    return ok({"welcomed": bool(w)})


def _welcomed_email(p):
    try:
        mail.send(p.inbox, "Welcome to the Arizona Audio/Video Club", mail.Letter(p.first)
                  .p("Thank you for talking with us. You can now see other members' names in the club app, "
                     "and they can see yours.")
                  .button("Open the club app", settings.MEMBERS_URL))
    except mail.MailError:
        pass


@require_POST
@needs("welcome")
def approve(request):
    data = body(request)
    with transaction.atomic():
        p = Person.objects.select_for_update().filter(pk=as_id(data.get("person_id")), awaiting_welcome=True, removed_on__isnull=True).first()
        if not p:
            return err("Not found, or already welcomed.", 404)
        if p.pk == request.person.pk:  # your own status is always changed by someone else (DESIGN.md D7)
            return err(OWN_CALL, 403)
        rules.welcome(p).save(update_fields=["awaiting_welcome", "approved_on"])
    audit(request, "sc", "approve", p, detail="welcomed without a call")
    _welcomed_email(p)
    return ok({"person": brief(p)})
