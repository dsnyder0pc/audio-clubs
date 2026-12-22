"""Payments at the door, dues on their way to the Treasurer (D29), and the payments list."""
import re
from datetime import datetime, time, timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .. import handoffs, mail, rules
from ..auth_views import EMAIL_RE, issue, norm_email
from ..models import Checkout, CheckIn, Handoff, Payment, Person
from ..util import as_id, audit, body, can, err, needs, ok, signed_in
from .common import brief, clock
from .door import _bank_pending, _checkin_json, _pending_text


# ---------- Payments at the door ----------

@require_POST
@needs("door")
def payment(request):
    data = body(request)
    method = data.get("method")
    if method not in ("cash", "check"):
        return err("Cash or check only here. PayPal happens in the member's own app.")
    if method == "check" and not str(data.get("check_number", "")).strip():
        return err("Please enter the check number.", field="check_number")
    if not (can(request.person, "payments") or can(request.person, "door")):
        return err("Your role doesn't include this.", 403)
    if not data.get("join") and _own_dues(request.person, as_id(data.get("person_id"))):
        return err(OWN_DUES, 403)
    # Never a second payment by mistake: a bank payment still clearing, or the same renewal
    # recorded twice (two people at the door, or a retry on bad Wi-Fi). qa-test 2026-12-09.
    if data.get("join"):
        c = _bank_pending(email=norm_email(data["join"].get("email")) if isinstance(data["join"], dict) else "")
        if c:
            return err(_pending_text(c.join_data["name"], c), 409)
    else:
        who = Person.objects.filter(pk=as_id(data.get("person_id"))).first()
        c = who and _bank_pending(who)
        if c:
            return err(_pending_text(who.name, c), 409)
    try:
        return _record(request, data, method)
    except IntegrityError:
        # Someone else added the same new member a moment ago.
        return err("That email address is already on file. Find them by name instead.", 409, field="email")


OWN_DUES = "Someone else on the Steering Committee has to record your own dues."


def _own_dues(me, pk):
    """Whether these are my own dues: mine, or my household leader's, since theirs cover me. Nobody
    records their own, whatever their role (owner, 2026-12-21)."""
    return pk is not None and pk in (me.pk, me.household_of_id)


def _record(request, data, method):
    now = timezone.now()
    with transaction.atomic():
        # Both records are locked, always in the same order: the payer's, so a second person recording the
        # same dues waits and then finds them recorded, and the collector's, so two payments at once
        # share one hand-off (pen test, 2026-12-21).
        list(Person.objects.select_for_update().order_by("pk")
             .filter(pk__in=[x for x in (as_id(data.get("person_id")), request.person.pk) if x]))
        if data.get("join"):
            j = data["join"] if isinstance(data["join"], dict) else {}
            name = re.sub(r"\s+", " ", str(j.get("name", "")).strip())[:120]
            email = norm_email(j.get("email"))
            if len(name.split()) < 2:
                return err("Please enter their full name.", field="name")
            if not EMAIL_RE.match(email):
                return err("Please enter their email address, so they can sign in to the club app.", field="email")
            if Person.objects.filter(email=email).exists():
                return err("That email address is already on file. Find them by name instead.", 409, field="email")
            p = Person.objects.create(name=name, email=email)
            rules.apply_join_payment(p, now)
            purpose = "join"
            # The guest visit they just used isn't a guest visit anymore.
            CheckIn.objects.filter(day=rules.today(), person__isnull=True, guest_name__iexact=name).delete()
        else:
            p = Person.objects.filter(pk=as_id(data.get("person_id")), removed_on__isnull=True).first()
            if not p:
                return err("Not found.", 404)
            start = timezone.make_aware(datetime.combine(rules.today(), time.min))
            done = p.payments.filter(paid_at__gte=start).select_related("recorded_by").order_by("-paid_at").first()
            if done and data.get("again") is not True:
                how = "PayPal" if done.method not in ("cash", "check") else done.get_method_display().lower()
                by = f", by {done.recorded_by.name}" if done.recorded_by else ""
                return err(f"{p.name}'s dues were already recorded today: ${done.amount} {how}{by} at {clock(done.paid_at)}. "
                           "Recording another payment adds a second year.", 409, again=True)
            lead = rules.leader(p)
            if lead:
                return err(f"{p.name}'s membership comes with {lead.name}'s. Record the payment on {lead.first}'s record.")
            if p.lifetime:
                return err(f"{p.name} is a lifetime member and pays no dues.")
            if p.industry:
                return err(f"{p.name} is an Industry member and pays no dues.")
            rules.apply_renewal(p, now)
            purpose = "renew"
        p.save()
        paid = Payment.objects.create(person=p, purpose=purpose, amount=rules.dues(), method=method,
                                      check_number=str(data.get("check_number", "")).strip()[:20], paid_at=now,
                                      recorded_by=request.person, term_end_after=p.term_end)
        # Anyone but the Treasurer now holds dues to hand over (D29).
        h = handoffs.attach(paid, request.person)
        if h and not h.planned_on and data.get("handoff_on"):
            day = handoffs.parse_day(data["handoff_on"])
            if day:
                handoffs.set_day(h, day)
    audit(request, "sc", f"payment-{method}", p)
    if purpose == "join":
        _welcome_email(p)
    if h:
        handoffs.notify_recorded(paid, h)
    return ok({"checkin": _checkin_json(p, request), "person": brief(p),
               "handoff": handoffs.to_json(h) if h else None})


