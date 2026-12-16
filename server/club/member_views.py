"""Members app: join, renew and pay, and my own profile."""
import logging
import random
from decimal import Decimal
import re
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import FileResponse, HttpResponseRedirect
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from . import geo, mail, paypal, phones, portraits, rules, wording
from .auth_views import EMAIL_RE, code_matches, issue, link_url, norm_email, person_json, signin_email
from .models import AuditEntry, Checkout, Met, Payment, Person, SignIn
from .util import as_id, audit, body, client_ip, current_person, err, ok, sign_in, signed_in

log = logging.getLogger(__name__)
# The fixed list, in the order the apps show it (members/index.html has the same list). Never free text.
INTERESTS = ('DIY Audio', 'Vintage Gear', 'Vinyl Collecting', 'CD/SACD Collecting', 'Lossless Streaming',
             'Room Acoustics & DSP', 'Home Cinema / Atmos', 'Headphones', 'Tube Amplification', 'Live Music')
DAYS = ("Weekdays", "Weekends")
TIMES = ("Mornings", "Afternoons", "Evenings")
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


# ---------- Starting a payment ----------

def _start(request, checkout, description, payer=None):
    """Start a payment. With "buttons": true the page shows PayPal's own buttons (PayPal or a card,
    no account needed for a card) and gets an order id back; otherwise it's sent to PayPal's site."""
    checkout.session_key = request.session.session_key or ""
    if paypal.mode() == "pretend":
        checkout.save()
        return ok({"pretend": True, "checkout": checkout.pk, "amount": str(checkout.amount)})
    buttons = body(request).get("buttons") is True
    base = f"{settings.SITE_URL}/api/pay"
    try:
        if buttons:
            order_id = paypal.create_button_order(checkout.pk, checkout.amount, description, payer or {})
        else:
            order_id, approve = paypal.create_order(checkout.pk, checkout.amount, description,
                                                    f"{base}/return?c={checkout.pk}", f"{base}/cancel?c={checkout.pk}")
    except paypal.PayPalError as e:
        log.error("paypal create failed: %s", e)
        return err("PayPal isn't answering just now. Please try again in a few minutes.", 502)
    checkout.paypal_order_id = order_id
    checkout.save()
    return ok({"order_id": order_id, "checkout": checkout.pk} if buttons else {"redirect": approve})


def _auto_renew(request):
    """Auto-renew only for a member paying with a PayPal account; a card pays one year at a time (DESIGN D11)."""
    data = body(request)
    return bool(data.get("auto_renew")) and data.get("source") != "card"


def _payer(name, email, addresses):
    """What PayPal's card form can fill in ahead of time: the member just typed it for us."""
    parts = (name or "").split()
    zip_code = str(((addresses or [{}])[0] or {}).get("zip", "")).strip()
    return {"email": email, "given": parts[0] if parts else "", "surname": " ".join(parts[1:]),
            "zip": zip_code if re.fullmatch(r"\d{5}", zip_code) else ""}


@require_POST
def join(request):
    data = _clean_profile(body(request))
    if len(data["name"].split()) < 2:
        return err("Please enter your full name.", field="name")
    if not EMAIL_RE.match(data["email"]):
        return err("Please enter a valid email address.", field="email")
    if data["phone"] is None:
        return err(phones.PROBLEM, field="phone")
    for i, a in enumerate(data["addresses"] or [{}]):
        missing = address_missing(a)
        if missing:
            return err(missing[1], field=("j-" if i == 0 else "j-b") + missing[0])
    on_file = Person.objects.filter(email=data["email"]).first()
    if on_file and on_file.removed_on:
        # Off the roster (D26): an officer puts them back, so a member the SC removed can't simply rejoin.
        return err("That email address is already on file, but the membership has ended. "
                   "Any club officer can help at a meeting.", 409, field="email")
    if on_file:
        return err("That email address is already on file. Sign in to renew instead.", 409, field="email", exists=True)
    if Checkout.waiting().filter(purpose="join", join_data__email=data["email"]).exists():
        return err(PENDING_AGAIN, 409, field="email")
    if not request.session.session_key:
        request.session.save()
    c = Checkout(purpose="join", join_data=data, amount=rules.dues(), auto_renew=_auto_renew(request))
    return _start(request, c, "AZAVClub membership, one year", _payer(data["name"], data["email"], data["addresses"]))


