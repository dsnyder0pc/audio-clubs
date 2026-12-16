"""SC app: running the club, including acting on other people's records.
Every view of member information is written to the audit log."""
import re
from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from . import geo, handoffs, mail, newsletter, paypal, phones, portraits, rules
from .auth_views import EMAIL_RE, issue, norm_email, signin_email
from .member_views import INTERESTS, _clean_addresses, _clean_interests
from .models import (AuditEntry, Checkout, CheckIn, Handoff, Met, Newsletter, OutboxEmail, Payment, Person, Role, Setting, SignIn,
                     WelcomeCall, new_card_token)
from .util import CAN, SC_ROLES, as_id, audit, body, can, err, needs, ok, signed_in

TOKEN_RE = re.compile(r"([A-Z0-9]{4}-[A-Z0-9]{4})\s*$", re.I)


def clock(dt):
    t = timezone.localtime(dt)
    return f"{t:%I:%M %p}".lstrip("0")


def brief(p):
    """Names and status only: what a greeter may see. A portrait goes with the name (DESIGN.md D27)."""
    return {"id": p.pk, "name": p.name, "membership": rules.summary(p),
            "portrait": (p.portrait or None) if not p.removed_on else None}


def full(p):
    return {**brief(p), "email": p.inbox, "shares_email": p.shares_email, "phone": p.phone, "texts": p.texts,
            "interests": p.interests,
            "system_note": p.system_note, "since": p.member_since, "auto_renew": p.auto_renew}


@require_GET
@signed_in
def sc_me(request):
    p = request.person
    roles = p.roles_now()
    return ok({"name": p.name, "first": p.first, "roles": roles,
               "can": {area: can(p, area) for area in CAN},
               "today": rules.today().isoformat(), "dues": str(rules.dues()), "poc": settings.POC,
               "renew_window": settings.RENEW_WINDOW_DAYS,
               "real_members": settings.POC and bool(settings.MAIL_ONLY_TO),
               "paypal": paypal.mode(), "paypal_configured": paypal.configured_mode(),
               "mail": mail.health() if can(p, "links") else None, "checked_in_at": _my_checkin(p)})


def _my_checkin(p):
    c = CheckIn.objects.filter(day=rules.today(), person=p).first()
    return clock(c.at) if c else None


# ---------- Door ----------

def _bank_pending(p=None, email=None):
    """A bank payment PayPal is still holding for this member (or this joiner's email), or None."""
    qs = Checkout.waiting()
    c = (qs.filter(person=p) if p else qs.filter(purpose="join", join_data__email=email)).order_by("pending_since").first()
    return c


def _pending_text(name, c):
    d = timezone.localtime(c.pending_since).date()
    return (f"PayPal is still processing a bank payment from {name}, made {d:%B} {d.day}. It finishes by itself "
            "in a few business days, so please don't take another payment. Let them in.")


def _checkin_json(p, request):
    today = rules.today()
    v = rules.door_verdict(p)
    if _bank_pending(p) and not p.lifetime:
        # They've paid; the bank just hasn't cleared. In, with nothing to collect (qa-test 2026-12-09).
        v = {"tone": "ok", "enter": True, "renew": None, "pending": True}
    existing = CheckIn.objects.filter(day=today, person=p).first()
    welcomed_now = False
    if v["enter"] and not existing:
        c = CheckIn.objects.create(person=p, kind="member", by=request.person)
        at, already, cid = c.at, False, c.pk
        # A greeter has met them, so the club has welcomed them (D19). Only someone else's check-in counts.
        if request.person.pk != p.pk:
            w = rules.welcome(p, today)
            if w:
                w.save(update_fields=["awaiting_welcome", "approved_on"])
                audit(request, "sc", "welcomed-at-door", w, detail=f"check-in {c.pk}")
                welcomed_now = True
    else:
        at, already, cid = (existing.at if existing else None), bool(existing), (existing.pk if existing else None)
    return {"person": brief(p), "verdict": v, "checked_in_at": clock(at) if at else None, "already": already,
            "checkin_id": cid, "welcomed_now": welcomed_now}


@require_POST
@needs("door")
def checkin(request):
    data = body(request)
    p = None
    if data.get("code"):
        m = TOKEN_RE.search(str(data["code"]))
        p = Person.objects.filter(card_token=m.group(1).upper(), removed_on__isnull=True).first() if m else None
        if not p:
            audit(request, "sc", "door-scan-unknown", detail=str(data["code"])[-20:])
            return ok({"unknown": True})
    elif data.get("person_id"):
        p = Person.objects.filter(pk=as_id(data["person_id"]), removed_on__isnull=True).first()
    if not p:
        return err("Not found.", 404)
    audit(request, "sc", "door-checkin", p)
    return ok(_checkin_json(p, request))


