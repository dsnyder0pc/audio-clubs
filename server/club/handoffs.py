"""Getting cash and checks to the Treasurer (DESIGN.md D29, asked for by the President, 2026-12-15).

Members often hand dues to an officer at a meeting. When anyone but the Treasurer records cash or
a check in the SC app, it joins that person's open hand-off: everything they've collected and not
yet given to the Treasurer. They name the day they expect to meet the Treasurer, if they know it.

- The Treasurer gets an email the moment it's recorded, with the day if there is one, and another
  whenever a day is set or changed.
- The first day is free to set. After that it can change MAX_CHANGES times, so a hand-off can't be
  put off for ever.
- Each morning (`manage.py handoff_reminders`, on a timer): on the planned day, both get a
  reminder. After it, or from the morning after recording if no day was ever set, both get one
  every day.
- It all stops when the Treasurer marks the hand-off received and deposited.
"""
import logging
from datetime import date, timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from . import mail, rules
from .models import Handoff, Role

log = logging.getLogger(__name__)
MAX_CHANGES = 2
MAX_AHEAD = 90  # days: a hand-off day further off than this is almost certainly a typo


def treasurers():
    today = rules.today()
    rows = (Role.objects.filter(role="treasurer", start__lte=today).filter(Q(end__isnull=True) | Q(end__gte=today))
            .select_related("person").order_by("start"))
    seen, out = set(), []
    for r in rows:
        if r.person_id not in seen and not r.person.removed_on:
            seen.add(r.person_id)
            out.append(r.person)
    return out


def is_treasurer(p):
    return "treasurer" in p.roles_now()


def open_for(collector):
    return Handoff.objects.filter(collector=collector, done_at__isnull=True).order_by("created_at").first()


def attach(payment, collector):
    """Put a cash or check payment in its collector's open hand-off. None for the Treasurer's own."""
    if payment.method not in ("cash", "check") or is_treasurer(collector):
        return None
    h = open_for(collector) or Handoff.objects.create(collector=collector)
    payment.handoff = h
    payment.save(update_fields=["handoff"])
    return h


def parse_day(value):
    """A hand-off day from the page (YYYY-MM-DD), today or later and not absurdly far. Else None."""
    try:
        d = date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None
    today = rules.today()
    return d if today <= d <= today + timedelta(days=MAX_AHEAD) else None


def state(h, today=None):
    today = today or rules.today()
    if h.done_at:
        return "done"
    if h.planned_on == today:
        return "today"
    if (h.planned_on and h.planned_on < today) or (not h.planned_on and timezone.localtime(h.created_at).date() < today):
        return "overdue"
    return "waiting"


def changes_left(h):
    return None if not h.planned_on else max(0, MAX_CHANGES - h.changes)


def set_day(h, day):
    """Set or change the day. Returns an error message, or None when done."""
    if h.done_at:
        return "The Treasurer already has this."
    if h.planned_on == day:
        return None
    if h.planned_on and h.changes >= MAX_CHANGES:
        return (f"You've already changed the day {MAX_CHANGES} times. Please get it to the Treasurer as soon as "
                "you can. You'll both get a reminder each morning until it's marked received.")
    if h.planned_on:
        h.changes += 1
    h.planned_on = day
    # A new day starts the reminders afresh: a reminder sent this morning shouldn't stop that day's.
    h.collector_reminded_on = h.treasurer_reminded_on = None
    h.save()
    return None


# ---------- What the pages and the emails show ----------

def _fmt(d, today):
    s = f"{d:%A, %B} {d.day}"
    return s if d.year == today.year else f"{s}, {d.year}"


def _how(p):
    return f"check {p.check_number}" if p.method == "check" else "cash"


def _items(h):
    return list(h.payments.select_related("person").order_by("paid_at"))


def total(h):
    return sum((p.amount for p in _items(h)), 0)


def to_json(h, today=None):
    today = today or rules.today()
    items = _items(h)
    return {
        "id": h.pk, "collector": h.collector.name, "collector_first": h.collector.first,
        "planned_on": h.planned_on.isoformat() if h.planned_on else None,
        "changes_left": changes_left(h), "state": state(h, today), "total": f"{total(h):.2f}",
        "payments": [{"name": p.person.name, "how": _how(p), "amount": f"{p.amount:.2f}",
                      "on": timezone.localtime(p.paid_at).date().isoformat()} for p in items],
    }


def _list_text(h, today):
    return "; ".join(f"{p.person.name}, ${p.amount:.2f} {_how(p)} on {_fmt(timezone.localtime(p.paid_at).date(), today)}"
                     for p in _items(h))


def _sc_link(person):
    from .util import can
    return f"{settings.SITE_URL}/sc/#{'payments' if can(person, 'payments') else 'door'}"


def _send(to_person, subject, letter):
    if not to_person.inbox:
        return False
    try:
        mail.send(to_person.inbox, subject, letter)
        return True
    except mail.MailError as e:
        log.error("hand-off email to %s failed: %s", to_person.pk, e)
        return False


