"""Shared helpers for the API views: JSON in and out, the signed-in person,
role checks and the audit log."""
import hashlib
import json
from functools import wraps

from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone

from .models import AuditEntry, Person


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
    return Person.objects.filter(pk=pid).prefetch_related("roles").first()


def sign_in(request, person, how):
    request.session.cycle_key()  # new session id at every sign-in
    request.session["person_id"] = person.pk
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


SC_ROLES = {"admin", "president", "treasurer", "secretary", "greeter", "welcome_caller"}
CAN = {
    "door": {"admin", "president", "treasurer", "secretary", "greeter"},
    "welcome": {"admin", "president", "secretary", "welcome_caller"},
    "members": {"admin", "president", "treasurer", "secretary"},
    "payments": {"admin", "president", "treasurer"},
    "links": {"admin", "president", "treasurer", "secretary"},
    "poc": {"admin"},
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


def audit(request, app, action, subject=None, detail=""):
    """Append one hash-chained entry. Locks the last row so two requests can't
    both chain to the same predecessor."""
    with transaction.atomic():
        last = AuditEntry.objects.select_for_update().order_by("-id").first()
        sk = request.session.session_key or ""
        e = AuditEntry(actor=getattr(request, "person", None), app=app, action=action, subject=subject,
                       detail=detail[:200], ip=client_ip(request),
                       user_agent=request.META.get("HTTP_USER_AGENT", "")[:200],
                       session=hashlib.sha256(sk.encode()).hexdigest()[:16] if sk else "",
                       prev_hash=last.hash if last else "0" * 64)
        e.hash = e.compute_hash()
        e.save()
