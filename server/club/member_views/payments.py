"""Joining, renewing and paying: starting a PayPal payment and finishing it."""
import logging
from decimal import Decimal
import re
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.http import HttpResponseRedirect
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .. import geo, mail, paypal, phones, rules
from ..auth_views import EMAIL_RE, issue, link_url, person_json
from ..models import AuditEntry, Checkout, Payment, Person
from ..util import audit, body, client_ip, err, ok, sign_in, signed_in
from .profile import _clean_profile, address_missing

log = logging.getLogger("club.member_views")  # the name it had before the split, so log lines read the same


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


# The Join form has to say when an address is already on file, or members would pay twice. That must not
# become a way to try a list of addresses, so each place may be told only so often (owner, 2026-12-21).
# After that, Join answers nobody from there for the hour, whether the address is on file or not:
# refusing only the ones on file would give them away just the same.
ON_FILE_PER_HOUR = 10


def _too_many_on_file(request):
    """Whether Join was already told "on file" too often from here. The audit log keeps the count."""
    return AuditEntry.objects.filter(action="join-on-file", ip=client_ip(request),
                                     at__gte=timezone.now() - timedelta(hours=1)).count() >= ON_FILE_PER_HOUR


@require_POST
def join(request):
    """Start paying to join. With "check": true, only say whether they could; with "check": "email", look at
    nothing but the email address. The Join form asks as they leave the email box and again on Continue, so
    nobody fills in an address or reaches Pay to learn they're already on file (owner, 2026-12-21)."""
    data, checking = _clean_profile(body(request)), body(request).get("check")
    just_email = checking == "email"
    if not just_email and len(data["name"].split()) < 2:
        return err("Please enter your full name.", field="name")
    if not EMAIL_RE.match(data["email"]):
        return err("Please enter a valid email address.", field="email")
    if data["phone"] is None and not just_email:
        return err(phones.PROBLEM, field="phone")
    if not data["phone"] and not just_email:
        # The welcome call needs it, and other members' names wait for that call (D19).
        return err("Please enter your phone number.", field="phone")
    for i, a in enumerate([] if just_email else data["addresses"] or [{}]):
        missing = address_missing(a)
        if missing:
            return err(missing[1], field=("j-" if i == 0 else "j-b") + missing[0])
    if _too_many_on_file(request):
        return err("Too many tries from here. Please try again in an hour, or join by cash or check at any meeting.", 429)
    on_file = Person.objects.filter(email=data["email"]).first()
    if on_file:
        audit(request, "members", "join-on-file", on_file)
    if on_file and on_file.removed_on:
        # Off the roster (D26): an officer puts them back, so a member the SC removed can't simply rejoin.
        return err("That email address is already on file, but the membership has ended. "
                   "Any club officer can help at a meeting.", 409, field="email")
    if on_file:
        return err("That email address is already on file. Sign in to renew instead.", 409, field="email", exists=True)
    no = _unfinished(Checkout.unfinished().filter(purpose="join", join_data__email=data["email"]), field="email")
    if no:
        return no
    if just_email or checking is True:
        return ok({})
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
    no = _unfinished(Checkout.unfinished().filter(person=p))
    if no:
        return no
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
        now = c.since or timezone.now()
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


UNSURE_AGAIN = ("PayPal hasn't told us yet whether your last payment went through. Please don't pay again. "
                "We're checking, and we'll email you as soon as we know.")
PAID_ALREADY = "Your last payment did go through, so there's nothing more to pay. We've emailed you the details."


def _unfinished(checkouts, **extra):
    """Before starting another payment: an error if an earlier one is still open, else None. One that
    PayPal never answered about is looked up now, so a member is neither charged twice nor stuck."""
    for c in checkouts:
        if c.pending_since:
            return err(PENDING_AGAIN, 409, **extra)
        now = resolve(c)
        if now == "completed":
            return err(PAID_ALREADY, 409, paid=True, **extra)
        if now != "failed":
            return err(PENDING_AGAIN if now == "pending" else UNSURE_AGAIN, 409, **extra)
    return None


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


# How long after asking PayPal for the money "it took nothing" can be believed: our request may still be
# on its way until then.
SETTLE_AFTER = timedelta(minutes=2)