# ---------- Dues on their way to the Treasurer (DESIGN.md D29) ----------

def _may_collect(p):
    return can(p, "payments") or can(p, "door")


@require_GET
@signed_in
def handoff_list(request):
    """What I'm holding for the Treasurer, and, for the Treasurer, everything everyone is holding."""
    me = request.person
    if not _may_collect(me):
        return err("Your role doesn't include this.", 403)
    mine = handoffs.open_for(me)
    out = {"mine": handoffs.to_json(mine) if mine and mine.payments.exists() else None,
           "treasurer": handoffs.is_treasurer(me),
           "treasurers": [t.name for t in handoffs.treasurers()], "max_changes": handoffs.MAX_CHANGES}
    if out["treasurer"]:
        rows = [h for h in Handoff.objects.filter(done_at__isnull=True).select_related("collector").order_by("created_at")
                if h.payments.exists()]
        out["receiving"] = [handoffs.to_json(h) for h in rows]
        if rows:
            audit(request, "sc", "handoff-list", detail=f"{len(rows)} hand-offs")
    return ok(out)


@require_POST
@signed_in
def handoff_day(request):
    """The collector sets or changes the day they expect to hand their dues to the Treasurer."""
    me = request.person
    if not _may_collect(me):
        return err("Your role doesn't include this.", 403)
    h = handoffs.open_for(me)
    if not h or not h.payments.exists():
        return err("You're not holding any dues for the Treasurer.", 404)
    day = handoffs.parse_day(body(request).get("on"))
    if not day:
        return err(f"Please choose a day from today to {handoffs.MAX_AHEAD} days from now.", field="on")
    before = h.planned_on
    problem = handoffs.set_day(h, day)
    if problem:
        return err(problem, 409)
    if h.planned_on != before:
        audit(request, "sc", "handoff-day", me, detail=f"{before or 'none'} to {day}")
        handoffs.notify_day(h)
    return ok({"mine": handoffs.to_json(h)})


@require_POST
@signed_in
def handoff_received(request, pk):
    """The Treasurer has the money and has deposited it: the reminders stop."""
    me = request.person
    if not handoffs.is_treasurer(me):
        return err("Only the Treasurer marks dues received.", 403)
    with transaction.atomic():
        h = Handoff.objects.select_for_update().filter(pk=pk, done_at__isnull=True).first()
        if not h:
            return err("Not found, or already marked received.", 404)
        h.done_at, h.done_by = timezone.now(), me
        h.save(update_fields=["done_at", "done_by"])
    audit(request, "sc", "handoff-received", h.collector, detail=f"${handoffs.total(h):.2f}")
    handoffs.notify_done(h)
    return ok({})


def _welcome_email(p):
    try:
        token, code = issue(p, p.email, "self", "profile", life=timedelta(days=settings.OFFICER_LINK_DAYS))
        nxt = f"Your membership runs through {p.term_end:%B} {p.term_end.day}, {p.term_end.year}."
        from ..auth_views import link_url
        mail.send(p.email, "Welcome to the Arizona Audio/Video Club", mail.Letter(p.first)
                  .p(f"Thank you for joining {rules.day_part()}.").p(nxt)
                  .p("The club app shows your club card for the door. To open it on your phone, tap the button. "
                     "Or, on the app's Sign in screen, tap \"I already have a code\" and type this code.")
                  .code(code).button("Open the club app", link_url(token))
                  .small("The code and the button work once, for 7 days."))
    except mail.MailError:
        pass


@require_GET
@needs("payments")
def payments(request):
    day = rules.today()
    # A range in the club's time zone, not paid_at__date: on MariaDB that lookup needs the
    # server's time zone tables, and without them it silently matches nothing.
    start = timezone.make_aware(datetime.combine(day, time.min))
    rows = (Payment.objects.filter(paid_at__gte=start, paid_at__lt=start + timedelta(days=1))
            .select_related("person", "recorded_by").order_by("-paid_at"))
    pending = Checkout.unfinished().select_related("person").order_by("pending_since", "capture_started")
    audit(request, "sc", "payments-list", detail=day.isoformat())
    return ok({"payments": [{"name": x.person.name, "purpose": x.purpose, "method": x.method, "amount": str(x.amount),
                             "check_number": x.check_number, "at": clock(x.paid_at),
                             "by": x.recorded_by.name if x.recorded_by else "PayPal"} for x in rows],
               # Bank payments PayPal is still holding, and payments it hasn't answered about ("checking").
               # Both finish by themselves.
               "pending": [{"name": c.join_data["name"] if c.purpose == "join" else c.person.name, "purpose": c.purpose,
                            "amount": str(c.amount), "since": timezone.localtime(c.since).date().isoformat(),
                            "checking": not c.pending_since}
                           for c in pending]})
