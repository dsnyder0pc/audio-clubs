"""Renewal reminder emails (DESIGN.md D11).

Each member gets an email REMINDER_DAYS from their renewal date: by default 30 and 7 days before,
on the day, and 30 days after, inside the 60-day grace period. Each takes them to the Members app's
Renew tab. `manage.py renewal_reminders`, on a daily timer, sends them; it's safe to run at any
time, as often as you like.

- Each reminder goes out once per member and year (RenewalReminder). A renewal moves the date,
  so the next year's reminders start fresh, and nobody who has paid gets one.
- If a run is missed, only the latest reminder that's due goes out, and its words count the
  real days left. Two reminders are never sent less than SPACING days apart.
- Lifetime members, candidates awaiting a welcome call, lapsed members past the grace period
  and anyone whose bank payment PayPal is still holding get none.
- Until auto-renew is built (D11), members with the auto-renew switch on get them too: nothing
  charges them yet.
"""
import logging
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError
from django.utils import timezone

from . import mail, rules
from .models import Checkout, Person, RenewalReminder

log = logging.getLogger(__name__)
SPACING = 3  # days
OUTAGE = 3  # failures in a row: the club's email is down, so stop and try again next run


def renew_url():
    return f"{settings.MEMBERS_URL}#renew"


def fmt(d, today):
    """"Thursday, December 31", with the year when it isn't this year's."""
    s = f"{d:%A, %B} {d.day}"
    return s if d.year == today.year else f"{s}, {d.year}"


def due_stage(p, today):
    """The reminder this member should get today, as days from their renewal date, or None."""
    if rules.status(p, today) not in ("current", "soon", "grace"):
        return None
    passed = [s for s in sorted(settings.REMINDER_DAYS) if p.term_end + timedelta(days=s) <= today]
    if not passed or (today - p.term_end).days > settings.GRACE_DAYS:
        return None
    stage = passed[-1]
    sent = RenewalReminder.objects.filter(person=p, term_end=p.term_end)
    if sent.filter(stage__gte=stage).exists():
        return None
    last = sent.order_by("-at").first()
    if last and (today - timezone.localtime(last.at).date()).days < SPACING:
        return None
    return stage


def subject(p, today):
    days = (p.term_end - today).days
    if days > 1:
        return f"Your AZAVClub membership is due for renewal on {p.term_end:%B} {p.term_end.day}"
    if days == 1:
        return "Your AZAVClub membership is due for renewal tomorrow"
    if days == 0:
        return "Your AZAVClub membership is due for renewal today"
    return "Please renew your AZAVClub membership"


def letter(p, today):
    end, days = p.term_end, (p.term_end - today).days
    grace_end = end + timedelta(days=settings.GRACE_DAYS)
    start, new_end = rules.renewal_term(p, today)
    l = mail.Letter(p.first)
    if days > 1:
        l.p(f"Your club membership runs through {fmt(end, today)}, {days} days from now.")
    elif days == 1:
        l.p(f"Your club membership runs through tomorrow, {fmt(end, today)}.")
    elif days == 0:
        l.p(f"Your club membership runs through today, {fmt(end, today)}.")
    else:
        l.p(f"Your club membership ran through {fmt(end, today)}. You're still welcome at meetings while you "
            f"renew, until {fmt(grace_end, today)}.")
    amount = f"${rules.dues():.2f}"
    if start == end:
        l.p(f"Renewing takes a minute in the club app. It's {amount} for another year, through "
            f"{fmt(new_end, today)}, " + ("so you keep your renewal date." if days < 0
                                          else "so renewing early doesn't cost you any days."))
    else:  # a calendar-year membership from the old spreadsheet (transition clause)
        l.p(f"Renewing takes a minute in the club app. It's {amount} for a year from the day you pay, "
            "and that day becomes your club anniversary.")
    l.button("Renew in the club app", renew_url())
    l.p("You can also pay by cash or check at a meeting.")
    return l.small("The app asks for your email address and sends you a sign-in code, unless you've set up "
                   "fingerprint or face. If you've renewed in the last day or two, thank you, and please "
                   "ignore this email.")


def waiting_ids():
    """Members whose renewal PayPal is still holding (a bank payment): they've paid."""
    return set(Checkout.waiting().filter(person__isnull=False).values_list("person_id", flat=True))


def send_due(today=None, only=None):
    """Send every reminder that's due, or with only, just that member's (an email address), to
    try it on one person. Returns counts: sent, held (test site) and failed."""
    today = today or rules.today()
    counts = {"sent": 0, "held": 0, "failed": 0}
    if not settings.RENEWAL_REMINDERS:
        return counts
    skip = waiting_ids()
    streak = 0
    # Household members never get reminders: their leader renews (DESIGN.md D25).
    people = Person.objects.filter(lifetime=False, awaiting_welcome=False, term_end__isnull=False, household_of__isnull=True,
                                   removed_on__isnull=True)
    if only:
        people = people.filter(email=only.strip().lower())
    for p in people.order_by("term_end", "name"):
        if p.pk in skip:
            continue
        stage = due_stage(p, today)
        if stage is None:
            continue
        result = "sent" if mail.allowed(p.email) else "held"
        try:
            mail.send(p.email, subject(p, today), letter(p, today))  # held on the test site, never sent
        except mail.MailError as e:
            log.warning("renewal reminder to person %s failed: %s", p.pk, e)
            counts["failed"] += 1
            streak += 1
            if streak >= OUTAGE:
                log.warning("renewal reminders paused: the club's email looks down")
                break
            continue  # not recorded, so the next run tries again
        streak = 0
        try:
            RenewalReminder.objects.create(person=p, term_end=p.term_end, stage=stage, result=result)
        except IntegrityError:  # another run got there first
            pass
        counts[result] += 1
    return counts
