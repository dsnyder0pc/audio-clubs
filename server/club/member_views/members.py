"""The Members tab: counts, members near me, the finder and portraits (D13, D19)."""
import logging
import random

from django.conf import settings
from django.db.models import Q
from django.http import FileResponse
from django.utils import timezone
from django.views.decorators.http import require_GET

from .. import geo, portraits, rules
from ..models import Met, Person
from ..util import audit, current_person, err, ok, signed_in
from .profile import DAYS, TIMES, _pick

log = logging.getLogger("club.member_views")  # the name it had before the split, so log lines read the same


APPROVED = rules.MEMBER  # in good standing; names also need a welcome (rules.named, D19)


def _city(p):
    """A member's home city, tidied ("sun city  west" is "Sun City West"); "" if unknown."""
    a = p.addresses[0] if isinstance(p.addresses, list) and p.addresses else None
    city = a.get("city") if isinstance(a, dict) else None
    return " ".join(city.split()).title() if isinstance(city, str) else ""


@require_GET
def nearby(request):
    """Unnamed examples of what members enjoy, by city, shown to visitors on Join, and a
    candidate's drive-time counts (DESIGN.md D13). Never a name, street or contact, and never a name joined to a city.
    Each example names one interest that 3 or more members share.
    A city is named only where 3 or more approved members live. Signed-in people see more
    examples, led by members who share their interests. The pick is the same all day, so the
    page doesn't change on every visit."""
    me = current_person(request)
    members = [p for p in Person.objects.all() if rules.named(p)]
    per_city = {}
    for p in members:
        per_city[_city(p)] = per_city.get(_city(p), 0) + 1
    mine = set(me.interests) if me else set()
    pool = [p for p in members if p != me and _city(p) and per_city[_city(p)] >= 3 and p.interests]
    random.Random(rules.today().isoformat()).shuffle(pool)
    # Members who share my interests first, then spread across cities (round-robin).
    pool.sort(key=lambda p: not (mine & set(p.interests)))
    by_city, order = {}, []
    for p in pool:
        by_city.setdefault(_city(p), []).append(p)
    while any(by_city.values()):
        for city in list(by_city):
            if by_city[city]:
                order.append(by_city[city].pop(0))
    if mine:
        order.sort(key=lambda p: not (mine & set(p.interests)))  # stable: keeps the spread
    # One interest per example, and only one that 3 or more members share, so an example can't be
    # matched to a named member by a rare interest or an unusual mix (D13). No repeats.
    common = {}
    for p in members:
        for i in p.interests:
            common[i] = common.get(i, 0) + 1
    examples, seen = [], set()
    for p in order:
        choices = [i for i in p.interests if common.get(i, 0) >= 3]
        choices.sort(key=lambda i: (i not in mine, p.interests.index(i)))
        pick = next((i for i in choices if (_city(p), i) not in seen), None)
        if pick:
            seen.add((_city(p), pick))
            examples.append({"city": _city(p), "interests": [pick]})
        if len(examples) == (8 if me else 5):
            break
    out = {"examples": examples, "total": len(members), "region": settings.CLUB_REGION}
    if me and rules.status(me) in APPROVED and not rules.welcomed(me):
        out["drive"] = _drive_counts(me, members)
    return ok(out)


def _drive_times(me, people, limit=None):
    """[(person, rounded minutes)] from my Arizona home, nearest first, and whether the times are
    straight-line estimates. With a limit, only those within it; without one, everyone, and
    those with no drive time (no map point, or no road) last with None. None if I have no map point."""
    if me.home_lat is None:
        return None, False
    others = [p for p in people if p.pk != me.pk]
    there = [p for p in others if p.home_lat is not None]
    mins, approx = geo.drive_minutes((me.home_lat, me.home_lon), [(p.home_lat, p.home_lon) for p in there])
    timed = {p.pk: geo.rounded(m) for p, m in zip(there, mins) if m is not None}
    near = sorted(((p, timed[p.pk]) for p in there if p.pk in timed and (limit is None or timed[p.pk] <= limit)),
                  key=lambda x: x[1])
    if limit is None:
        near += sorted(((p, None) for p in others if p.pk not in timed), key=lambda x: x[0].name)
    return near, approx


def _no_drive_reason(me):
    if not geo.arizona_address(me):
        return "no-address"
    return "unchecked" if geo.home_status(me) == "unchecked" else "not-found"


def _drive_counts(me, members):
    """For a new member not yet welcomed: how many welcomed members within the drive limit share each interest.
    Counts only; 1 or 2 shows as "few", the total too, so the total can't single out
    the member behind an interest's count."""
    near, approx = _drive_times(me, members, settings.NEARBY_MINUTES)
    if near is None:
        return {"missing": _no_drive_reason(me)}
    counts = {i: sum(1 for p, _ in near if i in p.interests) for i in me.interests}
    few = lambda v: v if v >= 3 or v == 0 else "few"
    return {"minutes": settings.NEARBY_MINUTES, "approx": approx, "total": few(len(near)),
            "counts": {k: few(v) for k, v in counts.items()}}


def _away_note(p):
    """"Away until October" for a snowbird who is away now, from their second address's season."""
    a = p.addresses[1] if isinstance(p.addresses, list) and len(p.addresses) > 1 else None
    season = a.get("season") if isinstance(a, dict) else ""
    month = rules.today().month
    if season == "Summer Away" and 5 <= month <= 9:
        return "Away until October"
    if season == "Winter Away" and (month >= 10 or month <= 4):
        return "Away until May"
    return ""