@require_POST
@signed_in
def checkin_me(request):
    """Any SC member can check themselves in, whatever their role: the greeter
    is busy checking in everyone else, and welcome callers have no Door tab."""
    p = request.person
    if not set(p.roles_now()) & SC_ROLES:
        return err("Your role doesn't include this.", 403)
    audit(request, "sc", "door-checkin-self", p)
    return ok(_checkin_json(p, request))


@require_POST
@needs("door")
def checkin_undo(request, pk):
    """Take back a check-in made by mistake, such as a click on the wrong name (owner, 2026-12-15).
    Only today's: an earlier day's list is a record of who came. The audit log keeps both entries."""
    c = CheckIn.objects.filter(pk=pk, day=rules.today()).select_related("person").first()
    if not c:
        return err("That check-in isn't on today's list.", 404)
    audit(request, "sc", "door-checkin-undo", c.person, detail="" if c.person else c.guest_name[:60])
    with transaction.atomic():
        _unwelcome(request, c)
        c.delete()
    return ok({"undone": True})


def _unwelcome(request, c):
    """If this check-in was what welcomed them (D19), a mistaken one takes the welcome back too, so a
    wrong click never shows members' names to someone nobody has met. A welcome call since then stands."""
    given = AuditEntry.objects.filter(action="welcomed-at-door", detail=f"check-in {c.pk}").first()
    w = given.subject if given else None
    if not w or w.awaiting_welcome or WelcomeCall.objects.filter(person=w, outcome=TALKED, at__gte=given.at).exists():
        return
    w.awaiting_welcome, w.approved_on = True, None
    w.save(update_fields=["awaiting_welcome", "approved_on"])
    audit(request, "sc", "welcome-undone", w, detail="the check-in that welcomed them was undone")


@require_GET
@needs("door")
def search(request):
    q = request.GET.get("q", "").strip()
    words = [w for w in q.split() if w]
    if not words:
        return ok({"people": []})
    qs = Person.objects.filter(removed_on__isnull=True)
    for w in words:
        qs = qs.filter(Q(name__iregex=rf"(^|\s){re.escape(w)}") | Q(nickname__istartswith=w))
    people = list(qs[:8])
    audit(request, "sc", "search", detail=q[:60])
    return ok({"people": [brief(p) for p in people]})


@require_GET
@needs("door")
def checkins(request):
    rows = CheckIn.objects.filter(day=rules.today()).select_related("person").order_by("-at")
    return ok({"checkins": [{"id": c.pk, "name": c.person.name if c.person else c.guest_name, "at": clock(c.at),
                             "hour": timezone.localtime(c.at).hour,
                             "portrait": brief(c.person)["portrait"] if c.person else None,
                             "tag": "" if c.kind == "member" else c.get_kind_display()} for c in rows],
               "mine": next((clock(c.at) for c in rows if c.person_id == request.person.pk), None)})


def _norm(s):
    return re.sub(r"[^a-z@.]+", " ", (s or "").lower()).strip()


@require_POST
@needs("door")
def guest(request):
    data = body(request)
    name = re.sub(r"\s+", " ", str(data.get("name", "")).strip())[:120]
    email = norm_email(data.get("email"))
    kind = "speaker" if data.get("kind") == "speaker" else "guest"
    if not name:
        return err("Please enter their name.", field="name")
    # Already on file? Then they're a member (or a lapsed one), not a guest.
    match = Person.objects.filter(email=email).first() if email else None
    if not match:
        match = next((p for p in Person.objects.filter(name__iexact=name)), None)
    if match and match.removed_on:
        # Off the roster (D26): not a guest's free visit, and not the greeter's call to make.
        audit(request, "sc", "door-checkin-removed", match)
        return err(f"{match.name if not match.erased else name} was a member, and their membership has ended. "
                   "Please ask an officer.", 409)
    if match:
        audit(request, "sc", "door-checkin", match, "via someone new")
        return ok({"member": _checkin_json(match, request)})
    today = rules.today()
    tonight = CheckIn.objects.filter(day=today, person__isnull=True).filter(
        Q(guest_name__iexact=name) | (Q(guest_email=email) if email else Q(pk__in=[]))).first()
    if tonight:
        return ok({"kind": tonight.kind, "name": name, "already": clock(tonight.at), "checkin_id": tonight.pk})
    if kind == "guest":
        before = CheckIn.objects.filter(kind="guest", person__isnull=True).exclude(day=today).filter(
            Q(guest_name__iexact=name) | (Q(guest_email=email) if email else Q(pk__in=[]))).order_by("day").first()
        if before:
            return ok({"kind": "guest-again", "name": name, "email": email, "first_visit": before.day.isoformat()})
    c = CheckIn.objects.create(kind=kind, guest_name=name, guest_email=email, by=request.person)
    return ok({"kind": kind, "name": name, "email": email, "at": clock(c.at), "checkin_id": c.pk})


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
        start = timezone.make_aware(datetime.combine(rules.today(), time.min))
        done = who and who.payments.filter(paid_at__gte=start).select_related("recorded_by").order_by("-paid_at").first()
        if done and data.get("again") is not True:
            how = "PayPal" if done.method not in ("cash", "check") else done.get_method_display().lower()
            by = f", by {done.recorded_by.name}" if done.recorded_by else ""
            return err(f"{who.name}'s dues were already recorded today: ${done.amount} {how}{by} at {clock(done.paid_at)}. "
                       "Recording another payment adds a second year.", 409, again=True)
    now = timezone.now()
    with transaction.atomic():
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
            p = Person.objects.select_for_update().filter(pk=as_id(data.get("person_id")), removed_on__isnull=True).first()
            if not p:
                return err("Not found.", 404)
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
        from .auth_views import link_url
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
    pending = Checkout.waiting().select_related("person").order_by("pending_since")
    audit(request, "sc", "payments-list", detail=day.isoformat())
    return ok({"payments": [{"name": x.person.name, "purpose": x.purpose, "method": x.method, "amount": str(x.amount),
                             "check_number": x.check_number, "at": clock(x.paid_at),
                             "by": x.recorded_by.name if x.recorded_by else "PayPal"} for x in rows],
               # Bank payments PayPal is still holding. They finish by themselves when they clear.
               "pending": [{"name": c.join_data["name"] if c.purpose == "join" else c.person.name, "purpose": c.purpose,
                            "amount": str(c.amount), "since": timezone.localtime(c.pending_since).date().isoformat()}
                           for c in pending]})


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


