"""Membership rules in one place, so the Members and SC apps always agree.

The proof of concept follows the proposed (post-ballot) rules the screens were
designed around: anniversary terms and a 60-day grace period. A new member is a full member
from the day they pay; other members' names unlock once the club has welcomed them (DESIGN.md D19).
"""
from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.utils import timezone



def today():
    return timezone.localdate()


def dues():
    return Decimal(settings.DUES)


def add_year(d):
    try:
        return d.replace(year=d.year + 1)
    except ValueError:  # Feb 29
        return d.replace(year=d.year + 1, day=28)


def leader(p):
    """The household leader whose membership this person's comes with, or None (DESIGN.md D25)."""
    return p.household_of if p.household_of_id and p.household_of_id != p.pk else None


def status(p, on=None):
    """current, soon, grace, lapsed, lifetime, industry (D36), none (never paid) or removed (off
    the roster, DESIGN.md D26). A household member has their leader's status, except that a lifetime
    or Industry leader's family are current members (both are granted to one person)."""
    on = on or today()
    if p.removed_on:
        return "removed"
    lead = leader(p)
    if lead and not leader(lead):
        s = status(lead, on)
        return "current" if s in ("lifetime", "industry") else s
    if p.lifetime:
        return "lifetime"
    if p.industry:
        return "industry"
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


def votes(p, on=None):
    """Worked out, never stored (D25): a dues-paying or lifetime member in good standing, and not
    a household member. A new member votes from the day they pay, welcomed or not (D19)."""
    return not leader(p) and status(p, on) in ("current", "soon", "grace", "lifetime")


def summary(p, on=None):
    on = on or today()
    if p.removed_on:
        return {"status": "removed", "removed_on": p.removed_on.isoformat(), "reason": p.get_removed_reason_display(),
                "note": p.removed_note, "by": p.removed_by.name if p.removed_by_id else "",
                "term_end": p.term_end.isoformat() if p.term_end else None, "member_since": p.member_since,
                "lifetime": p.lifetime, "industry": p.industry, "calendar_term": False, "votes": False, "erased": p.erased}
    lead = leader(p)
    if lead and not leader(lead):
        # Dates and status are the leader's; there is nothing for this person to renew. A Lifetime or
        # Industry leader's membership never expires, so no date is shown (an old paid term may be on file).
        out = {k: v for k, v in summary(lead, on).items() if k not in ("renewal", "paid_on")}
        out.update(status=status(p, on), lifetime=False, industry=False, calendar_term=False, member_since=p.member_since,
                   household_leader={"name": lead.name, "first": lead.first}, votes=False)
        return out
    s = status(p, on)
    # Lifetime and Industry never expire (D36): a term paid before then stays on file, so turning the
    # switch off restores it, but it isn't shown, or a household and the door would read an old date.
    never = s in ("lifetime", "industry")
    out = {"status": s, "term_end": p.term_end.isoformat() if p.term_end and not never else None,
           "member_since": p.member_since, "lifetime": p.lifetime, "industry": p.industry,
           "calendar_term": calendar_term(p)}
    out["welcomed"] = welcomed(p)
    if not out["welcomed"]:
        out["paid_on"] = timezone.localtime(p.paid_on).date().isoformat() if p.paid_on else None
    if s in ("current", "soon", "grace", "lapsed", "none"):
        start, end = renewal_term(p, on)
        out["renewal"] = {"start": start.isoformat(), "end": end.isoformat()}
    if p.term_end and not never:
        out["grace_end"] = (p.term_end + timedelta(days=settings.GRACE_DAYS)).isoformat()
    out["votes"] = votes(p, on)
    return out


def apply_join_payment(p, when):
    """A new member has paid: a full member from today, for 12 months (proposed A4). They see other
    members' names once the club has welcomed them (D19)."""
    p.paid_on = when
    p.member_since = p.member_since or timezone.localtime(when).year
    d = timezone.localtime(when).date()
    p.term_start, p.term_end = d, add_year(d)
    if not p.approved_on:
        p.awaiting_welcome = True


def apply_renewal(p, when):
    start, end = renewal_term(p, timezone.localtime(when).date())
    p.term_start, p.term_end = start, end


def welcomed(p):
    """Whether the club has welcomed this member: a welcome call logged as "Talked with them", or a
    greeter checking them in at a meeting (D19). A household goes with its leader."""
    lead = leader(p)
    return not (lead or p).awaiting_welcome


MEMBER = ("current", "soon", "grace", "lifetime", "industry")  # in good standing (Industry members have no vote)


def named(p, on=None):
    """Whether this person may see other members' names, and be seen by name: a member in good
    standing whom the club has welcomed (D13, D19)."""
    return status(p, on) in MEMBER and welcomed(p)


def welcome(p, on=None):
    """Mark the member (their household's leader, for a household member) as welcomed. Their term
    dates don't change: those start at payment. Returns the record changed, to save, or None."""
    p = leader(p) or p
    if not p.awaiting_welcome:
        return None
    p.awaiting_welcome = False
    p.approved_on = on or today()
    return p


def door_verdict(p, on=None):
    """What the greeter sees. The app decides, so it's never personal. A household member never
    renews at the door: their leader does."""
    s = status(p, on)
    if s == "removed":  # never found at the door, but say no if they ever are
        return {"tone": "stop", "enter": False, "renew": None}
    if leader(p):
        return {"tone": "ok" if s in ("current", "soon") else "wait" if s == "grace" else "stop",
                "enter": s in ("current", "soon", "grace"), "renew": None}
    if s in ("current", "lifetime", "industry", "soon"):
        return {"tone": "ok", "enter": True, "renew": "secondary" if s == "soon" else None}
    if s == "grace":
        return {"tone": "wait", "enter": True, "renew": "primary"}
    return {"tone": "stop", "enter": False, "renew": "primary"}


def day_part(now=None):
    """"this morning", "this afternoon" or "tonight" in the club's time zone (Arizona)."""
    from django.utils import timezone
    h = timezone.localtime(now).hour
    return "tonight" if h >= 17 or h < 4 else "this morning" if h < 12 else "this afternoon"


def member_totals(people, on=None):
    """How many members the club has (D36), each person counted once: household members under
    household, whatever their leader is; then lifetime, Industry, and members paying dues in good
    standing (current, renewal due or in the grace period, with the grace period also counted on its
    own). Lapsed, never paid and off the roster aren't members, so they aren't counted. Nor are the
    test site's test accounts (Person.test_account), which are counted on their own."""
    t = {"paying": 0, "grace": 0, "lifetime": 0, "industry": 0, "household": 0, "test": 0}
    for p in people:
        s = status(p, on)
        if s not in MEMBER:
            continue
        if p.test_account:
            t["test"] += 1
            continue
        if leader(p):
            t["household"] += 1
        elif s in ("lifetime", "industry"):
            t[s] += 1
        else:
            t["paying"] += 1
            t["grace"] += s == "grace"
    t["total"] = t["paying"] + t["lifetime"] + t["industry"] + t["household"]
    return t