def _treasurer_names():
    return " and ".join(t.first for t in treasurers()) or "the Treasurer"


def notify_recorded(payment, h):
    """To the Treasurer, the moment someone records cash or a check."""
    today = rules.today()
    c = h.collector
    when = (f"{c.first} expects to give it to you on {_fmt(h.planned_on, today)}." if h.planned_on
            else f"{c.first} hasn't said yet when they'll give it to you. You'll hear when they do.")
    held = _items(h)
    for t in treasurers():
        l = mail.Letter(t.first)
        l.p(f"{c.name} took {payment.person.name}'s dues: ${payment.amount:.2f} {_how(payment)}, "
            f"recorded {_fmt(today, today)}.")
        if len(held) > 1:
            l.p(f"{c.first} is now holding ${total(h):.2f} for you in all: {_list_text(h, today)}.")
        l.p(when)
        l.button("Open the SC app", _sc_link(t))
        _send(t, f"{c.first} took dues for you to deposit", l.small(
            "When you have it and it's deposited, mark it received in the SC app's Payments tab, and the reminders stop."))


def notify_day(h):
    """To the Treasurer, when the collector sets or changes the day."""
    today = rules.today()
    c = h.collector
    for t in treasurers():
        l = mail.Letter(t.first)
        l.p(f"{c.name} expects to give you the dues they collected on {_fmt(h.planned_on, today)}: "
            f"${total(h):.2f} in all ({_list_text(h, today)}).")
        l.button("Open the SC app", _sc_link(t))
        _send(t, f"{c.first} plans to hand you dues on {h.planned_on:%B} {h.planned_on.day}", l)


def notify_done(h):
    """To the collector, when the Treasurer marks it received and deposited."""
    c, by = h.collector, h.done_by
    l = mail.Letter(c.first)
    l.p(f"{by.name if by else 'The Treasurer'} marked the ${total(h):.2f} you collected as received and deposited. "
        "Thank you. There are no more reminders about it.")
    _send(c, "The dues you collected are deposited", l)


# ---------- The morning reminders ----------

def _collector_letter(h, today):
    c, st = h.collector, state(h, today)
    l = mail.Letter(c.first)
    if st == "today":
        l.p(f"Today's the day you planned to give {_treasurer_names()} the dues you collected: "
            f"${total(h):.2f} ({_list_text(h, today)}).")
    else:
        was = f"You planned to give it on {_fmt(h.planned_on, today)}. " if h.planned_on else ""
        l.p(f"You're still holding ${total(h):.2f} in dues for {_treasurer_names()}: {_list_text(h, today)}. {was}")
        left = changes_left(h)
        if left is None:
            l.p("Please choose the day you expect to hand it over, in the SC app.")
        elif left:
            l.p(f"If the day has changed, set a new one in the SC app. You can change it {'once more' if left == 1 else f'{left} more times'}.")
        else:
            l.p("Please get it to the Treasurer as soon as you can.")
    l.button("Open the SC app", _sc_link(c))
    return l.small("These reminders stop when the Treasurer marks it received and deposited.")


def _treasurer_letter(t, h, today):
    c, st = h.collector, state(h, today)
    l = mail.Letter(t.first)
    if st == "today":
        l.p(f"{c.name} expects to give you ${total(h):.2f} in dues today: {_list_text(h, today)}.")
    else:
        was = (f"They planned to give it to you on {_fmt(h.planned_on, today)}, and haven't set a new day."
               if h.planned_on else "They haven't said when they'll give it to you.")
        l.p(f"{c.name} is still holding ${total(h):.2f} in dues for you: {_list_text(h, today)}. {was}")
    l.button("Open the SC app", _sc_link(t))
    return l.small("When you have it and it's deposited, mark it received in the SC app's Payments tab, and the reminders stop.")


def send_due(today=None):
    """Send this morning's reminders. Safe to run any time, as often as you like: each person gets
    at most one per hand-off per day. Returns how many emails went out."""
    today = today or rules.today()
    sent = 0
    for h in Handoff.objects.filter(done_at__isnull=True).select_related("collector"):
        if not h.payments.exists() or state(h, today) not in ("today", "overdue"):
            continue
        st = state(h, today)
        subject = "Today: dues to hand to the Treasurer" if st == "today" else "Reminder: dues to hand to the Treasurer"
        if h.collector_reminded_on != today:
            sent += _send(h.collector, subject, _collector_letter(h, today))
            h.collector_reminded_on = today
        if h.treasurer_reminded_on != today:
            for t in treasurers():
                tsub = (f"{h.collector.first} expects to hand you dues today" if st == "today"
                        else f"Dues still with {h.collector.first}")
                sent += _send(t, tsub, _treasurer_letter(t, h, today))
            h.treasurer_reminded_on = today
        h.save(update_fields=["collector_reminded_on", "treasurer_reminded_on"])
    return sent