# ---------- Members ----------

@require_GET
@needs("members")
def people(request):
    status = request.GET.get("status", "")
    q = request.GET.get("q", "").strip()
    # Erased test or duplicate records are gone for good; others taken off the roster have their own filter (D26).
    qs = Person.objects.exclude(removed_reason="duplicate")
    for w in q.split():
        qs = qs.filter(Q(name__iregex=rf"(^|\s){re.escape(w)}") | Q(nickname__istartswith=w))
    everyone = list(qs)
    # Each person in one filter (D36): a household member in good standing is under Household,
    # not their leader's status, so the filters add up to the total.
    kind = lambda p: "household" if rules.leader(p) and rules.status(p) in rules.MEMBER else rules.status(p)
    counts = {}
    for p in everyone:
        counts[kind(p)] = counts.get(kind(p), 0) + 1
    shown = [p for p in everyone if q or kind(p) == status]
    shown.sort(key=lambda p: (p.term_end or rules.today(), p.name))
    audit(request, "sc", "members-list", detail=(q or status)[:60])
    # The club's count, from everyone whatever the search says, for "How many members do we have?"
    totals = rules.member_totals(Person.objects.filter(removed_on__isnull=True).select_related("household_of"))
    return ok({"counts": counts, "totals": totals, "people": [brief(p) for p in shown[:200]]})


@require_GET
@needs("members")
def person(request, pk):
    p = Person.objects.filter(pk=pk).first()
    if not p:
        return err("Not found.", 404)
    audit(request, "sc", "member-view", p)
    return ok({"person": _record(request, p)})


def _household(p):
    lead = rules.leader(p)
    if lead:
        return {"leader": brief(lead)}
    return {"members": [brief(h) for h in p.household.order_by("name")]}


def _record(request, p):
    """A member's record as the SC app shows it; with the edit role, also what officers edit."""
    out = {**full(p), "household": _household(p),
           "can_picture": portraits.keeper(request.person) and not p.removed_on}
    if can(request.person, "edit"):
        labels = dict(Role.ROLES)
        out["edit"] = {
            "self": p.pk == request.person.pk, "nickname": p.nickname, "addresses": p.addresses,
            "since": p.member_since, "term_end": p.term_end.isoformat() if p.term_end else "",
            "lifetime": p.lifetime, "industry": p.industry, "awaiting_welcome": p.awaiting_welcome, "interest_choices": list(INTERESTS),
            "reasons": [{"key": k, "label": v} for k, v in Person.REMOVED_REASONS],
            "admin": "admin" in p.roles_now(), "leads": p.household.filter(removed_on__isnull=True).exists(),
            "roles": [{"id": r.pk, "role": r.role, "label": labels.get(r.role, r.role), "fixed": r.role == "admin"}
                      for r in _active_roles().filter(person=p)],
        }
    return out


def _addr_line(a):
    return ", ".join(x for x in [a.get("line1"), a.get("line2"), a.get("city"),
                                 " ".join(y for y in [a.get("state"), a.get("zip")] if y)] if x)


def _map_json(p):
    a = geo.arizona_address(p) or {}
    return {"id": p.pk, "name": p.name, "address": _addr_line(a), "status": geo.home_status(p),
            "manual": p.home_manual}


