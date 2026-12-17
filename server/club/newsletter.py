"""The monthly newsletter (DESIGN.md D16).

The newsletter editor uploads the month's PDF in the SC app. On NEWSLETTER_DAY at NEWSLETTER_HOUR
(Arizona time) every paid-up member gets an email with a link to it; there is no opt-out. An issue
uploaded after its day goes out the next morning at that hour, so the editor has the evening to
fix a wrong file. If nothing is uploaded, the editor is reminded on the NEWSLETTER_REMIND_DAYS and
the officers are told on the last of them. `manage.py newsletter_tick`, on a timer, does the
reminders and the sending.
"""
import logging
import os
import secrets
from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.db import IntegrityError
from django.utils import timezone

from . import mail, rules
from .models import Newsletter, NewsletterSend, Person, Role, Setting
from .util import OFFICERS

log = logging.getLogger(__name__)
# Who gets it: paid up, including the 60-day grace period and new members not yet welcomed.
RECIPIENTS = ("current", "soon", "grace", "lifetime", "industry")  # the bylaws send it to Industry members too
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]


def month_name(m):
    return f"{MONTHS[m.month - 1]} {m.year}"


def first_of(d):
    return d.replace(day=1)


def next_month(m):
    return (m.replace(day=28) + timedelta(days=4)).replace(day=1)


def at_hour(d):
    return timezone.make_aware(datetime.combine(d, time(settings.NEWSLETTER_HOUR)))


def scheduled(m):
    """When an issue uploaded in good time goes out."""
    return at_hour(m.replace(day=min(settings.NEWSLETTER_DAY, 28)))


def send_time(m, now=None):
    """The issue's day at the hour, or, if that has passed, the next morning at the hour."""
    now = now or timezone.now()
    when = scheduled(m)
    return when if now < when else at_hour(timezone.localtime(now).date() + timedelta(days=1))


def months_open(today=None):
    """The issues the editor may upload: this month's unless it has gone out, and next month's."""
    this = first_of(today or rules.today())
    sent = set(Newsletter.objects.filter(month__in=[this, next_month(this)], sent_at__isnull=False)
               .values_list("month", flat=True))
    # An issue still waiting from an earlier month (uploaded late on the 31st, say) stays on the
    # editor's screen until it goes; a month that's over can't be started late.
    earlier = list(Newsletter.objects.filter(month__lt=this, sent_at__isnull=True).order_by("month")
                   .values_list("month", flat=True))
    return earlier + [m for m in (this, next_month(this)) if m not in sent]


def folder():
    return settings.MEDIA_ROOT / "newsletters"


def url(n):
    return f"{settings.SITE_URL.rstrip('/')}/newsletters/{n.file}"


def is_pdf(head):
    return head[:5] == b"%PDF-"


def hour_text(h=None):
    """9 -> "9:00 am", 14 -> "2:00 pm", 12 -> "12:00 pm"."""
    h = settings.NEWSLETTER_HOUR if h is None else h
    return f"{(h % 12) or 12}:00 {'am' if h < 12 else 'pm'}"


def is_late(m, now=None):
    """Past the issue's day and hour, so an upload now goes out the next morning."""
    return (now or timezone.now()) >= scheduled(m)


def clean_name(name):
    """The uploaded file's own name, for the editor to check, as plain text with no folders."""
    base = str(name or "").replace("\\", "/").split("/")[-1]
    return "".join(c for c in base if c.isprintable()).strip()[:120]


def _write(upload, name):
    """Write the file under a temporary name, then swap it in, so anyone opening the link at that
    moment gets the old copy or the new one, never half of one."""
    folder().mkdir(parents=True, exist_ok=True)
    tmp = folder() / f".{name}.{secrets.token_hex(4)}.part"
    with open(tmp, "wb") as f:
        for chunk in upload.chunks():
            f.write(chunk)
    os.chmod(tmp, 0o640)  # Nginx reads it through the folder's group
    os.replace(tmp, folder() / name)


