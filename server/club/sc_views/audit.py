"""Reviewing the audit log (D21)."""
from django.utils import timezone
from django.views.decorators.http import require_GET

from ..models import AuditEntry, Role
from ..util import audit, needs, ok
from .common import clock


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
        "met-list": f"{who} looked at the people they've met",  # no longer written (D28); kept so older entries still read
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
        return said, detail
    return f"{who}: {e.action.replace('-', ' ')}{', ' + whom if whom else ''}", e.detail


# Looking at member information, as opposed to changing anything or sending anything.
AUDIT_VIEWS = {"member-view", "members-list", "search", "welcome-list", "payments-list", "map-checks",
               "audit-view", "finder", "door-scan-unknown", "takeout-members", "met-scan", "met-list", "met-scan-unknown", "handoff-list"}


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