@require_GET
@needs("edit")
def map_checks(request):
    """Arizona addresses the map couldn't place, for an officer to place by hand (DESIGN.md D13).
    A member's address is always kept; only their drive times wait for this."""
    flagged = [p for p in Person.objects.filter(removed_on__isnull=True).order_by("name") if geo.needs_checking(p)]
    audit(request, "sc", "map-checks", detail=f"{len(flagged)} flagged")
    return ok({"people": [_map_json(p) for p in flagged]})


@require_POST
@needs("edit")
def map_point(request, pk):
    """Place a member's Arizona home by hand ({"point": "33.63, -112.24"}), or look it up
    again ({"again": true}) after the address was corrected."""
    p = Person.objects.filter(pk=pk).first()
    if not p:
        return err("Not found.", 404)
    if not geo.arizona_address(p):
        return err("This member has no Arizona address on file.")
    data = body(request)
    if data.get("again") is True:
        p.home_key, p.home_manual = "", False
        geo.refresh_home(p)
        audit(request, "sc", "map-lookup", p, detail=geo.home_status(p) or "")
        return ok({"person": _map_json(p)})
    point = geo.parse_point(data.get("point"))
    if not point:
        return err("Paste the two numbers from the map, like 33.6375, -112.2401. They must be in Arizona.")
    geo.set_point(p, point)
    audit(request, "sc", "map-point", p, detail="placed by hand")
    return ok({"person": _map_json(p)})


@require_POST
@needs("edit")
def person_edit(request, pk):
    """An officer corrects a member's record. Officers change their own details in the
    Members app, and their own status never: another officer has to (DESIGN.md D7)."""
    p = Person.objects.filter(pk=pk).first()
    if not p:
        return err("Not found.", 404)
    if p.pk == request.person.pk:
        return err("Change your own details in the Members app. Another officer has to change your status or roles.", 403)
    if p.removed_on:
        return err(OFF_ROSTER, 409)
    data = body(request)
    changes, notes = {}, []
    if "name" in data:
        name = re.sub(r"\s+", " ", str(data.get("name") or "").strip())[:120]
        if len(name) < 2:
            return err("Please enter their full name.")
        changes["name"] = name
    if "nickname" in data:
        changes["nickname"] = str(data.get("nickname") or "").strip()[:60]
    if "email" in data:
        email = norm_email(data.get("email"))
        if not EMAIL_RE.match(email):
            return err("Please enter a valid email address.")
        if p.shares_email and email == p.inbox:
            pass  # still the leader's address they share (D25): nothing changed
        elif Person.objects.filter(email=email).exclude(pk=p.pk).exists():
            return err("Another member already uses that email address.")
        else:
            changes["email"] = email
    if "phone" in data:
        changes["phone"] = phones.tidy(data.get("phone"))
        if changes["phone"] is None:
            return err(phones.PROBLEM)
    if "texts" in data:
        # "Their phone can get texts" (D34) is the member's to say on Profile. Only the Site admin may
        # set it for them, to start members off who already text with club members (owner, 2026-12-16).
        if "admin" not in request.person.roles_now():
            return err("Only the Site admin can change this. Members change it on their Profile.", 403)
        if not isinstance(data.get("texts"), bool):
            return err("Can get texts should be on or off.")
        if data["texts"] and not changes.get("phone", p.phone):
            return err("Add their phone number first.")
        changes["texts"] = data["texts"]
    if "phone" in changes and not changes["phone"]:
        changes["texts"] = False  # no number, nothing to text
    if "addresses" in data:
        changes["addresses"] = _clean_addresses(data.get("addresses"))
    if "since" in data:
        since = data.get("since")
        if since in (None, ""):
            changes["member_since"] = None
        elif isinstance(since, int) and not isinstance(since, bool) and 1970 <= since <= rules.today().year + 1:
            changes["member_since"] = since
        elif isinstance(since, str) and since.isdigit() and 1970 <= int(since) <= rules.today().year + 1:
            changes["member_since"] = int(since)
        else:
            return err("Member since should be a year, like 2019.")
    if "term_end" in data:
        raw = data.get("term_end")
        if raw in (None, ""):
            changes["term_end"] = None
        else:
            try:
                changes["term_end"] = date.fromisoformat(str(raw)[:10])
            except ValueError:
                return err("Please pick a date for Member through.")
            if not date(2000, 1, 1) <= changes["term_end"] <= rules.today().replace(year=rules.today().year + 5):
                return err("Member through should be within the next five years.")
    if "lifetime" in data:
        if not isinstance(data.get("lifetime"), bool):
            return err("Lifetime should be on or off.")
        changes["lifetime"] = data["lifetime"]
    if "industry" in data:
        # Bestowed by the Steering Committee (bylaws, Chapter 4; D36). No dues, no vote, never expires.
        if not isinstance(data.get("industry"), bool):
            return err("Industry should be on or off.")
        changes["industry"] = data["industry"]
    # Lifetime and Industry are separate classes of membership (bylaws, Chapter 4), so never both
    # (D36): turning one on turns the other off.
    if changes.get("lifetime") and changes.get("industry"):
        return err("A member can be Lifetime or Industry, not both.")
    if changes.get("lifetime"):
        changes["industry"] = False
    elif changes.get("industry"):
        changes["lifetime"] = False
    if "interests" in data:
        # Picked from the fixed list only (owner, 2026-12-13). Sharing choices stay the member's own.
        if not isinstance(data.get("interests"), list):
            return err("Interests should be a list.")
        changes["interests"] = _clean_interests(data["interests"])
    for field, value in changes.items():
        old = getattr(p, field)
        # Compare like with like: the form sends every field back, and a stored address may
        # lack some (an empty season), so only a real edit counts and is logged (owner, 2026-12-13).
        same = _clean_addresses(old) == value if field == "addresses" else (old or None) == (value or None)
        if same:
            continue
        setattr(p, field, value)
        label = field.replace("_", " ")
        if field == "interests":
            added = [i for i in value if i not in old]
            gone = [i for i in old if i not in value]
            notes.append("interests: " + "; ".join(x for x in (
                f"added {', '.join(added)}" if added else "", f"removed {', '.join(gone)}" if gone else "") if x)
                if added or gone else "interests: reordered")
        elif field in ("term_end", "lifetime", "industry", "member_since", "name", "texts"):
            notes.append(f"{label}: {old if old not in (None, '') else 'none'} to {value if value not in (None, '') else 'none'}")
        else:
            notes.append(label)
    if notes:
        p.save()
        geo.refresh_home(p)
        audit(request, "sc", "member-edit", p, detail="; ".join(notes)[:200])
    # The whole record back, so the page redraws without opening it again (which is logged).
    return ok({"person": _record(request, p), "changed": len(notes)})