@require_POST
@signed_in
def renew(request):
    p = request.person
    lead = rules.leader(p)
    if lead:
        return err(f"Your membership comes with {lead.name}'s. {lead.first} renews for your household.", why="household")
    if p.lifetime:
        return err("Lifetime members pay no dues.")
    if p.industry:
        return err("Industry members pay no dues.")
    if Checkout.waiting().filter(person=p).exists():
        return err(PENDING_AGAIN, 409)
    opens = p.term_end - timedelta(days=settings.RENEW_WINDOW_DAYS) if p.term_end else None
    if opens and rules.today() < opens and not p.removed_on:
        return err(f"You're paid through {p.term_end:%B} {p.term_end.day}, {p.term_end.year}. There's nothing to pay now. "
                   f"Renewing opens on {opens:%B} {opens.day}, {opens.year}.", 409, why="paid-ahead")
    c = Checkout(purpose="renew", person=p, amount=rules.dues(), auto_renew=_auto_renew(request))
    return _start(request, c, "AZAVClub membership renewal, one year", _payer(p.name, p.email, p.addresses))


# ---------- Finishing a payment ----------

def complete(checkout, method, order_id="", capture_id=""):
    """Turn a paid checkout into a membership. Safe to call twice. A bank payment that
    waited at PayPal counts from the day the member paid, not the day it cleared."""
    with transaction.atomic():
        c = Checkout.objects.select_for_update().get(pk=checkout.pk)
        if c.completed:
            return c.result_person, False
        now = c.pending_since or timezone.now()
        if c.purpose == "join":
            d = c.join_data
            p = Person.objects.filter(email=d["email"]).first()
            if p:
                # The same address joined another way meanwhile (say, cash at the door while a bank
                # payment cleared). This payment is another year for that record, not a second join,
                # which would undo a welcome-call approval.
                rules.apply_renewal(p, now)
            else:
                p = Person.objects.create(name=d["name"], nickname=d["nickname"], email=d["email"], phone=d["phone"],
                                          addresses=d["addresses"], interests=d["interests"], auto_renew=c.auto_renew,
                                          # No real money moves on the test site, so a join there is a test.
                                          test_account=True if settings.POC else None)
                rules.apply_join_payment(p, now)
        else:
            p = c.person
            rules.apply_renewal(p, now)
            p.auto_renew = c.auto_renew
        p.save()
        Payment.objects.create(person=p, purpose=c.purpose, amount=c.amount, method=method, paid_at=now,
                               paypal_order_id=order_id, paypal_capture_id=capture_id, term_end_after=p.term_end)
        c.completed, c.result_person = now, p
        c.save(update_fields=["completed", "result_person"])
    geo.refresh_home(p)
    _receipt(c, p)
    return p, True


PENDING_AGAIN = ("PayPal is still processing an earlier payment from you. Bank payments take a few business days. "
                 "We'll email you when it clears, so there's no need to pay again.")


def _thanks(c, verb):
    """The receipt's opening line. A bank payment that waited at PayPal arrives days after the
    member paid, so say it cleared rather than read as if they had just paid."""
    if c.pending_since:
        paid = timezone.localtime(c.pending_since)
        return (f"Your payment of ${c.amount} from {paid:%B} {paid.day} has cleared. "
                f"Thank you for {verb}.")
    return f"Thank you for {verb}. We received your dues of ${c.amount}." if verb == "joining" else \
        f"Thank you for renewing. We received ${c.amount}."


def _receipt(c, p):
    try:
        if c.purpose == "join":
            # The welcome email doubles as a way in from any phone: 7 days, like an officer link.
            token, code = issue(p, p.email, "self", "profile", life=timedelta(days=settings.OFFICER_LINK_DAYS))
            next_step = (f"Your membership runs through {p.term_end:%B} {p.term_end.day}, {p.term_end.year}. "
                         + ("Within a week, a member of the Steering Committee will call to welcome you, or say hello at "
                            "your first meeting. After that, you'll see other members' names in the club app."
                            if p.awaiting_welcome else ""))
            mail.send(p.email, "Welcome to the Arizona Audio/Video Club", mail.Letter(p.first)
                      .p(_thanks(c, "joining")).p(next_step)
                      .p("To open the club app on another phone or computer, tap the button. Or, on the app's "
                         "Sign in screen, tap \"I already have a code\" and type this code.")
                      .code(code).button("Open the club app", link_url(token))
                      .small("The code and the button work once, for 7 days."))
        else:
            mail.send(p.email, "Your AZAVClub renewal", mail.Letter(p.first)
                      .p(_thanks(c, "renewing"))
                      .p(f"You're a member through {p.term_end:%B} {p.term_end.day}, {p.term_end.year}.")
                      .button("Open the club app", settings.MEMBERS_URL))
    except mail.MailError:
        pass  # the payment stands; the SC app shows failed mail in the outbox


