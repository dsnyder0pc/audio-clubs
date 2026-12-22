"""The door: check-in, search, guests (D6)."""
import re

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .. import rules
from ..auth_views import norm_email
from ..models import AuditEntry, Checkout, CheckIn, Person, WelcomeCall
from ..util import SC_ROLES, as_id, audit, body, err, needs, ok, signed_in, taking_turns
from .common import TOKEN_RE, brief, clock
from .welcome_calls import TALKED


# ---------- Door ----------

def _bank_pending(p=None, email=None):
    """A payment PayPal is still holding, or hasn't answered about, for this member (or this joiner's
    email), or None."""
    qs = Checkout.unfinished()
    c = (qs.filter(person=p) if p else qs.filter(purpose="join", join_data__email=email)).order_by("pending_since", "capture_started").first()
    return c


def _pending_text(name, c):
    d = timezone.localtime(c.since).date()
    if not c.pending_since:
        return (f"{name} paid with PayPal on {d:%B} {d.day}, and PayPal hasn't confirmed it yet. We're checking, and they'll "
                "get an email. Please don't take another payment. Let them in.")
    return (f"PayPal is still processing a bank payment from {name}, made {d:%B} {d.day}. It finishes by itself "
            "in a few business days, so please don't take another payment. Let them in.")


DOOR_LOCK = "door_lock"  # two greeters checking in the same person at the same moment take turns


def _checkin_json(p, request):
    with taking_turns(DOOR_LOCK):
        return _check_in(p, request)


def _check_in(p, request):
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
    is busy checking in everyone else."""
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
    with taking_turns(DOOR_LOCK):
        return _guest_in(request, name, email, kind)


def _guest_in(request, name, email, kind):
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