# ---------- Off the roster (DESIGN.md D26) ----------

OFF_ROSTER = "They're off the roster. Put them back on it first."
REASONS = dict(Person.REMOVED_REASONS)


PORTRAIT_ROLE_ONLY = "Only the club member who makes the portraits can add or take them down."


@require_POST
@signed_in
def person_portrait(request, pk):
    """The PORTRAIT_ROLE holder (the Secretary for now) adds or replaces a member's portrait
    (multipart: file), once the member has approved the drawing (DESIGN.md D27). No other role may,
    and members never change their own. The picture is checked, re-encoded and resized here."""
    if not portraits.keeper(request.person):
        return err(PORTRAIT_ROLE_ONLY, 403)
    p = Person.objects.filter(pk=pk).first()
    if not p:
        return err("Not found.", 404)
    if p.removed_on:
        return err(OFF_ROSTER, 409)
    f = request.FILES.get("file")
    if not f:
        return err("Please choose the picture.")
    had = bool(p.portrait)
    try:
        portraits.store(p, f)
    except portraits.NotAPicture as e:
        return err(str(e))
    audit(request, "sc", "member-edit", p, detail="picture replaced" if had else "picture added")
    return ok({"person": _record(request, p)})


@require_POST
@signed_in
def person_portrait_remove(request, pk):
    if not portraits.keeper(request.person):
        return err(PORTRAIT_ROLE_ONLY, 403)
    p = Person.objects.filter(pk=pk).first()
    if not p:
        return err("Not found.", 404)
    if p.removed_on:
        return err(OFF_ROSTER, 409)
    if p.portrait:
        portraits.remove(p)
        audit(request, "sc", "member-edit", p, detail="picture removed")
    return ok({"person": _record(request, p)})