def _pending_email(c):
    what = "welcome email, with a code to open the club app" if c.purpose == "join" else "receipt"
    try:
        mail.send(c.email, "Your AZAVClub payment is on its way", mail.Letter(c.first)
                  .p(f"Thank you for {'joining' if c.purpose == 'join' else 'renewing'}. PayPal is still processing "
                     f"your payment of ${c.amount}. Bank payments usually take 3 to 5 business days to clear.")
                  .p(f"When it clears, we'll send your {what}. There's no need to pay again."))
    except mail.MailError:
        pass


def _failed_email(c):
    url = f"{settings.MEMBERS_URL}#{'join' if c.purpose == 'join' else 'renew'}"
    try:
        mail.send(c.email, "Your AZAVClub payment didn't go through", mail.Letter(c.first)
                  .p(f"PayPal let us know that your payment of ${c.amount} didn't go through, so nothing was charged "
                     f"and your membership {'has not started' if c.purpose == 'join' else 'was not renewed'}.")
                  .p("You can try again with a card or your PayPal balance, or pay by cash or check at any meeting.")
                  .button("Try again", url))
    except mail.MailError:
        pass


def check_pending():
    """Follow up payments PayPal is holding: finish the ones that cleared, and tell people
    about the ones that failed. Run a few times a day (check_pending_payments)."""
    done = {"completed": 0, "failed": 0, "waiting": 0}
    for c in Checkout.waiting():
        try:
            status, amount = paypal.check_capture(c.paypal_capture_id)
        except paypal.PayPalError as e:
            log.error("pending check failed for %s: %s", c.pk, e)
            done["waiting"] += 1
            continue
        if status == "COMPLETED":
            if amount is None or Decimal(str(amount)) != c.amount:
                log.error("capture amount mismatch for %s: expected %s, got %s", c.pk, c.amount, amount)
                done["waiting"] += 1
                continue
            complete(c, "paypal", c.paypal_order_id, c.paypal_capture_id)
            done["completed"] += 1
        elif status == "PENDING":
            done["waiting"] += 1
        else:
            Checkout.objects.filter(pk=c.pk, failed__isnull=True).update(failed=timezone.now())
            log.warning("pending payment %s ended %s", c.pk, status)
            _failed_email(c)
            done["failed"] += 1
    return done


def _settle(request, c):
    """Capture an approved PayPal order and say where the member goes next (a Members app
    route): join-done, renew-done, join-pending, renew-pending or pay-problem."""
    pending = f"{'join' if c.purpose == 'join' else 'renew'}-pending"
    if c.pending_since and not c.completed:
        return pending
    if not c.completed:
        try:
            capture_id, _amount, status = paypal.capture(c.paypal_order_id)
        except paypal.PayPalError as e:
            log.error("capture failed for %s: %s", c.pk, e)
            return "pay-problem"
        if _amount is None or Decimal(str(_amount)) != c.amount:
            # PayPal took a different amount from the order we created. Don't grant anything; look into it.
            log.error("capture amount mismatch for %s: expected %s, got %s", c.pk, c.amount, _amount)
            return "pay-problem"
        if status == "PENDING":
            # A bank payment: PayPal has it, but it won't clear for days. Don't grant anything yet.
            updated = Checkout.objects.filter(pk=c.pk, pending_since__isnull=True).update(
                pending_since=timezone.now(), paypal_capture_id=capture_id)
            if updated:
                _pending_email(c)
            return pending
        p, _fresh = complete(c, "paypal", c.paypal_order_id, capture_id)
    else:
        p = c.result_person
    # Sign a new member in on the browser that started the payment.
    if c.purpose == "join" and p and (request.session.session_key == c.session_key):
        sign_in(request, p, "join")
    return "join-done" if c.purpose == "join" else "renew-done"


@require_GET
def pay_return(request):
    c = Checkout.objects.filter(pk=request.GET.get("c", "")).first()
    if not c or not c.paypal_order_id or request.GET.get("token") not in (None, c.paypal_order_id):
        return HttpResponseRedirect(settings.MEMBERS_PATH + "#pay-problem")
    return HttpResponseRedirect(f"{settings.MEMBERS_PATH}#{_settle(request, c)}")


@require_POST
def pay_capture(request):
    """PayPal's buttons on our page: the member approved the order, so finish it here."""
    data = body(request)
    c = Checkout.objects.filter(pk=str(data.get("checkout", ""))[:32]).first()
    if not c or not c.paypal_order_id or str(data.get("order_id", "")) != c.paypal_order_id:
        return err("That payment wasn't found.", 404)
    return ok({"next": _settle(request, c)})


