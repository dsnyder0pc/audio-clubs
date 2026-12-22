"""Reviewing the audit log (D21)."""
from django.utils import timezone
from django.views.decorators.http import require_GET

from ..models import AuditEntry, Person, Role
from ..util import as_id, audit, err, needs, ok
from .common import clock


# ---------- Audit log review ----------

# The Membership tab's filters by the names on its buttons (sc/js/membership.js FILTERS), so an
# entry never shows an internal key such as "soon" (ux-review 2026-12-18).
LIST_FILTERS = {"current": "Current", "soon": "Renewal due", "grace": "Grace period", "lifetime": "Lifetime",
                "industry": "Industry", "household": "Household", "lapsed": "Lapsed", "none": "Not paid",
                "removed": "Off the roster"}

def _audit_text(e):
    who, whom = (e.actor.name if e.actor else "Someone"), (e.subject.name if e.subject else "")
    role = dict(Role.ROLES).get(e.detail, e.detail)
    if e.action == "role-grant":
        return f"{who} gave {whom} the {role} role", ""
    if e.action == "role-end":
        return f"{who} ended {whom}'s {role} role", ""
    own = e.actor_id is not None and e.actor_id == e.subject_id
    if e.action == "audit-view":
        # The detail is the kind of entries shown, after "done-by" or "done-to" when narrowed to a member.
        kind, _, shown = e.detail.rpartition(" ") if " " in e.detail else ("", "", e.detail)
        shown = AUDIT_SHOWN.get(shown, "")
        if kind.startswith("done-by") and whom:
            said = f"{who} looked at what {'they' if own else whom} did, in the audit log"
            return said, ("Only what was done to " + kind.split(" to ", 1)[1] + ". " if " to " in kind else "") + shown
        whose = "their own" if own else f"{whom}'s"
        if kind.startswith("done-to") and whom:
            return f"{who} looked at what was done to {whose} record, in the audit log", shown
        if whom:  # the first version, for one day on the test site: done by or to them
            return f"{who} looked at {whose} entries in the audit log", shown
        return f"{who} opened the audit log", shown
    if e.action == "member-view" and own:
        return f"{who} opened their own record", ""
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
        "finder": f"{who} looked at the Members tab",
        "met-scan": f"{who} scanned {whom}'s club card",
        "handoff-list": f"{who} opened the dues waiting to reach the Treasurer",
        "handoff-day": f"{who} set the day to hand their collected dues to the Treasurer",
        "handoff-received": f"{who} marked the dues {whom} collected as received and deposited",
        "handoff-reminders": "The app sent the morning's reminders about dues for the Treasurer",
        "met-list": f"{who} looked at the people they've met",  # no longer written (D28); kept so older entries still read
        "met-scan-unknown": f"{who} scanned a card that isn't current",
        "door-scan-unknown": f"{who} scanned a card the app didn't recognize",
        "join-on-file": f"Someone tried to join with {whom}'s email address",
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
        "selfie-sent": f"{who} sent a selfie for a portrait",
        "home-move": f"{who} changed their home address",
        "signout-others": f"{who} signed out on their other phones and computers",
        "passkey-add": f"{who} set up fingerprint or face sign-in",
        "passkey-remove": f"{who} removed fingerprint or face sign-in",
        "household-remove": f"{who} removed {whom} from their household",
        "household-change": f"{who} changed {whom}'s household",
        "member-remove": f"{who} took {whom} off the roster",
        "member-restore": f"{who} put {whom} back on the roster",
        "door-checkin-removed": f"{who} looked for {whom} at the door, who is off the roster",
        "takeout-members": f"{who} downloaded the membership spreadsheet",
        "takeout-website": f"{who} downloaded the website",
    }.get(e.action)
    if said and (whom or "{whom}" not in said):
        detail = {"send-link": "for renewing" if e.detail == "renew" else "", "door-scan-unknown": "", "door-checkin-undo": "", "home-move": ""}.get(e.action, e.detail)
        if e.action == "members-list" and e.detail:  # a filter's key, or what was typed in the search
            detail = LIST_FILTERS.get(e.detail) or f'Searched for "{e.detail}"'
        return said, detail
    return f"{who}: {e.action.replace('-', ' ')}{', ' + whom if whom else ''}", e.detail