@require_POST
@needs("edit")
def person_remove(request, pk):
    """Take someone off the roster: moved away, died, left, removed by the SC, or a test or duplicate
    record. Payments and the audit log keep pointing at the record, so it is never deleted; the person
    disappears from every list, is signed out, and their card stops working. A test or duplicate
    record also has its details erased, and can't be put back."""
    p = Person.objects.filter(pk=pk).first()
    if not p:
        return err("Not found.", 404)
    if p.pk == request.person.pk:
        return err("Another officer has to take you off the roster.", 403)
    if p.removed_on:
        return err(f"{p.name} is already off the roster.", 409)
    data = body(request)
    reason = data.get("reason")
    if not isinstance(reason, str) or reason not in REASONS:
        return err("Please pick a reason.")
    note = re.sub(r"\s+", " ", str(data.get("note") or "").strip())[:200]
    if reason == "other" and not note:
        return err("Please say why, in a few words.", field="note")
    if "admin" in p.roles_now():
        return err(f"{p.name} has the Site admin role, which only the server can end.", 403)
    if p.household.filter(removed_on__isnull=True).exists():
        return err(f"{p.name} leads a household. Make someone else its leader first (open their record, "
                   "Household), or take its members out.", 409)
    if _bank_pending(p):
        return err(f"PayPal is still processing a bank payment from {p.name}. Wait until it finishes, "
                   "in a few business days.", 409)
    today = rules.today()
    name = p.name
    with transaction.atomic():
        ended = list(_active_roles().filter(person=p).values_list("role", flat=True))
        _active_roles().filter(person=p).update(end=today - timedelta(days=1))
        Role.objects.filter(person=p, start__gt=today).delete()
        p.passkeys.all().delete()
        SignIn.objects.filter(person=p, used_at__isnull=True).update(replaced=True)
        p.card_token = new_card_token()  # the old card's QR code no longer finds anyone
        p.auto_renew = False
        p.household_of = None
        p.removed_on, p.removed_reason, p.removed_note, p.removed_by = today, reason, note, request.person
        if reason == "duplicate":
            p.name, p.nickname, p.email, p.phone, p.texts = "Removed record", "", None, "", False
            p.addresses, p.interests, p.sharing, p.system_note, p.sheet_row = [], [], {}, "", {}
            p.home_lat = p.home_lon = None
            p.home_key, p.home_manual = "", False
        p.save()
    if reason == "duplicate" and p.portrait:
        portraits.remove(p)  # erased with the rest of their details
    if reason == "duplicate":
        # Their notes and what they shared one to one, and anyone's about them (D28, D33).
        Met.objects.filter(Q(owner=p) | Q(person=p)).delete()
    for role in ended:
        audit(request, "sc", "role-end", p, detail=role)
    audit(request, "sc", "member-remove", p,
          detail="; ".join(x for x in [REASONS[reason], f"was {name}" if reason == "duplicate" else "", note] if x))
    return ok({"person": _record(request, p)})


@require_POST
@needs("edit")
def person_restore(request, pk):
    """Put someone back on the roster: their membership dates are as they were."""
    p = Person.objects.filter(pk=pk).first()
    if not p:
        return err("Not found.", 404)
    if not p.removed_on:
        return err(f"{p.name} is on the roster.", 409)
    if p.erased:
        return err("This record's details were erased, so it can't be put back. Add them again as a new member.", 409)
    p.removed_on, p.removed_reason, p.removed_note, p.removed_by = None, "", "", None
    p.save()
    audit(request, "sc", "member-restore", p)
    return ok({"person": _record(request, p)})


@require_POST
@needs("links")
def send_link(request):
    data = body(request)
    p = Person.objects.filter(pk=as_id(data.get("person_id"))).first()
    if not p:
        return err("Not found.", 404)
    if p.removed_on:
        return err(OFF_ROSTER, 409)
    purpose = "renew" if data.get("purpose") == "renew" else ""
    if not mail.allowed(p.inbox):
        return err(f"Not sent. This test site emails only its testers, and {p.name} isn't one.", 409)
    token, code = issue(p, p.inbox, "officer", purpose, issued_by=request.person)
    try:
        signin_email(p, token, code, "officer", request.person, purpose)
    except mail.MailError:
        return err("Club email didn't send. Check the email connection, then try again.", 503)
    audit(request, "sc", "send-link", p, purpose)
    return ok({"sent_to": p.inbox, "days": settings.OFFICER_LINK_DAYS})


# ---------- Audit log review ----------

