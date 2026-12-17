"""Tools for the proof of concept only (POC=1)."""
from django.conf import settings
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .. import paypal
from ..models import OutboxEmail, Setting
from ..util import body, err, needs, ok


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
