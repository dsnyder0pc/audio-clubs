"""My profile: the interests list, checking and cleaning what members type, changing email."""
import logging
import re
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.views.decorators.http import require_POST

from .. import geo, mail, phones, wording
from ..auth_views import EMAIL_RE, code_matches, issue, norm_email, person_json
from ..models import AuditEntry, Person, SignIn
from ..util import audit, body, client_ip, err, ok, signed_in

log = logging.getLogger("club.member_views")  # the name it had before the split, so log lines read the same


# The fixed list, in the order the apps show it (members/index.html has the same list). Never free text.
INTERESTS = ('DIY Audio', 'Vintage Gear', 'Vinyl Collecting', 'CD/SACD Collecting', 'Lossless Streaming',
             'Room Acoustics & DSP', 'Home Cinema / Atmos', 'Headphones', 'Tube Amplification', 'Live Music')


DAYS = ("Weekdays", "Weekends")


TIMES = ("Mornings", "Afternoons", "Evenings")


# Daily limits no member reaches in normal use (pen test, 2026-12-18). Home moves: each one gives new
# drive times to every member, so many moves in a day could narrow down where someone lives (D13).
# Email changes: each one emails an address the member typed.
HOME_MOVES_PER_DAY = 5
EMAIL_CHANGES_PER_DAY = 5

SYSTEM_MAX = 500  # "My system" (D31): raised from 280 so a full list fits (owner, 2026-12-16)


def _clean_interests(raw):
    picked = raw if isinstance(raw, list) else []
    return [i for i in dict.fromkeys(x for x in picked if isinstance(x, str)) if i in INTERESTS]


def _pick(raw, allowed):
    return [x for x in allowed if isinstance(raw, list) and x in raw]


def _clean_sharing(raw):
    """Only the known choices, each in its own shape. Everything off unless sent. Days and times
    are shared by picking them, like interests (DESIGN.md D34): there's no switch for them."""
    s = raw if isinstance(raw, dict) else {}
    return {"email": s.get("email") is True, "phone": s.get("phone") is True,
            "days": _pick(s.get("days"), DAYS), "times": _pick(s.get("times"), TIMES)}


def _clean_addresses(raw):
    out = []
    for a in (raw if isinstance(raw, list) else [])[:2]:
        if not isinstance(a, dict):
            continue
        a = {k: str(a.get(k, "")).strip()[:120] for k in ("line1", "line2", "city", "state", "zip", "season")}
        if a["line1"] or a["city"]:
            a["state"] = a["state"].upper()[:20]
            out.append(a)
    return out


ZIP_RE = re.compile(r"^\d{5}(-?\d{4})?$")


def address_missing(a):
    """(field, message) for the first part of an address that's missing or can't be right, or None.
    Only what's certainly wrong: whether the address exists is the map's call (address_check)."""
    if not a.get("line1"):
        return "a1", "Please enter your street address."
    if not re.search(r"\d", a["line1"]) and not re.search(r"\bbox\b", a["line1"], re.I):
        return "a1", "Please include the house number, like 1234 W Main St."
    if not a.get("city"):
        return "city", "Please enter your city."
    if not a.get("state"):
        return "state", "Please enter your state, like AZ."
    if not ZIP_RE.match(a.get("zip", "").replace(" ", "")):
        return "zip", "Please enter a 5-digit ZIP code."
    return None


ADDRESS_CHECKS_PER_HOUR = 20


@require_POST
def address_check(request):
    """Is this address on the map? For the Join form, before paying (owner, 2026-12-13). Sent to the
    lookup service with no name (CLAUDE.md privacy rules). found is None when nobody can tell:
    lookups off, the service slow or down, or too many checks from one place."""
    from django.core.cache import cache
    a = (_clean_addresses([body(request)]) or [{}])[0]
    missing = address_missing(a)
    if missing:
        return ok({"found": False, "field": missing[0], "message": missing[1]})
    if settings.GEOCODER == "off":
        return ok({"found": None})
    key = f"address-check:{client_ip(request)}"
    cache.add(key, 0, 3600)
    if cache.incr(key) > ADDRESS_CHECKS_PER_HOUR:
        return ok({"found": None})
    try:
        return ok({"found": bool(geo.lookup(a))})
    except Exception as e:  # the map's trouble isn't the joiner's: let them carry on
        log.warning("address check failed: %s", e.__class__.__name__)
        return ok({"found": None})


def _clean_profile(data):
    name = re.sub(r"\s+", " ", str(data.get("name", "")).strip())[:120]
    return {
        "name": name,
        "nickname": str(data.get("nickname", "")).strip()[:60],
        "email": norm_email(data.get("email")),
        "phone": phones.tidy(data.get("phone")),  # None: not a US number (refused by the caller)
        "addresses": _clean_addresses(data.get("addresses")),
        "interests": _clean_interests(data.get("interests")),
    }


# ---------- My profile ----------

