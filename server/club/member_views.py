"""Members app: join, renew and pay, and my own profile."""
import logging
from decimal import Decimal
import re
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.http import HttpResponseRedirect
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from . import mail, paypal, rules
from .auth_views import EMAIL_RE, issue, link_url, norm_email, person_json, signin_email
from .models import Checkout, Payment, Person
from .util import body, err, ok, sign_in, signed_in

log = logging.getLogger(__name__)
INTERESTS = {'DIY Audio', 'Vintage Gear', 'Vinyl Collecting', 'CD/SACD Collecting', 'Lossless Streaming',
             'Room Acoustics & DSP', 'Home Cinema / Atmos', 'Headphones', 'Tube Amplification', 'Live Music'}
DAYS = ("Weekdays", "Weekends")
TIMES = ("Mornings", "Afternoons", "Evenings")


def _clean_interests(raw):
    picked = raw if isinstance(raw, list) else []
    return [i for i in dict.fromkeys(x for x in picked if isinstance(x, str)) if i in INTERESTS]


def _pick(raw, allowed):
    return [x for x in allowed if isinstance(raw, list) and x in raw]


def _clean_sharing(raw):
    """Only the known choices, each in its own shape. Everything off unless sent."""
    s = raw if isinstance(raw, dict) else {}
    return {"email": s.get("email") is True, "phone": s.get("phone") is True, "avail": s.get("avail") is True,
            "days": _pick(s.get("days"), DAYS), "times": _pick(s.get("times"), TIMES),
            "busy": s["busy"].strip()[:60] if isinstance(s.get("busy"), str) else ""}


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


def _clean_profile(data):
    name = re.sub(r"\s+", " ", str(data.get("name", "")).strip())[:120]
    return {
        "name": name,
        "nickname": str(data.get("nickname", "")).strip()[:60],
        "email": norm_email(data.get("email")),
        "phone": str(data.get("phone", "")).strip()[:40],
        "addresses": _clean_addresses(data.get("addresses")),
        "interests": _clean_interests(data.get("interests")),
    }


# ---------- Starting a payment ----------

def _start(request, checkout, description):
    checkout.session_key = request.session.session_key or ""
    if paypal.mode() == "pretend":
        checkout.save()
        return ok({"pretend": True, "checkout": checkout.pk, "amount": str(checkout.amount)})
    base = f"{settings.SITE_URL}/api/pay"
    try:
        order_id, approve = paypal.create_order(checkout.pk, checkout.amount, description,
                                                f"{base}/return?c={checkout.pk}", f"{base}/cancel?c={checkout.pk}")
    except paypal.PayPalError as e:
        log.error("paypal create failed: %s", e)
        return err("PayPal isn't answering just now. Please try again in a few minutes.", 502)
    checkout.paypal_order_id = order_id
    checkout.save()
    return ok({"redirect": approve})


@require_POST
def join(request):
    data = _clean_profile(body(request))
    if len(data["name"].split()) < 2:
        return err("Please enter your full name.", field="name")
    if not EMAIL_RE.match(data["email"]):
        return err("Please enter a valid email address.", field="email")
    if Person.objects.filter(email=data["email"]).exists():
        return err("That email address is already on file. Sign in to renew instead.", 409, field="email", exists=True)
    if not request.session.session_key:
        request.session.save()
    c = Checkout(purpose="join", join_data=data, amount=rules.dues(), auto_renew=bool(body(request).get("auto_renew")))
    return _start(request, c, "AZAVClub membership, one year")


@require_POST
@signed_in
def renew(request):
    p = request.person
    if p.lifetime:
        return err("Lifetime members pay no dues.")
    if p.awaiting_welcome:
        return err("Your dues are already paid. Your year starts after your welcome call.")
    c = Checkout(purpose="renew", person=p, amount=rules.dues(), auto_renew=bool(body(request).get("auto_renew")))
    return _start(request, c, "AZAVClub membership renewal, one year")


# ---------- Finishing a payment ----------

