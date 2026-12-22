"""The Membership tab: member records, officer edits, map points, portraits, taking people off
the roster and putting them back (D24, D26), sign-in links, and households for officers (D25)."""
import re
from datetime import date, timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.views.decorators.http import require_GET, require_POST

from .. import geo, mail, phones, portraits, rules
from ..auth_views import EMAIL_RE, issue, norm_email, signin_email
from ..member_views import INTERESTS, _clean_addresses, _clean_interests
from ..models import Met, Person, Role, SignIn, new_card_token
from ..util import as_id, audit, body, can, err, needs, ok, signed_in
from .common import OFF_ROSTER, brief, full
from .door import _bank_pending
from .roles import _active_roles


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
        return err("Change your own details in My club. Another officer has to change your status or roles.", 403)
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
        elif email != p.email and "admin" in p.roles_now():
            # Whoever reads the new address could sign in as the Site admin (pen test, 2026-12-21).
            return err(f"{p.name} has the Site admin role, so only they can change their email address, on their Profile.", 403)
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
    if p.pk == request.person.household_of_id and any((getattr(p, f) or None) != (changes[f] or None)
                                                      for f in ("term_end", "lifetime", "industry") if f in changes):
        # A leader's membership is their whole household's, so this would be your own status (D7).
        return err(f"Your membership comes with {p.name}'s. Another officer has to change it.", 403)
    old_inbox = p.inbox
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
        if "email" in notes:
            _email_moved(p, old_inbox)
    # The whole record back, so the page redraws without opening it again (which is logged).
    return ok({"person": _record(request, p), "changed": len(notes)})


def _email_moved(p, old):
    """An officer changed where this person's sign-in codes go. Tell the old address, as the app does when
    members change it themselves, so nobody can quietly take over an account; and codes and links
    already sent to the old address stop working (pen test, 2026-12-21)."""
    SignIn.objects.filter(person=p, used_at__isnull=True, replaced=False).update(replaced=True)
    if not old or old == p.inbox:
        return
    try:
        mail.send(old, "Your AZAVClub email address was changed", mail.Letter(p.first)
                  .p(f"A club officer changed the email address the club has for {p.name}. The club will use {p.inbox} "
                     "from now on, including for sign-in codes.")
                  .p("If you didn't ask for this, please tell another club officer."))
    except mail.MailError:
        pass  # the change stands, and it's in the audit log


# ---------- Off the roster (DESIGN.md D26) ----------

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
        who = "its testers and the members who were here when it was set up" if mail.mail_scope() == "members" else "its testers"
        return err(f"Not sent. This test site emails only {who}, and {p.name} isn't one.", 409)
    token, code = issue(p, p.inbox, "officer", purpose, issued_by=request.person)
    try:
        signin_email(p, token, code, "officer", request.person, purpose)
    except mail.MailError:
        return err("Club email didn't send. Check the email connection, then try again.", 503)
    audit(request, "sc", "send-link", p, purpose)
    return ok({"sent_to": p.inbox, "days": settings.OFFICER_LINK_DAYS})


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
