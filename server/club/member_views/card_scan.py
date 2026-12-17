"""Scanning another member's card, notes and sharing with one member (D28, D33)."""
import re
from datetime import timedelta

from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .. import rules
from ..models import AuditEntry, Met, Person
from ..util import audit, body, err, ok, signed_in
from .members import APPROVED, _drive_times, _grants_to, _met_json


CARD_RE = re.compile(r"([A-Z2-9]{4}-[A-Z2-9]{4})\s*$", re.I)


SCAN_MISSES_PER_HOUR = 12  # card codes are guessable only by brute force; this keeps it that way


NOTE_MAX = 2000


def _scanner(request):
    """The signed-in member if they may scan cards, else an error response."""
    if rules.status(request.person) not in APPROVED:
        return None, err("Your membership has lapsed. Renew to scan members' cards again.", 403, why="lapsed")
    if not rules.welcomed(request.person):
        return None, err("You'll be able to scan members' cards once a Steering Committee member has welcomed you, "
                         "by a call or at your first meeting.", 403, why="welcome")
    return request.person, None


def _met_out(m, me):
    """_met_json for one row, with the drive time and what they share back."""
    return _met_json(m, _mins_to(me, m.person), _grants_to(me, [m.person]).get(m.person_id))


def _mins_to(me, p):
    near, _ = _drive_times(me, [p])
    return near[0][1] if near else None


@require_POST
@signed_in
def met_scan(request):
    me, no = _scanner(request)
    if no:
        return no
    since = timezone.now() - timedelta(hours=1)
    if AuditEntry.objects.filter(actor=me, action="met-scan-unknown", at__gte=since).count() >= SCAN_MISSES_PER_HOUR:
        return err("That's a lot of cards that didn't scan. Try again in an hour.", 429)
    code = body(request).get("code")
    hit = CARD_RE.search(code) if isinstance(code, str) and len(code) <= 300 else None
    p = Person.objects.filter(card_token=hit.group(1).upper(), removed_on__isnull=True).first() if hit else None
    if p and p.pk == me.pk:
        return ok({"self": True})
    st = rules.status(p) if p else None
    if st in APPROVED and not rules.welcomed(p):
        return ok({"new": True})  # no name before the club has welcomed them (D13, D19)
    if st not in APPROVED:
        # Unknown, off the roster or lapsed all read the same, so a scan never tells anyone who lapsed.
        audit(request, "members", "met-scan-unknown", detail=str(code)[-20:] if isinstance(code, str) else "")
        return ok({"unknown": True})
    m, made = Met.objects.get_or_create(owner=me, person=p)
    if not made:
        made = not m.scanned  # a note from the Members tab, and now they've really met (D32)
        if made:
            m.first_at = timezone.now()
        m.last_at, m.scanned = timezone.now(), True
        m.save(update_fields=["last_at", "scanned", "first_at"])
    audit(request, "members", "met-scan", p)
    return ok({"met": _met_out(m, me), "again": not made})


@require_GET
@signed_in
def met_list(request):
    """The people I've scanned, newest first, while each is still an approved member."""
    me, no = _scanner(request)
    if no:
        return no
    rows = [m for m in Met.objects.filter(owner=me).select_related("person").order_by("-last_at")
            if not m.person.removed_on and rules.named(m.person)]
    near, _ = _drive_times(me, [m.person for m in rows])
    mins = {p.pk: t for p, t in (near or [])}
    theirs = _grants_to(me, [m.person for m in rows])
    if rows:
        audit(request, "members", "met-list", detail=f"{len(rows)} people")
    return ok({"met": [_met_json(m, mins.get(m.person_id), theirs.get(m.person_id)) for m in rows]})


def _my_met(request, pk):
    return Met.objects.filter(pk=pk, owner=request.person).select_related("person").first()


@require_POST
@signed_in
def met_note(request, pk):
    """Saved as they type (D14). Only the note's owner ever reads it."""
    m = _my_met(request, pk)
    if not m:
        return err("Not found.", 404)
    note = body(request).get("note")
    if not isinstance(note, str):
        return err("A note is plain text.")
    m.note = note.replace("\x00", "").strip()[:NOTE_MAX]
    m.save(update_fields=["note"])
    return ok({"note": m.note})


@require_POST
@signed_in
def met_note_for(request, pid):
    """A note on a member from the Members tab, whether or not this member has scanned their card
    (D32): the same private note as after a scan, for the same members the Members tab shows.
    Clearing a note on someone never scanned takes them off the list again."""
    me, no = _scanner(request)
    if no:
        return no
    note = body(request).get("note")
    if not isinstance(note, str):
        return err("A note is plain text.")
    p = _listed(me, pid)
    if not p:
        return err("Not found.", 404)  # the same for anyone the Members tab doesn't show
    note = note.replace("\x00", "").strip()[:NOTE_MAX]
    m = Met.objects.filter(owner=me, person=p).first()
    if not m:
        if not note:
            return ok({"met": None})
        m = Met.objects.create(owner=me, person=p, note=note, scanned=False)
    else:
        m.note = note
        m.save(update_fields=["note"])
        if _drop_if_empty(m):
            return ok({"met": None})
    return ok({"met": _met_out(m, me)})


def _listed(me, pid):
    """The member with this id, if the Members tab shows them to `me`; else None."""
    p = Person.objects.filter(pk=pid, removed_on__isnull=True).first()
    return p if p and p.pk != me.pk and rules.named(p) else None


def _drop_if_empty(m):
    """Someone never scanned, with no note and nothing shared, isn't on the list (D32, D33)."""
    if m.scanned or m.note or m.share_email or m.share_phone:
        return False
    m.delete()
    return True


@require_POST
@signed_in
def met_share_for(request, pid):
    """Let one member see my email address or phone number (DESIGN.md D33), sent as {"email": bool}
    and/or {"phone": bool}. It puts them on my list, like a note. It changes the moment it's sent
    (D14), and stays when I share with everyone or stop, so a change of mind there keeps it."""
    me, no = _scanner(request)
    if no:
        return no
    data = body(request)
    asked = {k: data[k] for k in ("email", "phone") if k in data}
    if not asked or not all(isinstance(v, bool) for v in asked.values()):
        return err("Say which to share, on or off.")
    p = _listed(me, pid)
    if not p:
        return err("Not found.", 404)
    m = Met.objects.filter(owner=me, person=p).first()
    if not m:
        if not any(asked.values()):
            return ok({"met": None})
        m = Met(owner=me, person=p, scanned=False)
    if "email" in asked:
        m.share_email = asked["email"]
    if "phone" in asked:
        m.share_phone = asked["phone"]
    m.save()
    audit(request, "members", "met-share", p, detail="; ".join(f"{k} {'on' if v else 'off'}" for k, v in asked.items()))
    if _drop_if_empty(m):
        return ok({"met": None})
    return ok({"met": _met_out(m, me)})


@require_POST
@signed_in
def met_forget(request, pk):
    m = _my_met(request, pk)
    if not m:
        return err("Not found.", 404)
    m.delete()
    return ok({})


# ---------- Households (DESIGN.md D25) ----------
# Only the leader adds or removes people, from their Profile. Nobody joining is ever told who
# lives at an address. A household member's membership follows the leader's.
