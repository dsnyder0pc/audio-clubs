"""Shared helpers for the API views: JSON in and out, the signed-in person,
role checks and the audit log."""
import hashlib
import json
import time
from contextlib import contextmanager
from functools import wraps

from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.utils import timezone

from .models import AuditEntry, Person, Setting

AUDIT_LOCK = "audit_lock"  # the Setting row audit() locks while it appends


def body(request):
    """The JSON object a request sent. Anything else (not JSON, a list, a bare
    string or number) reads as an empty object, so views never see odd types."""
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def as_id(value):
    """A record id from a request, or None. Accepts 12 or "12", nothing else."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 0 < value < 2**31 else None
    if isinstance(value, str) and value.isascii() and value.isdigit() and len(value) < 10:
        return int(value)
    return None


def ok(data=None, status=200):
    return JsonResponse(data if data is not None else {"ok": True}, status=status)


def err(message, status=400, **extra):
    return JsonResponse({"error": message, **extra}, status=status)


def client_ip(request):
    # Nginx passes its own $remote_addr as REMOTE_ADDR over the unix socket.
    # (Never trust an X-Real-IP or X-Forwarded-For header: a visitor can set those.)
    return request.META.get("REMOTE_ADDR")


def current_person(request):
    pid = request.session.get("person_id")
    if not pid:
        return None
    # Someone taken off the roster is signed out everywhere at once (DESIGN.md D26).
    p = Person.objects.filter(pk=pid, removed_on__isnull=True).prefetch_related("roles").first()
    # So is every other device after "Sign out everywhere else" (D1). Sessions from before the
    # counter existed have no number, which reads as 0, the starting value.
    if p and request.session.get("epoch", 0) != p.session_epoch:
        return None
    return p


def sign_in(request, person, how):
    request.session.cycle_key()  # new session id at every sign-in
    request.session.pop("pick", None)  # a waiting "who's using the app?" choice is over (D25)
    request.session["person_id"] = person.pk
    request.session["epoch"] = person.session_epoch
    request.session["how"] = how
    request.session["at"] = timezone.now().isoformat()


def signed_in(view):
    @wraps(view)
    def wrapper(request, *a, **kw):
        request.person = current_person(request)
        if not request.person:
            return err("Please sign in.", 401)
        return view(request, *a, **kw)
    return wrapper


OFFICERS = {"president", "vice_president", "treasurer", "secretary"}
# Every SC job. Each gets its own screens over time; all of them can work the door.
SC_ROLES = {"admin", "sc_member", "webmaster", "editor", "greeter", "welcome_caller"} | OFFICERS
CAN = {
    "door": SC_ROLES,
    "welcome": {"admin", "president", "vice_president", "secretary", "welcome_caller"},
    "members": {"admin"} | OFFICERS,
    "payments": {"admin", "president", "vice_president", "treasurer"},
    "links": {"admin"} | OFFICERS,
    "roles": {"admin"} | OFFICERS,  # only club officers assign roles (dsnyder, 2026-12-08)
    "audit": {"admin"} | OFFICERS,
    "edit": {"admin"} | OFFICERS,  # officers correct member records: details, status, roles  # officers review the audit log, role changes included
    "poc": {"admin"},
    # Take-out (D40): the member spreadsheet for officers only; the website for them and the Webmaster.
    "takeout_members": {"admin"} | OFFICERS,
    "takeout_site": {"admin", "webmaster"} | OFFICERS,
    "newsletter": {"editor"},  # only the newsletter editor sees the Newsletter tab (owner, 2026-12-09)
}


def can(person, area):
    return bool(set(person.roles_now()) & CAN[area])


def needs(area):
    def deco(view):
        @wraps(view)
        def wrapper(request, *a, **kw):
            request.person = current_person(request)
            if not request.person:
                return err("Please sign in.", 401)
            if not can(request.person, area):
                return err("Your role doesn't include this.", 403)
            return view(request, *a, **kw)
        return wrapper
    return deco


def pace(service, seconds):
    """Wait until this site may call an outside service again: at most one call every `seconds`,
    counted across all of the site's processes (web workers and management commands alike),
    so a bulk run never gets us banned. Each caller books the next free slot under a short row
    lock, then sleeps outside it."""
    key = f"pace:{service}"[:40]
    if not Setting.objects.filter(key=key).exists():
        try:
            Setting.objects.create(key=key, value=0)
        except IntegrityError:
            pass
    with transaction.atomic():
        row = Setting.objects.select_for_update().get(key=key)
        now = time.time()
        slot = max(now, float(row.value or 0) + seconds)
        row.value = slot
        row.save(update_fields=["value"])
    if slot > now:
        time.sleep(slot - now)


@contextmanager
def taking_turns(key):
    """A transaction that only one request at a time can be in, for each key: a second waits for the
    first to finish, then sees what it saved. For "look, then add" steps, where two requests at once
    would both look before either had added."""
    if not Setting.objects.filter(key=key).exists():
        try:
            with transaction.atomic():
                Setting.objects.create(key=key, value=0)
        except IntegrityError:
            pass  # another request made it first
    with transaction.atomic():
        Setting.objects.select_for_update().get(key=key)
        yield


def audit(request, app, action, subject=None, detail=""):
    """Append one hash-chained entry. Appends take turns on one fixed lock row, so two
    requests can't both chain to the same predecessor.

    Locking the last entry instead isn't enough on MariaDB: a request waiting on that row
    still gets it back as "the last entry" once the other request has added a newer one.
    That broke the test site's chain on 2026-12-09 (two entries 1.3 ms apart)."""
    with taking_turns(AUDIT_LOCK):
        last = AuditEntry.objects.select_for_update().order_by("-id").first()
        # request is None for a management command run on the server (import_roster).
        sk = (request.session.session_key or "") if request else ""
        e = AuditEntry(actor=getattr(request, "person", None), app=app, action=action, subject=subject,
                       detail=detail[:200], ip=client_ip(request) if request else None,
                       user_agent=request.META.get("HTTP_USER_AGENT", "")[:200] if request else "manage.py",
                       session=hashlib.sha256(sk.encode()).hexdigest()[:16] if sk else "",
                       prev_hash=last.hash if last else "0" * 64)
        e.hash = e.compute_hash()
        e.save()
