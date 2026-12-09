"""Membership rules in one place, so the Members and SC apps always agree.

The proof of concept follows the proposed (post-ballot) rules the screens were
designed around: anniversary terms, a 60-day grace period and, when the A6
switch is on, a candidate stage that ends with a welcome call.
"""
from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.utils import timezone

from .models import Setting


def today():
    return timezone.localdate()


def dues():
    return Decimal(settings.DUES)


def a6_on():
    return bool(Setting.get("a6", True))


def add_year(d):
    try:
        return d.replace(year=d.year + 1)
    except ValueError:  # Feb 29
        return d.replace(year=d.year + 1, day=28)


def status(p, on=None):
    """current, soon, grace, lapsed, lifetime, candidate or none (never paid)."""
    on = on or today()
    if p.lifetime:
        return "lifetime"
    if p.awaiting_welcome:
        return "candidate"
    if not p.term_end:
        return "none"
    days = (p.term_end - on).days
    if days > settings.SOON_DAYS:
        return "current"
    if days >= 0:
        return "soon"
    if days >= -settings.GRACE_DAYS:
        return "grace"
    return "lapsed"


FIRST_ANNIVERSARY_YEAR = 2027  # dues before 2027 were calendar-year dues


def calendar_term(p):
    """A membership loaded from the spreadsheet that runs to December 31 under the old calendar-year
    dues. The transition clause makes the day the next dues are received the member's anniversary."""
    return bool(p.sheet_row and p.term_end and (p.term_end.month, p.term_end.day) == (12, 31)
                and p.term_end.year < FIRST_ANNIVERSARY_YEAR)


def renewal_term(p, on=None):
    """Renewing early or within the grace period keeps the member's date.
    After that, the new year starts the day they renew. So does the first renewal of a
    calendar-year membership from the spreadsheet (transition clause)."""
    on = on or today()
    s = status(p, on)
    start = on if s in ("lapsed", "none") or not p.term_end or calendar_term(p) else p.term_end
    return start, add_year(start)


def summary(p, on=None):
    on = on or today()
    s = status(p, on)
    out = {"status": s, "term_end": p.term_end.isoformat() if p.term_end else None,
           "member_since": p.member_since, "lifetime": p.lifetime, "calendar_term": calendar_term(p)}
    if s == "candidate":
        out["paid_on"] = timezone.localtime(p.paid_on).date().isoformat() if p.paid_on else None
    if s in ("current", "soon", "grace", "lapsed", "none"):
        start, end = renewal_term(p, on)
        out["renewal"] = {"start": start.isoformat(), "end": end.isoformat()}
    if p.term_end:
        out["grace_end"] = (p.term_end + timedelta(days=settings.GRACE_DAYS)).isoformat()
    return out


def apply_join_payment(p, when):
    """A new member has paid. With A6 on they wait for a welcome call and their
    12 months start on approval; otherwise they're members from payment."""
    p.paid_on = when
    p.member_since = p.member_since or timezone.localtime(when).year
    d = timezone.localtime(when).date()
    if a6_on():
        p.awaiting_welcome = True
    else:
        p.term_start, p.term_end = d, add_year(d)


def apply_renewal(p, when):
    start, end = renewal_term(p, timezone.localtime(when).date())
    if p.awaiting_welcome:  # paying again before approval changes nothing
        return
    p.term_start, p.term_end = start, end


def approve(p, on=None):
    on = on or today()
    p.awaiting_welcome = False
    p.approved_on = on
    p.term_start, p.term_end = on, add_year(on)


def door_verdict(p, on=None):
    """What the greeter sees. The app decides, so it's never personal."""
    s = status(p, on)
    if s in ("current", "lifetime", "candidate", "soon"):
        return {"tone": "ok", "enter": True, "renew": "secondary" if s == "soon" else None}
    if s == "grace":
        return {"tone": "wait", "enter": True, "renew": "primary"}
    return {"tone": "stop", "enter": False, "renew": "primary"}


def day_part(now=None):
    """"this morning", "this afternoon" or "tonight" in the club's time zone (Arizona)."""
    from django.utils import timezone
    h = timezone.localtime(now).hour
    return "tonight" if h >= 17 or h < 4 else "this morning" if h < 12 else "this afternoon"