@require_GET
def pay_cancel(request):
    c = Checkout.objects.filter(pk=request.GET.get("c", "")).first()
    return HttpResponseRedirect(settings.MEMBERS_PATH + ("#join-cancelled" if c and c.purpose == "join" else "#renew"))


@require_POST
def pay_pretend(request, checkout_id):
    if paypal.mode() != "pretend":
        return err("Not available.", 404)
    c = Checkout.objects.filter(pk=checkout_id).first()
    mine = c and (c.session_key == request.session.session_key
                  or (c.completed and request.session.get("person_id") == c.result_person_id))
    if not mine:
        return err("Please start again.", 404)
    p, fresh = complete(c, "pretend")
    if c.purpose == "join":
        sign_in(request, p, "join")
    return ok({"person": person_json(p), "purpose": c.purpose})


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


APPROVED = rules.MEMBER  # in good standing; names also need a welcome (rules.named, D19)


def _city(p):
    """A member's home city, tidied ("sun city  west" is "Sun City West"); "" if unknown."""
    a = p.addresses[0] if isinstance(p.addresses, list) and p.addresses else None
    city = a.get("city") if isinstance(a, dict) else None
    return " ".join(city.split()).title() if isinstance(city, str) else ""


@require_GET
def nearby(request):
    """Unnamed examples of what members enjoy, by city, shown to visitors on Join, and a
    candidate's drive-time counts (DESIGN.md D13). Never a name, street or contact, and never a name joined to a city.
    Each example names one interest that 3 or more members share.
    A city is named only where 3 or more approved members live. Signed-in people see more
    examples, led by members who share their interests. The pick is the same all day, so the
    page doesn't change on every visit."""
    me = current_person(request)
    members = [p for p in Person.objects.all() if rules.named(p)]
    per_city = {}
    for p in members:
        per_city[_city(p)] = per_city.get(_city(p), 0) + 1
    mine = set(me.interests) if me else set()
    pool = [p for p in members if p != me and _city(p) and per_city[_city(p)] >= 3 and p.interests]
    random.Random(rules.today().isoformat()).shuffle(pool)
    # Members who share my interests first, then spread across cities (round-robin).
    pool.sort(key=lambda p: not (mine & set(p.interests)))
    by_city, order = {}, []
    for p in pool:
        by_city.setdefault(_city(p), []).append(p)
    while any(by_city.values()):
        for city in list(by_city):
            if by_city[city]:
                order.append(by_city[city].pop(0))
    if mine:
        order.sort(key=lambda p: not (mine & set(p.interests)))  # stable: keeps the spread
    # One interest per example, and only one that 3 or more members share, so an example can't be
    # matched to a named member by a rare interest or an unusual mix (D13). No repeats.
    common = {}
    for p in members:
        for i in p.interests:
            common[i] = common.get(i, 0) + 1
    examples, seen = [], set()
    for p in order:
        choices = [i for i in p.interests if common.get(i, 0) >= 3]
        choices.sort(key=lambda i: (i not in mine, p.interests.index(i)))
        pick = next((i for i in choices if (_city(p), i) not in seen), None)
        if pick:
            seen.add((_city(p), pick))
            examples.append({"city": _city(p), "interests": [pick]})
        if len(examples) == (8 if me else 5):
            break
    out = {"examples": examples, "total": len(members), "region": settings.CLUB_REGION}
    if me and rules.status(me) in APPROVED and not rules.welcomed(me):
        out["drive"] = _drive_counts(me, members)
    return ok(out)


def _drive_times(me, people, limit=None):
    """[(person, rounded minutes)] from my Arizona home, nearest first, and whether the times are
    straight-line estimates. With a limit, only those within it; without one, everyone, and
    those with no drive time (no map point, or no road) last with None. None if I have no map point."""
    if me.home_lat is None:
        return None, False
    others = [p for p in people if p.pk != me.pk]
    there = [p for p in others if p.home_lat is not None]
    mins, approx = geo.drive_minutes((me.home_lat, me.home_lon), [(p.home_lat, p.home_lon) for p in there])
    timed = {p.pk: geo.rounded(m) for p, m in zip(there, mins) if m is not None}
    near = sorted(((p, timed[p.pk]) for p in there if p.pk in timed and (limit is None or timed[p.pk] <= limit)),
                  key=lambda x: x[1])
    if limit is None:
        near += sorted(((p, None) for p in others if p.pk not in timed), key=lambda x: x[0].name)
    return near, approx