def complete(checkout, method, order_id="", capture_id=""):
    """Turn a paid checkout into a membership. Safe to call twice."""
    with transaction.atomic():
        c = Checkout.objects.select_for_update().get(pk=checkout.pk)
        if c.completed:
            return c.result_person, False
        now = timezone.now()
        if c.purpose == "join":
            d = c.join_data
            p = Person.objects.filter(email=d["email"]).first()
            if not p:  # (if the same address joined meanwhile, the payment goes to that record)
                p = Person.objects.create(name=d["name"], nickname=d["nickname"], email=d["email"], phone=d["phone"],
                                          addresses=d["addresses"], interests=d["interests"], auto_renew=c.auto_renew)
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
    _receipt(c, p)
    return p, True


def _receipt(c, p):
    try:
        if c.purpose == "join":
            # The welcome email doubles as a way in from any phone: 7 days, like an officer link.
            token, code = issue(p, p.email, "self", "profile", life=timedelta(days=settings.OFFICER_LINK_DAYS))
            next_step = ("Within a week, a member of the Steering Committee will call you or meet you for coffee. "
                         "Your 12 months start that day." if p.awaiting_welcome else
                         f"Your membership runs through {p.term_end:%B} {p.term_end.day}, {p.term_end.year}.")
            mail.send(p.email, "Welcome to the Arizona Audio/Video Club", (
                f"Hello {p.first},\n\nThank you for joining. We received your dues of ${c.amount}.\n\n{next_step}\n\n"
                f"To open the club app on another phone or computer, use this code: {code}\n"
                f"or tap this link: {link_url(token)}\n(They work once, for 7 days.)\n\n"
                "Arizona Audio/Video Club\n"))
        else:
            mail.send(p.email, "Your AZAVClub renewal", (
                f"Hello {p.first},\n\nThank you for renewing. We received ${c.amount}.\n"
                f"You're a member through {p.term_end:%B} {p.term_end.day}, {p.term_end.year}.\n\n"
                "Arizona Audio/Video Club\n"))
    except mail.MailError:
        pass  # the payment stands; the SC app shows failed mail in the outbox


def _finish_redirect(request, c, p, fresh):
    # Sign a new member in on the browser that started the payment.
    if c.purpose == "join" and p and (request.session.session_key == c.session_key):
        sign_in(request, p, "join")
    return HttpResponseRedirect(f"{settings.MEMBERS_PATH}#{'join-done' if c.purpose == 'join' else 'renew-done'}")


@require_GET
def pay_return(request):
    c = Checkout.objects.filter(pk=request.GET.get("c", "")).first()
    if not c or not c.paypal_order_id or request.GET.get("token") not in (None, c.paypal_order_id):
        return HttpResponseRedirect(settings.MEMBERS_PATH + "#pay-problem")
    if not c.completed:
        try:
            capture_id, _amount = paypal.capture(c.paypal_order_id)
        except paypal.PayPalError as e:
            log.error("capture failed for %s: %s", c.pk, e)
            return HttpResponseRedirect(settings.MEMBERS_PATH + "#pay-problem")
        if _amount is None or Decimal(str(_amount)) != c.amount:
            # PayPal took a different amount from the order we created. Don't grant anything; look into it.
            log.error("capture amount mismatch for %s: expected %s, got %s", c.pk, c.amount, _amount)
            return HttpResponseRedirect(settings.MEMBERS_PATH + "#pay-problem")
        p, fresh = complete(c, "paypal", c.paypal_order_id, capture_id)
    else:
        p, fresh = c.result_person, False
    return _finish_redirect(request, c, p, fresh)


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
    if not EMAIL_RE.match(clean["email"]):
        return err("Please enter a valid email address.", field="email")
    for k, v in clean.items():
        setattr(p, k, v)
    p.system_note = str(data.get("system_note", p.system_note))[:280]
    p.sharing = _clean_sharing(data.get("sharing", p.sharing))
    if "newsletter" in data:
        p.newsletter = bool(data["newsletter"])
    try:
        p.save()
    except IntegrityError:
        return err("Another member already uses that email address.", 409, field="email")
    return ok({"person": person_json(p)})


@require_GET
def interest_counts(request):
    """How many members share each interest. Under 3 shows as "a few", so
    nobody can be singled out. Counts only, never names."""
    counts = {}
    members = [p for p in Person.objects.all() if rules.status(p) in ("current", "soon", "grace", "lifetime")]
    for p in members:
        for i in p.interests:
            counts[i] = counts.get(i, 0) + 1
    return ok({"total": len(members), "counts": {k: (v if v >= 3 else "few") for k, v in counts.items()}})