def _audit_text(e):
    who, whom = (e.actor.name if e.actor else "Someone"), (e.subject.name if e.subject else "")
    role = dict(Role.ROLES).get(e.detail, e.detail)
    if e.action == "role-grant":
        return f"{who} gave {whom} the {role} role", ""
    if e.action == "role-end":
        return f"{who} ended {whom}'s {role} role", ""
    if e.action == "member-edit":
        return f"{who} changed {whom}'s record", e.detail
    # Plain sentences for the rest, now that views and check-ins have their own filters.
    said = {
        "member-view": f"{who} opened {whom}'s record",
        "members-list": f"{who} opened the members list",
        "search": f"{who} searched the members list",
        "welcome-list": f"{who} opened the welcome call list",
        "payments-list": f"{who} opened the payments list",
        "map-checks": f"{who} opened the addresses to check on the map",
        "audit-view": f"{who} opened the audit log",
        "finder": f"{who} looked at the Members tab",
        "met-scan": f"{who} scanned {whom}'s club card",
        "handoff-list": f"{who} opened the dues waiting to reach the Treasurer",
        "handoff-day": f"{who} set the day to hand their collected dues to the Treasurer",
        "handoff-received": f"{who} marked the dues {whom} collected as received and deposited",
        "handoff-reminders": "The app sent the morning's reminders about dues for the Treasurer",
        "met-list": f"{who} looked at the people they've met",
        "met-scan-unknown": f"{who} scanned a card that isn't current",
        "door-scan-unknown": f"{who} scanned a card the app didn't recognize",
        "door-checkin": f"{who} checked {whom} in at the door",
        "door-checkin-self": f"{who} checked in at the door",
        "door-checkin-undo": f"{who} undid the check-in of {whom or e.detail or 'a guest'} at the door",
        "welcome-call": f"{who} logged a welcome call with {whom}",
        "approve": f"{who} marked {whom} as welcomed without a call",
        "welcomed-at-door": f"{who} welcomed {whom} by checking them in at the door",
        "welcome-undone": f"{who} took back {whom}'s welcome with the check-in that gave it",
        "send-link": f"{who} emailed {whom} a sign-in link",
        "map-lookup": f"{who} looked up {whom}'s address on the map again",
        "map-point": f"{who} placed {whom}'s home on the map",
        "newsletter-upload": f"{who} uploaded a newsletter",
        "newsletter-send-now": f"{who} sent a newsletter",
        "newsletter-remove": f"{who} removed a newsletter",
        "email-changed": f"{who} changed their own email address",
        "household-add": f"{who} added {whom} to their household",
        "household-remove": f"{who} removed {whom} from their household",
        "household-change": f"{who} changed {whom}'s household",
        "member-remove": f"{who} took {whom} off the roster",
        "member-restore": f"{who} put {whom} back on the roster",
        "door-checkin-removed": f"{who} looked for {whom} at the door, who is off the roster",
    }.get(e.action)
    if said and (whom or "{whom}" not in said):
        detail = {"send-link": "for renewing" if e.detail == "renew" else "", "door-scan-unknown": "", "door-checkin-undo": ""}.get(e.action, e.detail)
        return said, detail
    return f"{who}: {e.action.replace('-', ' ')}{', ' + whom if whom else ''}", e.detail


# Looking at member information, as opposed to changing anything or sending anything.
AUDIT_VIEWS = {"member-view", "members-list", "search", "welcome-list", "payments-list", "map-checks",
               "audit-view", "finder", "door-scan-unknown", "met-scan", "met-list", "met-scan-unknown", "handoff-list"}
AUDIT_CHECKINS = {"door-checkin", "door-checkin-self", "door-checkin-undo"}
AUDIT_FILTERS = {"changes": None, "views": AUDIT_VIEWS, "checkins": AUDIT_CHECKINS, "roles": {"role-grant", "role-end"}}


@require_GET
@needs("audit")
def audit_log(request):
    count, broken, _ = AuditEntry.verify_chain()
    qs = AuditEntry.objects.select_related("actor", "subject").order_by("-id")
    # Filters, picked one at a time as on the Members tab (owner, 2026-12-13). Changes is whatever
    # isn't a look or a check-in, so a new kind of entry always shows up somewhere useful.
    only = request.GET.get("only", "")
    only = only if only in AUDIT_FILTERS else ""
    if only == "changes":
        qs = qs.exclude(action__in=AUDIT_VIEWS | AUDIT_CHECKINS)
    elif only:
        qs = qs.filter(action__in=AUDIT_FILTERS[only])
    audit(request, "sc", "audit-view", detail=only or "everything")
    entries = []
    for e in qs[:100]:
        text, detail = _audit_text(e)
        t = timezone.localtime(e.at)
        entries.append({"at": f"{t:%b} {t.day}, {clock(t)}", "text": text,
                        "detail": detail, "ip": e.ip})
    return ok({"count": count, "chain_ok": broken is None, "broken_at": broken, "entries": entries, "filter": only,
               "matched": qs.count()})


# ---------- Roles (club officers only, DESIGN.md D7) ----------

# The Site admin role is granted only on the server (grant_role), never here.
ASSIGNABLE = [(k, label) for k, label in Role.ROLES if k != "admin"]
SELF_CHANGE = "Another officer has to change your own roles. That way no one can give themselves more access."


def _active_roles():
    today = rules.today()
    return (Role.objects.filter(start__lte=today).filter(Q(end__isnull=True) | Q(end__gte=today))
            .select_related("person").order_by("person__name", "role"))


@require_GET
@needs("roles")
def roles(request):
    labels = dict(Role.ROLES)
    return ok({"roles": [{"key": k, "label": label} for k, label in ASSIGNABLE],
               "holders": [{"id": r.pk, "person_id": r.person_id, "name": r.person.name, "role": r.role,
                            "portrait": brief(r.person)["portrait"],
                            "label": labels.get(r.role, r.role), "since": r.start.strftime("%b %-d, %Y"),
                            "mine": r.person_id == request.person.pk, "fixed": r.role == "admin"}
                           for r in _active_roles()]})