def _no_drive_reason(me):
    if not geo.arizona_address(me):
        return "no-address"
    return "unchecked" if geo.home_status(me) == "unchecked" else "not-found"


def _drive_counts(me, members):
    """For a new member not yet welcomed: how many welcomed members within the drive limit share each interest.
    Counts only; 1 or 2 shows as "few", the total too, so the total can't single out
    the member behind an interest's count."""
    near, approx = _drive_times(me, members, settings.NEARBY_MINUTES)
    if near is None:
        return {"missing": _no_drive_reason(me)}
    counts = {i: sum(1 for p, _ in near if i in p.interests) for i in me.interests}
    few = lambda v: v if v >= 3 or v == 0 else "few"
    return {"minutes": settings.NEARBY_MINUTES, "approx": approx, "total": few(len(near)),
            "counts": {k: few(v) for k, v in counts.items()}}


def _away_note(p):
    """"Away until October" for a snowbird who is away now, from their second address's season."""
    a = p.addresses[1] if isinstance(p.addresses, list) and len(p.addresses) > 1 else None
    season = a.get("season") if isinstance(a, dict) else ""
    month = rules.today().month
    if season == "Summer Away" and 5 <= month <= 9:
        return "Away until October"
    if season == "Winter Away" and (month >= 10 or month <= 4):
        return "Away until May"
    return ""


def _avail(p):
    s = p.sharing if isinstance(p.sharing, dict) else {}
    parts = [", ".join(_pick(s.get("days"), DAYS)), ", ".join(_pick(s.get("times"), TIMES)).lower()]
    return ", ".join(x for x in parts if x)


def _grants_to(me, people=None):
    """What each member shares with `me` alone (DESIGN.md D33): {their pid: their Met row about me}."""
    rows = Met.objects.filter(person=me).filter(Q(share_email=True) | Q(share_phone=True))
    if people is not None:
        rows = rows.filter(owner__in=people)
    return {m.owner_id: m for m in rows}


def _member_card(p, mins, grant=None):
    """What one approved member may see of another: the Members tab's card, and the same after
    scanning a club card (D28). Never a city or an address. `grant` is p's own row about the viewer,
    if p shares their email or phone with the viewer alone (D33); `personal` names what came that way."""
    share = p.sharing if isinstance(p.sharing, dict) else {}
    m = {"pid": p.pk, "name": p.name, "first": p.first, "mins": mins, "interests": p.interests, "away": _away_note(p),
         "portrait": p.portrait or None,  # a face counts as a name (DESIGN.md D27)
         "system": p.system_note}  # writing it is agreeing to share it (D31)
    personal = []
    if share.get("email") or (grant and grant.share_email):
        m["email"] = p.inbox
        if not share.get("email"):
            personal.append("email")
    if p.phone and (share.get("phone") or (grant and grant.share_phone)):
        m["phone"] = p.phone
        m["texts"] = p.texts  # their phone gets texts, and they don't mind them (D34)
        if not share.get("phone"):
            personal.append("phone")
    if personal:
        m["personal"] = personal
    if _avail(p):
        m["avail"] = _avail(p)  # picking days or times shares them (D34)
    return m


WELCOME_FIRST = ("You'll see members' names once a Steering Committee member has welcomed you, "
                 "by a call or at your first meeting.")


@require_GET
@signed_in
def finder(request):
    """Every welcomed member, by name, for welcomed members only (DESIGN.md D13, D19): name, picked
    interests, a drive time rounded up to 5 minutes (None if unknown), and only what each member
    chose to share. Nearest first; the page filters by distance (the President, 2026-12-12).
    Never a city or an address. Every look is recorded in the audit log."""
    me = request.person
    if rules.status(me) not in APPROVED:
        return err("Your membership has lapsed. Renew to see members near you again.", 403, why="lapsed")
    if not rules.welcomed(me):
        return err(WELCOME_FIRST, 403, why="welcome")
    members = [p for p in Person.objects.all() if rules.named(p)]
    near, approx = _drive_times(me, members)
    if near is None:
        return ok({"missing": _no_drive_reason(me), "members": []})
    # This member's own notes on them (D32), so a tap opens the same panel as a scanned card.
    mine = {m.person_id: m for m in Met.objects.filter(owner=me)}
    theirs = _grants_to(me)  # what each shares with this member alone (D33)
    out = [_met_json(mine[p.pk], mins, theirs.get(p.pk)) if p.pk in mine else _member_card(p, mins, theirs.get(p.pk))
           for p, mins in near]
    audit(request, "members", "finder", detail=f"{len(out)} members listed")
    return ok({"members": out, "approx": approx})