def store(upload, month, person):
    """Save an uploaded PDF as the month's issue. A replacement, before or after sending, keeps
    the same link (owner, 2026-12-09), so a corrected copy reaches everyone who opens the email.
    The caller checked the month may be uploaded and the file is a PDF."""
    n = Newsletter.objects.filter(month=month).first()
    if not n:
        try:
            n = Newsletter.objects.create(month=month, file=f"{month:%Y-%m}-{secrets.token_urlsafe(9)}.pdf",
                                          send_at=send_time(month))
        except IntegrityError:  # the same month uploaded twice at once
            n = Newsletter.objects.get(month=month)
    _write(upload, n.file)
    n.size, n.uploaded_by, n.uploaded_at = upload.size, person, timezone.now()
    n.original_name = clean_name(upload.name)
    if not n.sent_at and n.send_at > timezone.now():
        n.send_at = send_time(month)
    n.save()
    return n


def sending(n, now=None):
    return not n.sent_at and n.send_at <= (now or timezone.now())


def _remove_file(n):
    try:
        (folder() / n.file).unlink()
    except FileNotFoundError:
        pass


def remove(n):
    _remove_file(n)
    n.delete()


def recipients():
    # Someone who uses their household leader's email address gets the leader's copy (D25):
    # one inbox, one copy.
    return [p for p in Person.objects.order_by("name") if rules.status(p) in RECIPIENTS and p.email]


def letter(n, person):
    name = MONTHS[n.month.month - 1]
    l = (mail.Letter(person.first)
         .p(f"The {name} issue of the club newsletter is here.")
         .button("Open the newsletter", url(n)))
    if settings.NEXT_MEETING:
        l.p(settings.NEXT_MEETING)
    if settings.ZOOM_CHAT:  # never the link: emails get forwarded (D37)
        l.p(f"The club's Zoom call: {settings.ZOOM_CHAT}. The link is on the Meetings tab of the club app.")
    return l.small("It opens as a PDF on your phone or computer.")


def subject(n):
    return f"The AZAVClub newsletter for {month_name(n.month)}"


# This many failures in a row means the club's email itself is down (Gmail accepts mail to
# addresses that don't exist; those bounce later to the club's inbox), not bad addresses.
OUTAGE = 3


def send_issue(n):
    """Email the issue to every recipient who hasn't had it. Safe to run again after an
    interruption. If the club's email is down, stop, record why, and leave it for the next run."""
    done = set(n.sends.values_list("person_id", flat=True))
    streak, delivered = [], False
    for p in recipients():
        if p.pk in done:
            continue
        if not mail.allowed(p.email, bulk=True):
            result = "held"
            mail.send(p.email, subject(n), letter(n, p), bulk=True)  # recorded as held, never sent
        else:
            try:
                mail.send(p.email, subject(n), letter(n, p), bulk=True)
                result = "sent"
            except mail.MailError as e:
                log.warning("newsletter to person %s failed: %s", p.pk, e)
                result = "failed"
        if result == "failed":
            streak.append(p)
            if len(streak) >= OUTAGE and not delivered or len(streak) >= OUTAGE * 2:
                n.problem = "The club's email isn't working. The app tries again every 15 minutes."
                n.save(update_fields=["problem"])
                log.warning("newsletter %s paused: the club's email looks down", n.month)
                return False
            continue  # written down below if the next copies go through
        delivered = True
        for q in streak:  # isolated failures between deliveries: those addresses, not the service
            NewsletterSend.objects.get_or_create(newsletter=n, person=q, defaults={"result": "failed"})
        streak = []
        try:
            NewsletterSend.objects.create(newsletter=n, person=p, result=result)
        except IntegrityError:  # another run got there first
            pass
    for q in streak:
        NewsletterSend.objects.get_or_create(newsletter=n, person=q, defaults={"result": "failed"})
    n.sent_at, n.problem = timezone.now(), ""
    n.save(update_fields=["sent_at", "problem"])
    _report_failures(n)
    return True


def _report_failures(n):
    """Tell the officers who didn't get the issue, so they can check those email addresses. The
    editor's screen shows only the count."""
    failed = [s.person for s in n.sends.filter(result="failed").select_related("person").order_by("person__name")]
    if not failed:
        return
    names = "; ".join(f"{p.name} ({p.email})" for p in failed)
    _tell(_people_with(sorted(OFFICERS)), f"The {MONTHS[n.month.month - 1]} newsletter didn't reach {len(failed)} "
          f"{'member' if len(failed) == 1 else 'members'}",
          [f"The club's email didn't accept the {month_name(n.month)} newsletter for: {names}.",
           "Check their email addresses on the Membership tab of the Steering Committee app, and send them the "
           "newsletter's link yourself:",
           url(n)],
          ("Open the Steering Committee app", sc_link("members")))