@require_POST
@needs("roles")
def role_grant(request):
    data = body(request)
    role = data.get("role")
    if not isinstance(role, str) or role not in dict(ASSIGNABLE):
        return err("Please pick a role.")
    p = Person.objects.filter(pk=as_id(data.get("person_id"))).first()
    if not p:
        return err("Not found.", 404)
    if p.pk == request.person.pk:
        return err(SELF_CHANGE, 403)
    if p.removed_on:
        return err(OFF_ROSTER, 409)
    if role not in p.roles_now():
        Role.objects.create(person=p, role=role, start=rules.today())
        audit(request, "sc", "role-grant", p, detail=role)
    return ok({"name": p.name, "roles": p.roles_now()})


@require_POST
@needs("roles")
def role_end(request):
    r = _active_roles().filter(pk=as_id(body(request).get("id"))).first()
    if not r or r.role == "admin":
        return err("Not found.", 404)
    if r.person_id == request.person.pk:
        return err(SELF_CHANGE, 403)
    # Access ends now, not at midnight: an active role is one whose end is today or later.
    r.end = rules.today() - timedelta(days=1)
    r.save(update_fields=["end"])
    audit(request, "sc", "role-end", r.person, detail=r.role)
    return ok({"name": r.person.name, "roles": r.person.roles_now()})


# ---------- Proof-of-concept tools (POC=1 only) ----------

def _poc(view):
    def wrapper(request, *a, **kw):
        if not settings.POC:
            return err("Not available.", 404)
        return view(request, *a, **kw)
    wrapper.__name__ = view.__name__
    return wrapper


@require_GET
@_poc
@needs("poc")
def outbox(request):
    rows = OutboxEmail.objects.order_by("-id")[:30]
    return ok({"backend": settings.MAIL_BACKEND, "emails": [
        {"to": m.to, "subject": m.subject, "body": m.body, "status": m.status, "error": m.error,
         "at": timezone.localtime(m.created).strftime("%b %d, %I:%M %p")} for m in rows]})


@require_POST
@_poc
@needs("poc")
def set_pretend_pay(request):
    if paypal.configured_mode() != "sandbox":
        return err("This switch works only when the PayPal sandbox is connected.")
    on = bool(body(request).get("on"))
    Setting.objects.update_or_create(key="pay_pretend", defaults={"value": on})
    return ok({"paypal": paypal.mode()})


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


# ---------- Households, for officers (DESIGN.md D25) ----------

@require_POST
@needs("edit")
def person_household(request, pk):
    """Put a member in someone's household, take them out of one, or make them its leader."""
    p = Person.objects.filter(pk=pk).first()
    if not p:
        return err("Not found.", 404)
    if p.pk == request.person.pk:
        return err("Another officer has to change your own household.", 403)
    if p.removed_on:
        return err(OFF_ROSTER, 409)
    data = body(request)
    lead = rules.leader(p)
    own = (f"{p.name} uses {lead.first if lead else 'their leader'}'s email address. Give them their own first "
           f"(Contact info, Edit), so they can still sign in.")
    if p.shares_email and (data.get("make_leader") or data.get("leader_id") in (None, "")):
        return err(own)
    if data.get("make_leader"):
        if not lead:
            return err(f"{p.name} isn't part of a household.")
        if lead.lifetime or lead.industry:
            return err(f"{lead.name}'s {'lifetime' if lead.lifetime else 'Industry'} membership belongs to them. Ask the Steering Committee how to carry it on.")
        with transaction.atomic():
            for h in list(lead.household.exclude(pk=p.pk)) + [lead]:
                h.household_of = p
                h.save(update_fields=["household_of"])
            # The household's membership dates go with its leader.
            p.household_of = None
            p.term_start, p.term_end, p.awaiting_welcome = lead.term_start, lead.term_end, lead.awaiting_welcome
            p.save()
        audit(request, "sc", "household-change", p, detail=f"now leads the household, after {lead.name}")
    elif data.get("leader_id") in (None, ""):
        if not lead:
            return err(f"{p.name} isn't part of a household.")
        p.household_of = None
        p.save(update_fields=["household_of"])
        audit(request, "sc", "household-change", p, detail=f"left {lead.name}'s household")
    else:
        new = Person.objects.filter(pk=as_id(data.get("leader_id")), removed_on__isnull=True).first()
        if not new or new.pk == p.pk:
            return err("Please pick another member.")
        if rules.leader(new):
            return err(f"{new.name} is part of {rules.leader(new).name}'s household. Pick {rules.leader(new).first} instead.")
        if p.household.exists():
            return err(f"{p.name} leads a household. Make someone else its leader first, or take its members out.")
        p.household_of = new
        p.save(update_fields=["household_of"])
        audit(request, "sc", "household-change", p, detail=f"joined {new.name}'s household")
    return ok({"person": _record(request, Person.objects.get(pk=p.pk))})