@require_GET
@signed_in
def portrait(request, token, size):
    """A member's portrait (DESIGN.md D27), only for someone who may see that member's name. Anything
    else, including a portrait that exists but isn't theirs to see, is the same plain 404."""
    f = portraits.path(token, size)
    p = Person.objects.filter(portrait=token).first() if f else None
    if not p or not portraits.may_see(request.person, p):
        return err("Not found.", 404)
    r = FileResponse(open(f, "rb"), content_type="image/webp")
    # The name changes when a portrait is replaced, so a copy may be kept, but only by this browser.
    r["Cache-Control"] = "private, max-age=86400"
    r["X-Content-Type-Options"] = "nosniff"
    return r


@require_GET
def interest_counts(request):
    """How many members share each interest. Under 3 shows as "a few", so
    nobody can be singled out. Counts only, never names."""
    counts = {}
    members = [p for p in Person.objects.all() if rules.status(p) in rules.MEMBER]
    for p in members:
        for i in p.interests:
            counts[i] = counts.get(i, 0) + 1
    return ok({"total": len(members), "counts": {k: (v if v >= 3 else "few") for k, v in counts.items()}})


# ---------- Scanning another member's card (DESIGN.md D28) ----------
# An approved member scans a fellow member's club card at a gathering and sees what the Members tab
# would show them, then keeps a note that only they can see. Nobody new is named before the club
# has welcomed them, and a card that isn't current shows nothing at all.

CARD_RE = re.compile(r"([A-Z2-9]{4}-[A-Z2-9]{4})\s*$", re.I)
SCAN_MISSES_PER_HOUR = 12  # card codes are guessable only by brute force; this keeps it that way
NOTE_MAX = 2000


def _scanner(request):
    """The signed-in member if they may scan cards, else an error response."""
    if rules.status(request.person) not in APPROVED:
        return None, err("Your membership has lapsed. Renew to scan members' cards again.", 403, why="lapsed")
    if not rules.welcomed(request.person):
        return None, err("You'll be able to scan members' cards once a Steering Committee member has welcomed you, "
                         "by a call or at your first meeting.", 403, why="welcome")
    return request.person, None


def _met_json(m, mins, grant=None):
    """One of this member's people: the card, their note, and what they share with this person alone
    (D33). `grant` is the other way round: what that person shares with this member alone."""
    return dict(_member_card(m.person, mins, grant), id=m.pk, note=m.note, scanned=m.scanned,
                give_email=m.share_email, give_phone=m.share_phone,
                first_met=timezone.localtime(m.first_at).date().isoformat())


def _met_out(m, me):
    """_met_json for one row, with the drive time and what they share back."""
    return _met_json(m, _mins_to(me, m.person), _grants_to(me, [m.person]).get(m.person_id))


def _mins_to(me, p):
    near, _ = _drive_times(me, [p])
    return near[0][1] if near else None


@require_POST
@signed_in
def met_scan(request):
    me, no = _scanner(request)
    if no:
        return no
    since = timezone.now() - timedelta(hours=1)
    if AuditEntry.objects.filter(actor=me, action="met-scan-unknown", at__gte=since).count() >= SCAN_MISSES_PER_HOUR:
        return err("That's a lot of cards that didn't scan. Try again in an hour.", 429)
    code = body(request).get("code")
    hit = CARD_RE.search(code) if isinstance(code, str) and len(code) <= 300 else None
    p = Person.objects.filter(card_token=hit.group(1).upper(), removed_on__isnull=True).first() if hit else None
    if p and p.pk == me.pk:
        return ok({"self": True})
    st = rules.status(p) if p else None
    if st in APPROVED and not rules.welcomed(p):
        return ok({"new": True})  # no name before the club has welcomed them (D13, D19)
    if st not in APPROVED:
        # Unknown, off the roster or lapsed all read the same, so a scan never tells anyone who lapsed.
        audit(request, "members", "met-scan-unknown", detail=str(code)[-20:] if isinstance(code, str) else "")
        return ok({"unknown": True})
    m, made = Met.objects.get_or_create(owner=me, person=p)
    if not made:
        made = not m.scanned  # a note from the Members tab, and now they've really met (D32)
        if made:
            m.first_at = timezone.now()
        m.last_at, m.scanned = timezone.now(), True
        m.save(update_fields=["last_at", "scanned", "first_at"])
    audit(request, "members", "met-scan", p)
    return ok({"met": _met_out(m, me), "again": not made})