def counts(n):
    c = {"sent": 0, "held": 0, "failed": 0}
    for r in n.sends.values_list("result", flat=True):
        c[r] = c.get(r, 0) + 1
    return c


def _people_with(roles):
    today = rules.today()
    ids = (Role.objects.filter(role__in=roles, start__lte=today)
           .exclude(end__lt=today).values_list("person_id", flat=True))
    return list(Person.objects.filter(pk__in=set(ids)))


def _once(key):
    """True the first time a key is seen: each reminder goes out once."""
    if Setting.objects.filter(key=key).exists():
        return False
    try:
        Setting.objects.create(key=key, value=True)
        return True
    except IntegrityError:
        return False


def _tell(people, subj, lines, button=None):
    for p in people:
        l = mail.Letter(p.first)
        for line in lines:
            l.p(line)
        if button:
            l.button(*button)
        try:
            mail.send(p.inbox, subj, l)
        except mail.MailError as e:
            log.warning("newsletter reminder to person %s failed: %s", p.pk, e)


def sc_link(tab="newsletter"):
    return f"{settings.SITE_URL.rstrip('/')}/sc/#{tab}"


def remind(now=None):
    """Remind the editor, and on the last reminder day the officers too, while this month's issue
    is missing. On the send day itself, say it didn't go out."""
    now = timezone.localtime(now or timezone.now())
    if now.hour < settings.NEWSLETTER_HOUR:
        return
    today, month = now.date(), first_of(now.date())
    if not settings.NEWSLETTER_START or f"{month:%Y-%m}" < settings.NEWSLETTER_START:
        return
    if Newsletter.objects.filter(month=month).exists():
        return
    name = MONTHS[month.month - 1]
    editors = _people_with(["editor"])
    officers = _people_with(sorted(OFFICERS))
    day, when = today.day, f"{timezone.localtime(scheduled(month)):%A, %B} {settings.NEWSLETTER_DAY}"
    days = settings.NEWSLETTER_REMIND_DAYS
    others = [o for o in officers if o not in editors]
    role_fix = ("If they can't do it this month, an officer can give the Newsletter editor role to someone who "
                "can, on the Settings tab of the Steering Committee app.")
    if day in days and _once(f"nl-remind:{today}"):
        last = day == max(days)
        again = last and len(days) > 1
        _tell(editors, f"{'Another reminder' if again else 'Reminder'}: the {name} newsletter",
              [f"The {name} newsletter goes to members on {when} at {hour_text()}, and it hasn't been uploaded yet.",
               "Upload the PDF on the Newsletter tab of the Steering Committee app, and it will go out on time."]
              + (["The officers are getting a note about it today too."] if last and others else []),
              ("Open the Newsletter tab", sc_link()))
        if last or not editors:
            who = " and ".join(e.name for e in editors)
            _tell(others, f"The {name} newsletter isn't uploaded yet",
                  [f"The {name} newsletter is due to go to members on {when}, and it hasn't been uploaded. "
                   f"{who} has had {'reminders' if len(days) > 1 else 'a reminder'}. A call or text may help.", role_fix] if editors else
                  [f"The {name} newsletter is due to go to members on {when}, and it hasn't been uploaded. "
                   "No one has the Newsletter editor role, so no one has been reminded.",
                   "An officer can give that role to someone on the Settings tab of the Steering Committee app."],
                  ("Open the Steering Committee app", sc_link("settings")))
    if day == settings.NEWSLETTER_DAY and _once(f"nl-missed:{month}"):
        lines = [f"The {name} newsletter wasn't sent today because it hasn't been uploaded.",
                 f"Once it is, it goes to members the next morning at {hour_text()}."]
        _tell(editors, f"The {name} newsletter didn't go out today", lines, ("Open the Newsletter tab", sc_link()))
        _tell(others, f"The {name} newsletter didn't go out today", lines + ([role_fix] if editors else []),
              ("Open the Steering Committee app", sc_link("settings")))


def due(now=None):
    now = now or timezone.now()
    return Newsletter.objects.filter(sent_at__isnull=True, send_at__lte=now).order_by("month")


def tick(now=None):
    """What the timer runs: reminders, then any issue whose time has come."""
    remind(now)
    sent = []
    for n in due(now):
        if send_issue(n):
            sent.append(n)
    return sent