def _avail(p):
    s = p.sharing if isinstance(p.sharing, dict) else {}
    parts = [", ".join(_pick(s.get("days"), DAYS)), ", ".join(_pick(s.get("times"), TIMES)).lower()]
    return ", ".join(x for x in parts if x)


def _grants_to(me, people=None):
    """What each member shares with `me` alone (DESIGN.md D33): {their pid: their Met row about me}."""
    rows = Met.objects.filter(person=me).filter(Q(share_email=True) | Q(share_phone=True))
    if people is not None:
        rows = rows.filter(owner__in=people)
    return {m.owner_id: m for m in rows}


def _member_card(p, mins, grant=None):
    """What one approved member may see of another: the Members tab's card, and the same after
    scanning a club card (D28). Never a city or an address. `grant` is p's own row about the viewer,
    if p shares their email or phone with the viewer alone (D33); `personal` names what came that way."""
    share = p.sharing if isinstance(p.sharing, dict) else {}
    m = {"pid": p.pk, "name": p.name, "first": p.first, "mins": mins, "interests": p.interests, "away": _away_note(p),
         "portrait": p.portrait or None,  # a face counts as a name (DESIGN.md D27)
         "system": p.system_note}  # writing it is agreeing to share it (D31)
    personal = []
    if share.get("email") or (grant and grant.share_email):
        m["email"] = p.inbox
        if not share.get("email"):
            personal.append("email")
    if p.phone and (share.get("phone") or (grant and grant.share_phone)):
        m["phone"] = p.phone
        m["texts"] = p.texts  # their phone gets texts, and they don't mind them (D34)
        if not share.get("phone"):
            personal.append("phone")
    if personal:
        m["personal"] = personal
    if _avail(p):
        m["avail"] = _avail(p)  # picking days or times shares them (D34)
    return m


WELCOME_FIRST = ("You'll see members' names once a Steering Committee member has welcomed you, "
                 "by a call or at your first meeting.")


@require_GET
@signed_in
def finder(request):
    """Every welcomed member, by name, for welcomed members only (DESIGN.md D13, D19): name, picked
    interests, a drive time rounded up to 5 minutes (None if unknown), and only what each member
    chose to share. Nearest first; the page filters by distance (the President, 2026-12-12).
    Never a city or an address. Every look is recorded in the audit log."""
    me = request.person
    if rules.status(me) not in APPROVED:
        return err("Your membership has lapsed. Renew to see members near you again.", 403, why="lapsed")
    if not rules.welcomed(me):
        return err(WELCOME_FIRST, 403, why="welcome")
    members = [p for p in Person.objects.all() if rules.named(p)]
    near, approx = _drive_times(me, members)
    if near is None:
        return ok({"missing": _no_drive_reason(me), "members": []})
    # This member's own notes on them (D32), so a tap opens the same panel as a scanned card.
    mine = {m.person_id: m for m in Met.objects.filter(owner=me)}
    theirs = _grants_to(me)  # what each shares with this member alone (D33)
    out = [_met_json(mine[p.pk], mins, theirs.get(p.pk)) if p.pk in mine else _member_card(p, mins, theirs.get(p.pk))
           for p, mins in near]
    audit(request, "members", "finder", detail=f"{len(out)} members listed")
    return ok({"members": out, "approx": approx})


@require_GET
@signed_in
def portrait(request, token, size):
    """A member's portrait (DESIGN.md D27), only for someone who may see that member's name. Anything
    else, including a portrait that exists but isn't theirs to see, is the same plain 404."""
    f = portraits.path(token, size)
    p = Person.objects.filter(portrait=token).first() if f else None
    if not p or not portraits.may_see(request.person, p):
        return err("Not found.", 404)
    r = FileResponse(open(f, "rb"), content_type="image/webp")
    # The name changes when a portrait is replaced, so a copy may be kept, but only by this browser.
    r["Cache-Control"] = "private, max-age=86400"
    r["X-Content-Type-Options"] = "nosniff"
    return r


@require_GET
def interest_counts(request):
    """How many members share each interest. Under 3 shows as "a few", so
    nobody can be singled out. Counts only, never names."""
    counts = {}
    members = [p for p in Person.objects.all() if rules.status(p) in rules.MEMBER]
    for p in members:
        for i in p.interests:
            counts[i] = counts.get(i, 0) + 1
    return ok({"total": len(members), "counts": {k: (v if v >= 3 else "few") for k, v in counts.items()}})


# ---------- Scanning another member's card (DESIGN.md D28) ----------
# An approved member scans a fellow member's club card at a gathering and sees what the Members tab
# would show them, then keeps a note that only they can see. Nobody new is named before the club
# has welcomed them, and a card that isn't current shows nothing at all.


def _met_json(m, mins, grant=None):
    """One of this member's people: the card, their note, and what they share with this person alone
    (D33). `grant` is the other way round: what that person shares with this member alone."""
    return dict(_member_card(m.person, mins, grant), id=m.pk, note=m.note, scanned=m.scanned,
                give_email=m.share_email, give_phone=m.share_phone,
                first_met=timezone.localtime(m.first_at).date().isoformat())