@require_GET
@signed_in
def met_list(request):
    """The people I've scanned, newest first, while each is still an approved member."""
    me, no = _scanner(request)
    if no:
        return no
    rows = [m for m in Met.objects.filter(owner=me).select_related("person").order_by("-last_at")
            if not m.person.removed_on and rules.named(m.person)]
    near, _ = _drive_times(me, [m.person for m in rows])
    mins = {p.pk: t for p, t in (near or [])}
    theirs = _grants_to(me, [m.person for m in rows])
    if rows:
        audit(request, "members", "met-list", detail=f"{len(rows)} people")
    return ok({"met": [_met_json(m, mins.get(m.person_id), theirs.get(m.person_id)) for m in rows]})


def _my_met(request, pk):
    return Met.objects.filter(pk=pk, owner=request.person).select_related("person").first()


@require_POST
@signed_in
def met_note(request, pk):
    """Saved as they type (D14). Only the note's owner ever reads it."""
    m = _my_met(request, pk)
    if not m:
        return err("Not found.", 404)
    note = body(request).get("note")
    if not isinstance(note, str):
        return err("A note is plain text.")
    m.note = note.replace("\x00", "").strip()[:NOTE_MAX]
    m.save(update_fields=["note"])
    return ok({"note": m.note})


@require_POST
@signed_in
def met_note_for(request, pid):
    """A note on a member from the Members tab, whether or not this member has scanned their card
    (D32): the same private note as after a scan, for the same members the Members tab shows.
    Clearing a note on someone never scanned takes them off the list again."""
    me, no = _scanner(request)
    if no:
        return no
    note = body(request).get("note")
    if not isinstance(note, str):
        return err("A note is plain text.")
    p = _listed(me, pid)
    if not p:
        return err("Not found.", 404)  # the same for anyone the Members tab doesn't show
    note = note.replace("\x00", "").strip()[:NOTE_MAX]
    m = Met.objects.filter(owner=me, person=p).first()
    if not m:
        if not note:
            return ok({"met": None})
        m = Met.objects.create(owner=me, person=p, note=note, scanned=False)
    else:
        m.note = note
        m.save(update_fields=["note"])
        if _drop_if_empty(m):
            return ok({"met": None})
    return ok({"met": _met_out(m, me)})


def _listed(me, pid):
    """The member with this id, if the Members tab shows them to `me`; else None."""
    p = Person.objects.filter(pk=pid, removed_on__isnull=True).first()
    return p if p and p.pk != me.pk and rules.named(p) else None


def _drop_if_empty(m):
    """Someone never scanned, with no note and nothing shared, isn't on the list (D32, D33)."""
    if m.scanned or m.note or m.share_email or m.share_phone:
        return False
    m.delete()
    return True


@require_POST
@signed_in
def met_share_for(request, pid):
    """Let one member see my email address or phone number (DESIGN.md D33), sent as {"email": bool}
    and/or {"phone": bool}. It puts them on my list, like a note. It changes the moment it's sent
    (D14), and stays when I share with everyone or stop, so a change of mind there keeps it."""
    me, no = _scanner(request)
    if no:
        return no
    data = body(request)
    asked = {k: data[k] for k in ("email", "phone") if k in data}
    if not asked or not all(isinstance(v, bool) for v in asked.values()):
        return err("Say which to share, on or off.")
    p = _listed(me, pid)
    if not p:
        return err("Not found.", 404)
    m = Met.objects.filter(owner=me, person=p).first()
    if not m:
        if not any(asked.values()):
            return ok({"met": None})
        m = Met(owner=me, person=p, scanned=False)
    if "email" in asked:
        m.share_email = asked["email"]
    if "phone" in asked:
        m.share_phone = asked["phone"]
    m.save()
    audit(request, "members", "met-share", p, detail="; ".join(f"{k} {'on' if v else 'off'}" for k, v in asked.items()))
    if _drop_if_empty(m):
        return ok({"met": None})
    return ok({"met": _met_out(m, me)})


@require_POST
@signed_in
def met_forget(request, pk):
    m = _my_met(request, pk)
    if not m:
        return err("Not found.", 404)
    m.delete()
    return ok({})


# ---------- Households (DESIGN.md D25) ----------
# Only the leader adds or removes people, from their Profile. Nobody joining is ever told who
# lives at an address. A household member's membership follows the leader's.

HOUSEHOLD_MAX = 6
CAN_LEAD = rules.MEMBER