def resolve(c):
    """Ask PayPal what became of a payment it never answered about, and finish the job: "completed",
    "pending" (a bank payment), "failed" (nothing was charged) or "unsure" (ask again later). Never
    charges anyone. Safe to call twice, and from two places at once."""
    try:
        found = paypal.look_up(c.paypal_order_id)
    except paypal.PayPalError as e:
        log.error("looking up %s failed: %s", c.pk, e)
        return "unsure"
    capture_id, amount, status = found or ("", None, "")
    if status in ("COMPLETED", "PENDING") and (amount is None or Decimal(str(amount)) != c.amount):
        # Left open on purpose, so nobody pays again and the nightly check reports it.
        log.error("capture amount mismatch for %s: expected %s, got %s", c.pk, c.amount, amount)
        return "unsure"
    if status == "COMPLETED":
        complete(c, "paypal", c.paypal_order_id, capture_id)
        return "completed"
    if status == "PENDING":
        _hold(c, capture_id)
        return "pending"
    if not found and c.capture_started and timezone.now() - c.capture_started < SETTLE_AFTER:
        return "unsure"
    log.warning("payment %s ended %s", c.pk, status or "with nothing taken")
    if Checkout.unsure().filter(pk=c.pk).update(failed=timezone.now()) and status not in ("REFUNDED", "PARTIALLY_REFUNDED"):
        _failed_email(c)
    return "failed"


def check_unsure():
    """Settle the payments PayPal never answered about. Run every few minutes (check_pending_payments)."""
    done = {"completed": 0, "pending": 0, "failed": 0, "unsure": 0}
    # A minute's grace: a younger one may simply still be under way.
    for c in Checkout.unsure().filter(capture_started__lte=timezone.now() - timedelta(minutes=1)):
        done[resolve(c)] += 1
    return done


def _hold(c, capture_id):
    """A bank payment: PayPal has it, but it won't clear for days. Don't grant anything yet."""
    if Checkout.objects.filter(pk=c.pk, pending_since__isnull=True, completed__isnull=True).update(
            pending_since=timezone.now(), paypal_capture_id=capture_id):
        _pending_email(c)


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
    route): join-done, renew-done, join-pending, renew-pending, join-checking, renew-checking
    (PayPal hasn't told us) or pay-problem."""
    where = "join" if c.purpose == "join" else "renew"
    if c.failed:
        return "pay-problem"
    if c.pending_since and not c.completed:
        return f"{where}-pending"
    if not c.completed:
        # Saved before asking, and only one request gets to ask: whatever happens to this one next (no
        # answer, a restart), check_unsure() will find out how it ended.
        mine = Checkout.objects.filter(pk=c.pk, capture_started__isnull=True, completed__isnull=True).update(
            capture_started=timezone.now())
        c.refresh_from_db()
        if not mine and not c.completed:
            now = resolve(c)
            c.refresh_from_db()
            if now != "completed":
                return {"pending": f"{where}-pending", "failed": "pay-problem"}.get(now, f"{where}-checking")
    if not c.completed:
        try:
            capture_id, _amount, status = paypal.capture(c.paypal_order_id)
        except paypal.PayPalUnsure as e:
            log.error("no clear answer about the capture for %s: %s", c.pk, e)
            return f"{where}-checking"
        except paypal.PayPalError as e:
            # A plain no: nothing was taken, and the member may try again.
            log.error("capture failed for %s: %s", c.pk, e)
            Checkout.objects.filter(pk=c.pk).update(capture_started=None)
            return "pay-problem"
        if _amount is None or Decimal(str(_amount)) != c.amount:
            # PayPal took a different amount from the order we created. Don't grant anything, and don't
            # ask for more: it stays open for the nightly check to report.
            log.error("capture amount mismatch for %s: expected %s, got %s", c.pk, c.amount, _amount)
            return f"{where}-checking"
        if status == "PENDING":
            _hold(c, capture_id)
            return f"{where}-pending"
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


@require_POST
def pay_check(request):
    """The "we're checking" screen asks every few seconds how the payment this browser started ended.
    "" when there's nothing to say: it was settled and this browser is signed in already."""
    c = (Checkout.objects.filter(session_key=request.session.session_key, capture_started__isnull=False)
         .order_by("-capture_started").first()) if request.session.session_key else None
    return ok({"next": _settle(request, c) if c else ""})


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
