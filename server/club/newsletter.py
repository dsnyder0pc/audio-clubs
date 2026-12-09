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
# Who gets it: paid up, including the 60-day grace period and new members awaiting their welcome call.
RECIPIENTS = ("current", "soon", "grace", "lifetime", "candidate")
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
    return [m for m in (this, next_month(this)) if m not in sent]


def folder():
    return settings.MEDIA_ROOT / "newsletters"


def url(n):
    return f"{settings.SITE_URL.rstrip('/')}/newsletters/{n.file}"


def is_pdf(head):
    return head[:5] == b"%PDF-"


def store(upload, month, person):
    """Save an uploaded PDF as the month's issue, replacing an unsent one (its old link stops
    working). The caller checked the month is open and the file is a PDF."""
    folder().mkdir(parents=True, exist_ok=True)
    name = f"{month:%Y-%m}-{secrets.token_urlsafe(9)}.pdf"
    path = folder() / name
    with open(path, "wb") as f:
        for chunk in upload.chunks():
            f.write(chunk)
    os.chmod(path, 0o640)  # Nginx reads it through the folder's group
    old = Newsletter.objects.filter(month=month).first()
    if old:
        _remove_file(old)
        old.file, old.size, old.uploaded_by, old.uploaded_at = name, upload.size, person, timezone.now()
        old.send_at = send_time(month)
        old.save()
        return old
    return Newsletter.objects.create(month=month, file=name, size=upload.size, uploaded_by=person,
                                     send_at=send_time(month))


def _remove_file(n):
    try:
        (folder() / n.file).unlink()
    except FileNotFoundError:
        pass


def remove(n):
    _remove_file(n)
    n.delete()


def recipients():
    return [p for p in Person.objects.order_by("name") if rules.status(p) in RECIPIENTS]


def letter(n, person):
    name = MONTHS[n.month.month - 1]
    return (mail.Letter(person.first)
            .p(f"The {name} issue of the club newsletter is here.")
            .button(f"Read the {name} newsletter", url(n))
            .small("It opens as a PDF. The newsletter comes to every member each month."))


def subject(n):
    return f"The AZAVClub newsletter for {month_name(n.month)}"


def send_issue(n):
    """Email the issue to every recipient who hasn't had it. Safe to run again after an interruption."""
    done = set(n.sends.values_list("person_id", flat=True))
    for p in recipients():
        if p.pk in done:
            continue
        if not mail.allowed(p.email):
            result = "held"
            mail.send(p.email, subject(n), letter(n, p))  # recorded as held, never sent
        else:
            try:
                mail.send(p.email, subject(n), letter(n, p))
                result = "sent"
            except mail.MailError as e:
                log.warning("newsletter to person %s failed: %s", p.pk, e)
                result = "failed"
        try:
            NewsletterSend.objects.create(newsletter=n, person=p, result=result)
        except IntegrityError:  # another run got there first
            pass
    n.sent_at = timezone.now()
    n.save(update_fields=["sent_at"])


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
            mail.send(p.email, subj, l)
        except mail.MailError as e:
            log.warning("newsletter reminder to person %s failed: %s", p.pk, e)


def sc_link():
    return f"{settings.SITE_URL.rstrip('/')}/sc/#newsletter"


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
    if day in days and _once(f"nl-remind:{today}"):
        last = day == max(days)
        _tell(editors, f"Reminder: the {name} newsletter",
              [f"The {name} newsletter goes to members on {when} at {settings.NEWSLETTER_HOUR}:00 am, "
               "and it hasn't been uploaded yet.",
               "Upload the PDF on the Newsletter tab of the Steering Committee app, and it will go out on time."],
              ("Open the Newsletter tab", sc_link()))
        if last or not editors:
            who = " and ".join(e.name for e in editors) or "No one has the newsletter editor role, so no one"
            _tell([o for o in officers if o not in editors], f"The {name} newsletter isn't uploaded yet",
                  [f"The {name} newsletter is due to go to members on {when}, and it hasn't been uploaded. "
                   f"{who} has had a reminder." if editors else
                   f"The {name} newsletter is due to go to members on {when}. {who} has been reminded: "
                   "give someone the Newsletter editor role in the Steering Committee app."])
    if day == settings.NEWSLETTER_DAY and _once(f"nl-missed:{month}"):
        _tell(editors + [o for o in officers if o not in editors], f"The {name} newsletter didn't go out today",
              [f"The {name} newsletter wasn't sent today because it hasn't been uploaded.",
               f"Once it is, it goes to members the next morning at {settings.NEWSLETTER_HOUR}:00 am."])


def due(now=None):
    now = now or timezone.now()
    return Newsletter.objects.filter(sent_at__isnull=True, send_at__lte=now).order_by("month")


def tick(now=None):
    """What the timer runs: reminders, then any issue whose time has come."""
    remind(now)
    sent = []
    for n in due(now):
        send_issue(n)
        sent.append(n)
    return sent