def household_json(p):
    """What the Profile's household card shows: the leader (for a member), or the people the
    leader added. Names only, plus the email each person signs in with, for the leader."""
    lead = rules.leader(p)
    if lead:
        return {"leader": {"name": lead.name, "first": lead.first, "portrait": lead.portrait or None}}
    return {"members": [{"id": h.pk, "name": h.name, "email": h.inbox, "shares_email": h.shares_email,
                         "portrait": h.portrait or None}
                        for h in p.household.order_by("name")],
            "can_add": rules.status(p) in CAN_LEAD, "max": HOUSEHOLD_MAX}


def _household_welcome(member, lead):
    token, code = issue(member, member.inbox, "officer", purpose="household", issued_by=lead)
    letter = (mail.Letter(member.first)
              .p(f"{lead.name} added you to their AZAVClub membership. One membership covers the household, "
                 f"so there are no dues for you to pay. {lead.first} renews for you both.")
              .p("You have your own club card for meetings and your own Profile, where you can pick the parts "
                 "of the hobby you enjoy so members who share them can find you.")
              .p(f"You and {lead.first} both sign in with this email address. When you ask for a code, the app "
                 f"asks who's using it, so you each see your own card and Profile." if member.shares_email else "")
              .code(code)
              .p("Tap the button to sign in on this phone or computer. Or, on the club app's Sign in screen, "
                 "tap \"I already have a code\" and type the code.")
              .button("Sign in to the club app", link_url(token))
              .small(f"They work once, for {settings.OFFICER_LINK_DAYS} days. If you didn't expect this, you can ignore it."))
    mail.send(member.inbox, f"{lead.first} added you to their AZAVClub membership", letter)


@require_POST
@signed_in
def household_add(request):
    lead = request.person
    data = body(request)
    if rules.leader(lead):
        return err("Only the person whose membership it is can add people to the household.", 403)
    if rules.status(lead) not in CAN_LEAD:
        return err("Renew your membership first, and then you can add your household.")
    if lead.household.count() >= HOUSEHOLD_MAX:
        return err(f"A household can have up to {HOUSEHOLD_MAX} people. Ask a club officer if you need more.")
    name = re.sub(r"\s+", " ", str(data.get("name") or "").strip())[:120]
    email = norm_email(data.get("email"))
    phone = phones.tidy(data.get("phone"))
    if len(name) < 2:
        return err("Please enter their full name.", field="name")
    if phone is None:
        return err(phones.PROBLEM, field="phone")
    # They may use the leader's address (D25): one inbox, and they pick their name at sign-in.
    shared = data.get("shared") is True or email == lead.email
    if shared:
        email = None
    elif not EMAIL_RE.match(email):
        return err("Please enter their email address, or choose that they use yours.", field="email")
    elif Person.objects.filter(email=email).exists():
        return err("That email address is already on file. Ask a club officer to add them to your household.", 409, field="email")
    try:
        with transaction.atomic():
            # They live with the leader: same addresses and map point, so drive times work for them too.
            m = Person.objects.create(name=name, email=email, phone=phone, addresses=lead.addresses,
                                      home_lat=lead.home_lat, home_lon=lead.home_lon, home_key=lead.home_key,
                                      home_manual=lead.home_manual, member_since=rules.today().year, household_of=lead)
    except IntegrityError:
        return err("That email address is already on file. Ask a club officer to add them to your household.", 409, field="email")
    audit(request, "members", "household-add", m)
    sent = True
    try:
        _household_welcome(m, lead)
    except mail.MailError:
        sent = False
    return ok({"household": household_json(lead), "emailed": sent and mail.allowed(m.inbox), "name": m.name,
               "shared": m.shares_email})


@require_POST
@signed_in
def household_remove(request):
    lead = request.person
    m = Person.objects.filter(pk=as_id(body(request).get("id")), household_of=lead).first()
    if not m:
        return err("Not found.", 404)
    inbox, shared = m.inbox, m.shares_email  # someone who used the leader's address keeps no address of their own
    m.household_of = None
    m.save(update_fields=["household_of"])
    audit(request, "members", "household-remove", m)
    try:
        mail.send(inbox, "Your AZAVClub household membership has ended", mail.Letter(m.first)
                  .p(f"{lead.name} removed you from their AZAVClub household membership.")
                  .p("You're welcome to join on your own any time, on the Join tab of the club app."
                     + (" You'll need an email address of your own to sign in." if shared else ""))
                  .button("Open the club app", settings.MEMBERS_URL))
    except mail.MailError:
        pass
    return ok({"household": household_json(lead)})