@require_POST
@signed_in
def profile_save(request):
    p = request.person
    data = body(request)
    clean = _clean_profile({**person_json(p), **data})
    if len(clean["name"].split()) < 2:
        return err("Please enter your full name.", field="name")
    if clean["phone"] is None:
        return err(phones.PROBLEM, field="phone")
    if not EMAIL_RE.match(clean["email"]):
        return err("Please enter a valid email address.", field="email")
    # A new email address takes effect only once the member types the code we send to it
    # (DESIGN.md D14): a typo would otherwise send every sign-in code to nowhere.
    new_email = clean.pop("email")
    if new_email != p.inbox:
        if Person.objects.filter(email=new_email).exclude(pk=p.pk).exists():
            return err("Another member already uses that email address.", 409, field="email")
        recent = SignIn.objects.filter(person=p, kind="email", created__gte=timezone.now() - timedelta(minutes=15)).count()
        if recent >= settings.EMAIL_REQUESTS_PER_15_MIN:
            return err("We've sent several codes in the last few minutes. Please use the newest one, or try again in 15 minutes.", 429, field="email")
        today = SignIn.objects.filter(person=p, kind="email", created__gte=timezone.now() - timedelta(days=1)).count()
        if today >= EMAIL_CHANGES_PER_DAY:
            return err("We've sent several codes for a new email address today. Please use the newest one, or try again tomorrow.", 429, field="email")
    for k, v in clean.items():
        setattr(p, k, v)
    # What members write for other members to read is checked first (DESIGN.md D31). A refused
    # one keeps the saved text and says why; the rest of the profile still saves (D14).
    problems = {}
    note = data.get("system_note", p.system_note)
    note = wording.tidy(note, SYSTEM_MAX) if isinstance(note, str) else p.system_note
    if note != p.system_note:
        problems["system_note"] = wording.problem(note)
        if not problems["system_note"]:
            p.system_note = note
    p.sharing = _clean_sharing(data.get("sharing", p.sharing))
    # "My phone can get texts" (D34): only with a phone number to text.
    if isinstance(data.get("texts"), bool):
        p.texts = data["texts"]
    p.texts = p.texts and bool(p.phone)
    problems = {k: v for k, v in problems.items() if v}
    try:
        p.save()
    except IntegrityError:
        return err("Another member already uses that email address.", 409, field="email")
    key = geo.new_home_key(p)
    if key:
        # Counted by address, so a lookup that failed and is tried again isn't another move. Past the
        # limit, the old drive times stay until a save tomorrow.
        moved = set(AuditEntry.objects.filter(actor=p, action="home-move", at__gte=timezone.now() - timedelta(days=1))
                    .values_list("detail", flat=True))
        if key in moved or len(moved) < HOME_MOVES_PER_DAY:
            if key not in moved:
                audit(request, "members", "home-move", p, detail=key)
            geo.refresh_home(p)
    if new_email != p.inbox:
        SignIn.objects.filter(person=p, kind="email", used_at__isnull=True).update(replaced=True)  # only the newest counts
        _, code = issue(p, new_email, "email", ip=client_ip(request), life=timedelta(minutes=settings.SELF_LINK_MINUTES))
        try:
            mail.send(new_email, "Confirm your new AZAVClub email address", mail.Letter(p.first)
                      .p("You asked the club to use this email address for you from now on. Type this code "
                         "on the Profile tab of the club app to make the change.")
                      .code(code)
                      .small(f"It works once, for {settings.SELF_LINK_MINUTES} minutes. Until then the club keeps using "
                             f"your old address. If you didn't ask for this, you can ignore this email."))
        except mail.MailError:
            return err("We couldn't send the email just now. Your other changes are saved; please try the email again in a few minutes.", 503, field="email")
    return ok({"person": person_json(p), "problems": problems})


@require_POST
@signed_in
def email_confirm(request):
    """Switch to the new email address once the member types the code we sent to it."""
    p = request.person
    code = re.sub(r"\D", "", str(body(request).get("code", "")))
    if len(code) != 6:
        return err("The code has 6 digits.")
    with transaction.atomic():
        s = (SignIn.objects.select_for_update().filter(person=p, kind="email", used_at__isnull=True, replaced=False,
                                                       expires__gt=timezone.now()).order_by("-created").first())
        if not s:
            return err("That code has expired. Change your email address again to get a new one.", 400, expired=True)
        if s.attempts >= settings.CODE_ATTEMPTS:
            return err("Too many tries with that code. Change your email address again to get a new one.", 400, expired=True)
        s.attempts += 1
        if not code_matches(s, code):
            s.save(update_fields=["attempts"])
            return err("That code doesn't match. Check the newest email and try again.", 400)
        if Person.objects.filter(email=s.email).exclude(pk=p.pk).exists():
            s.replaced = True
            s.save(update_fields=["attempts", "replaced"])
            return err("Another member already uses that email address.", 409)
        old = p.inbox  # a household member's first address of their own replaces the shared one
        s.used_at = timezone.now()
        s.save(update_fields=["attempts", "used_at"])
        p.email = s.email
        p.save(update_fields=["email"])
    audit(request, "members", "email-changed", subject=p, detail="own email address, confirmed by code")
    try:
        mail.send(old, "Your AZAVClub email address was changed", mail.Letter(p.first)
                  .p(f"The club will use {p.email} for you from now on, including for sign-in codes.")
                  .p("If you didn't make this change, please tell any club officer."))
    except mail.MailError:
        pass
    return ok({"person": person_json(p)})


@require_POST
@signed_in
def email_cancel(request):
    """Keep the old address: the code sent to the new one stops working."""
    SignIn.objects.filter(person=request.person, kind="email", used_at__isnull=True).update(replaced=True)
    return ok({"person": person_json(request.person)})