# Looking at member information, as opposed to changing anything or sending anything.
AUDIT_VIEWS = {"member-view", "members-list", "search", "welcome-list", "payments-list", "map-checks",
               "audit-view", "finder", "door-scan-unknown", "takeout-members", "met-scan", "met-list", "met-scan-unknown", "handoff-list"}


AUDIT_CHECKINS = {"door-checkin", "door-checkin-self", "door-checkin-undo"}


AUDIT_FILTERS = {"changes": None, "views": AUDIT_VIEWS, "checkins": AUDIT_CHECKINS, "roles": {"role-grant", "role-end"}}


# The audit log's own filters, by the names on their buttons, for its "audit-view" entries.
AUDIT_SHOWN = {"changes": "Changes", "views": "Views", "checkins": "Check-ins", "roles": "Role changes", "everything": ""}


def _member(request, key):
    """The member a filter names (?by= or ?to=), None if the filter isn't on, False if it names no one."""
    if key not in request.GET:
        return None
    pk = as_id(request.GET.get(key))
    return (Person.objects.filter(pk=pk).first() if pk else None) or False


def _named(ids):
    return [{"id": p.pk, "name": p.name} for p in Person.objects.filter(pk__in=ids).order_by("name")]


@require_GET
@needs("audit")
def audit_log(request):
    count, broken, _ = AuditEntry.verify_chain()
    qs = AuditEntry.objects.select_related("actor", "subject").order_by("-id")
    # Two filters on a member (owner, 2026-12-18): everything one person did, for when a member, or
    # someone signed in as them, may be doing something questionable; and everything done to or seen of one
    # member's record. Only the latest 100 show, so one person's history scrolls off without them.
    by, to = _member(request, "by"), _member(request, "to")
    if by is False or to is False:
        return err("That member isn't on file.", 404)
    if by:
        qs = qs.filter(actor=by)
    if to:
        qs = qs.filter(subject=to)
    # Filters, picked one at a time as on the Members tab (owner, 2026-12-13). Changes is whatever
    # isn't a look or a check-in, so a new kind of entry always shows up somewhere useful.
    only = request.GET.get("only", "")
    only = only if only in AUDIT_FILTERS else ""
    if only == "changes":
        qs = qs.exclude(action__in=AUDIT_VIEWS | AUDIT_CHECKINS)
    elif only:
        qs = qs.filter(action__in=AUDIT_FILTERS[only])
    entries = []
    for e in qs[:100]:
        text, detail = _audit_text(e)
        t = timezone.localtime(e.at)
        entries.append({"at": f"{t:%b} {t.day}, {clock(t)}", "text": text, "detail": detail, "ip": e.ip})
    matched = qs.count()
    # Picking a member is from those already in the log, so typing a name adds no entries of its own.
    actors = AuditEntry.objects.exclude(actor=None).values("actor").distinct()
    subjects = AuditEntry.objects.exclude(subject=None).values("subject").distinct()
    # Whose actions someone looked at is itself recorded, as a check on watching one member. Written
    # after the list is read, so a look doesn't list itself; it shows from the next one on.
    shown = only or "everything"
    if by:
        audit(request, "sc", "audit-view", by, detail=f"done-by{' to ' + to.name if to else ''} {shown}")
    elif to:
        audit(request, "sc", "audit-view", to, detail=f"done-to {shown}")
    else:
        audit(request, "sc", "audit-view", detail=shown)
    return ok({"count": count, "chain_ok": broken is None, "broken_at": broken, "entries": entries, "filter": only,
               "matched": matched, "by": {"id": by.pk, "name": by.name} if by else None,
               "to": {"id": to.pk, "name": to.name} if to else None,
               "people_by": _named(actors), "people_to": _named(subjects)})
