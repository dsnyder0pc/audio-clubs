"""What every SC tab uses: short and full person records, and who's signed in."""
import re

from django.conf import settings
from django.utils import timezone
from django.views.decorators.http import require_GET

from .. import mail, paypal, rules
from ..models import CheckIn
from ..util import CAN, can, ok, signed_in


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
    return ok({"id": p.pk, "name": p.name, "first": p.first, "roles": roles,
               "can": {area: can(p, area) for area in CAN},
               "today": rules.today().isoformat(), "dues": str(rules.dues()), "poc": settings.POC,
               "renew_window": settings.RENEW_WINDOW_DAYS,
               "real_members": settings.POC and bool(settings.MAIL_ONLY_TO), "mail_scope": mail.mail_scope(),
               "paypal": paypal.mode(), "paypal_configured": paypal.configured_mode(),
               "mail": mail.health() if can(p, "links") else None, "checked_in_at": _my_checkin(p)})


def _my_checkin(p):
    c = CheckIn.objects.filter(day=rules.today(), person=p).first()
    return clock(c.at) if c else None


OFF_ROSTER = "They're off the roster. Put them back on it first."
