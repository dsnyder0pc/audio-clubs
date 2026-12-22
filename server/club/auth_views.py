"""Signing in with no reusable password.

1. Email: a 6-digit code (the main path, see DESIGN.md D1) and a tap-to-confirm
   link, both single use. Self-requested: 30 minutes. Officer-sent: 7 days.
   The link carries its token in the URL fragment (#link:...), so it never
   reaches a server log, and opening it only shows a page: the member taps
   Sign in to use it, so email scanners that "click" links can't use it up.
2. Fingerprint or face (a passkey, via py_webauthn) after the first sign-in.
"""
import hmac
import json
import logging
import re
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
from webauthn import (base64url_to_bytes, generate_authentication_options, generate_registration_options,
                      options_to_json, verify_authentication_response, verify_registration_response)
from webauthn.helpers import bytes_to_base64url
from webauthn.helpers.exceptions import InvalidAuthenticationResponse, InvalidRegistrationResponse
from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
                                      ResidentKeyRequirement, UserVerificationRequirement)

from . import geo, mail, rules
from .models import Passkey, Person, SignIn
from .util import as_id, audit, body, client_ip, current_person, err, ok, sign_in, signed_in

log = logging.getLogger(__name__)

EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+$")
LANDINGS = {"renew", "profile", "card", "members", "sc"}


def norm_email(s):
    return s.strip().lower()[:254] if isinstance(s, str) else ""


SIGN_IN_KINDS = ("self", "officer")  # never "email": that code only confirms a new address


def code_matches(signin, code):
    return hmac.compare_digest(signin.code_hash, _code_hash(signin.token_hash, code))


def pending_email(p):
    """The new address a member asked to change to and hasn't confirmed yet, if any."""
    s = SignIn.objects.filter(person=p, kind="email", used_at__isnull=True, replaced=False,
                              expires__gt=timezone.now()).order_by("-created").first()
    return s.email if s else None


def _code_hash(signin_token_hash, code):
    return hmac.new(settings.SECRET_KEY.encode(), f"{signin_token_hash}:{code}".encode(), "sha256").hexdigest()


def issue(person, email, kind, purpose="", issued_by=None, ip=None, life=None):
    """Create a sign-in and return (token, code). Earlier unused ones of the
    same kind for this address stop working."""
    SignIn.objects.filter(email=email, kind=kind, used_at__isnull=True, replaced=False).update(replaced=True)
    token = secrets.token_urlsafe(32)
    code = f"{secrets.randbelow(10**6):06d}"
    th = SignIn.hash(token)
    life = life or (timedelta(days=settings.OFFICER_LINK_DAYS) if kind == "officer" else timedelta(minutes=settings.SELF_LINK_MINUTES))
    SignIn.objects.create(email=email, person=person, kind=kind, purpose=purpose, token_hash=th,
                          code_hash=_code_hash(th, code), issued_by=issued_by, ip=ip,
                          expires=timezone.now() + life)
    return token, code


def link_url(token):
    return f"{settings.MEMBERS_URL}#link:{token}"


def signin_email(person, token, code, kind="self", issued_by=None, purpose=""):
    if kind == "officer":
        why = {"renew": "renew your membership"}.get(purpose, "sign in to the club app")
        lead = f"{issued_by.name} sent you this so you can {why}."
        life = f"They work once, until {fmt_date(timezone.localdate() + timedelta(days=settings.OFFICER_LINK_DAYS))}."
    else:
        lead = "You asked to sign in to the AZAVClub app."
        life = f"They work once, for {settings.SELF_LINK_MINUTES} minutes."
    letter = (mail.Letter(person.first).p(lead).code(code)
              .p("Type the code into the app where you asked for it. Or tap the button to sign in on this phone or computer."
                 if kind != "officer" else
                 "Tap the button to sign in on this phone or computer. Or, on the club app's Sign in screen, "
                 "tap \"I already have a code\" and type the code.")
              .button("Sign in to the club app", link_url(token))
              .small(f"{life} If you didn't expect this email, you can ignore it. Nobody can sign in without the code or link."))
    # The subject says what the email is for, never the code itself (owner, 2026-12-13): a number in
    # the subject looks like spam to some filters, and the code is the first thing in the email.
    subject = ("Your AZAVClub sign-in code" if kind != "officer" else
               "Renew your AZAVClub membership" if purpose == "renew" else "Sign in to the AZAVClub app")
    mail.send(person.inbox, subject, letter)


def fmt_date(d):
    return f"{d:%A, %B} {d.day}, {d.year}"


def person_json(p):
    return {
        "id": p.pk, "name": p.name, "nickname": p.nickname, "first": p.first, "email": p.inbox, "shares_email": p.shares_email, "phone": p.phone, "texts": p.texts,
        "addresses": p.addresses, "interests": p.interests, "system_note": p.system_note,
        "sharing": p.sharing, "auto_renew": p.auto_renew, "portrait": p.portrait or None,
        "card_url": f"{settings.SITE_URL}/c/{p.card_token}",
        "membership": rules.summary(p), "roles": p.roles_now(), "home": geo.home_status(p),
        "email_pending": pending_email(p),
        "household": _household(p),
        "passkeys": [{"id": k.pk, "credential": k.credential_id_b64, "device": k.device,
                      # Arizona dates, not the server's UTC date (after 5 PM here it's already tomorrow in UTC).
                      "created": timezone.localdate(k.created).isoformat(),
                      "last_used": timezone.localdate(k.last_used).isoformat() if k.last_used else None}
                     for k in p.passkeys.order_by("created")],
    }


def _portrait_contact(p):
    """Signed in only: whom to send a selfie to, or to ask about changing a portrait."""
    from .portraits import contact
    return contact() if p else None


def _selfie_sent(p):
    from .member_views import selfie_sent
    return selfie_sent(p)


def _household(p):
    from .member_views import household_json
    return household_json(p)


def _pending(p):
    """A renewal PayPal is still holding (a bank payment) or hasn't answered about ("checking"), so the
    app doesn't ask for another."""
    from .models import Checkout
    c = Checkout.unfinished().filter(person=p).first() if p else None
    return {"amount": str(c.amount), "since": timezone.localtime(c.since).date().isoformat(),
            "checking": not c.pending_since} if c else None


@require_GET
@ensure_csrf_cookie
def me(request):
    p = current_person(request)
    from . import paypal
    return ok({
        "signed_in": bool(p), "person": person_json(p) if p else None, "pending": _pending(p),
        "today": rules.today().isoformat(), "dues": str(rules.dues()),
        "grace_days": settings.GRACE_DAYS, "soon_days": settings.SOON_DAYS,
        "paypal": paypal.mode(), "mail": settings.MAIL_BACKEND, "poc": settings.POC,
        # The test site holds real members and emails only its testers (DESIGN.md D15).
        "real_members": settings.POC and bool(settings.MAIL_ONLY_TO),
        "club_email": settings.CLUB_EMAIL, "next_meeting": settings.NEXT_MEETING,
        # The weekly Zoom call (D37). Its link only for welcomed members in good standing: someone
        # admits people by sight, so a newcomer the club hasn't met would wait in the waiting room.
        "zoom_chat": settings.ZOOM_CHAT,
        "zoom_chat_url": settings.ZOOM_CHAT_URL if settings.ZOOM_CHAT and p and rules.named(p) else "",
        "renew_window": settings.RENEW_WINDOW_DAYS,
        # Who members send a selfie to for their portrait (DESIGN.md D27), or about changing one.
        "portrait_contact": _portrait_contact(p), "selfie_sent": _selfie_sent(p),
        # Public by design: PayPal's script on the page needs it to show its buttons.
        "paypal_client_id": settings.PAYPAL_CLIENT_ID if paypal.mode() in ("sandbox", "live") else "",
    })


@require_POST
def email_request(request):
    data = body(request)
    email = norm_email(data.get("email"))
    nxt = data.get("next")
    purpose = nxt if isinstance(nxt, str) and nxt in LANDINGS else ""
    if not EMAIL_RE.match(email):
        return err("Please enter the email address the club has for you.")
    since = timezone.now()
    ip = client_ip(request)
    if SignIn.objects.filter(email=email, kind="self", created__gte=since - timedelta(minutes=15)).count() >= settings.EMAIL_REQUESTS_PER_15_MIN:
        return err("We've sent several codes to this address in the last few minutes. Please use the newest one, or try again in 15 minutes.", 429)
    if ip and SignIn.objects.filter(ip=ip, created__gte=since - timedelta(hours=1)).count() >= settings.EMAIL_REQUESTS_PER_HOUR_IP:
        return err("Too many sign-in requests from here. Please try again in an hour.", 429)
    if SignIn.objects.filter(email=email, kind="self", created__gte=since - timedelta(days=1)).count() >= settings.EMAIL_REQUESTS_PER_DAY:
        return err("We've sent this address a lot of codes today. Please use the newest one, try again tomorrow, or ask an officer.", 429)
    person = Person.objects.filter(email=email).first()
    try:
        if person and person.removed_on:
            # Off the roster (D26). Nothing to sign in to; the inbox's owner already knows they were a member.
            SignIn.objects.create(email=email, kind="self", token_hash=SignIn.hash(secrets.token_urlsafe(32)),
                                  ip=ip, expires=since, replaced=True)
            mail.send(email, "Signing in to AZAVClub", mail.Letter()
                      .p("Someone asked to sign in to the AZAVClub app with this email address, "
                         "but the club's records show this membership has ended.")
                      .p("If you'd like to be a member again, any club officer can help at a meeting.")
                      .small("If it wasn't you, you can ignore this email."))
        elif person:
            token, code = issue(person, email, "self", purpose, ip=ip)
            signin_email(person, token, code)
        else:
            # Count it toward the limits, then tell the address owner what happened.
            SignIn.objects.create(email=email, kind="self", token_hash=SignIn.hash(secrets.token_urlsafe(32)),
                                  ip=ip, expires=since, replaced=True)
            unknown_today = SignIn.objects.filter(person__isnull=True, created__gte=since - timedelta(days=1)).count()
            if unknown_today > settings.UNKNOWN_EMAILS_PER_DAY:
                log.warning("not sending a 'not on file' email: %s today", unknown_today)
                return ok({"sent_to": email, "minutes": settings.SELF_LINK_MINUTES})
            mail.send(email, "Signing in to AZAVClub", mail.Letter()
                      .p("Someone asked to sign in to the AZAVClub app with this email address, "
                         "but the club doesn't have it on file.")
                      .p("If it was you, the club may have a different address for you. Any officer can help at a meeting.")
                      .button("Join the club", f"{settings.MEMBERS_URL}#join")
                      .small("If it wasn't you, you can ignore this email."))
    except mail.MailError:
        return err("We couldn't send the email just now. Please try again in a few minutes, or ask an officer.", 503)
    # Same answer either way, so this screen can't be used to find out who's a member.
    return ok({"sent_to": email, "minutes": settings.SELF_LINK_MINUTES})


@require_POST
def code_signin(request):
    data = body(request)
    email = norm_email(data.get("email"))
    code = re.sub(r"\D", "", str(data.get("code", "")))
    if len(code) != 6:
        return err("The code has 6 digits.")
    with transaction.atomic():
        s = (SignIn.objects.select_for_update().filter(email=email, kind__in=SIGN_IN_KINDS, used_at__isnull=True, replaced=False,
                                                       expires__gt=timezone.now(), person__isnull=False)
             .order_by("-created").first())
        if not s:
            return err("That code has expired or was already used. Ask for a new one.", 400, expired=True)
        if s.attempts >= settings.CODE_ATTEMPTS:
            return err("Too many tries with that code. Ask for a new one.", 400, expired=True)
        wrong_today = (SignIn.objects.filter(email=email, used_at__isnull=True, created__gte=timezone.now() - timedelta(days=1))
                       .aggregate(n=Sum("attempts"))["n"] or 0)
        if wrong_today >= settings.CODE_FAILURES_PER_DAY:
            return err("For safety, signing in with a code is paused for this address until tomorrow. "
                       "The link in the email still works, or an officer can help.", 429, expired=True)
        s.attempts += 1
        if not hmac.compare_digest(s.code_hash, _code_hash(s.token_hash, code)):
            s.save(update_fields=["attempts"])
            left = settings.CODE_ATTEMPTS - s.attempts
            return err(f"That code doesn't match. Check the newest email and try again." + (f" {left} tries left." if left <= 2 else ""), 400)
        s.used_at = timezone.now()
        s.save(update_fields=["attempts", "used_at"])
    return _signed_in_from_inbox(request, s, "code")


# ---------- One inbox, two people (DESIGN.md D25) ----------
# A household member may use their leader's email address. A code or link someone asked for
# then proves only that they read that inbox, which both people do, so they say who they are.
PICK_MINUTES = 10


def _sharers(p):
    return ([p] + list(p.household.filter(email__isnull=True, removed_on__isnull=True).order_by("name"))
            if not p.household_of_id else [p])


def _signed_in_from_inbox(request, s, how):
    if s.person.removed_on:  # taken off the roster after this code was sent (D26)
        return err("That code has expired or was already used. Ask for a new one.", 400, expired=True)
    people = _sharers(s.person) if s.kind == "self" else [s.person]
    if len(people) == 1:
        sign_in(request, s.person, how)
        return ok({"next": s.purpose, "person": person_json(s.person)})
    request.session.cycle_key()
    request.session.pop("person_id", None)
    request.session["pick"] = {"ids": [x.pk for x in people], "how": how, "next": s.purpose,
                               "until": (timezone.now() + timedelta(minutes=PICK_MINUTES)).isoformat()}
    return ok({"next": s.purpose, "pick": [{"id": x.pk, "name": x.name, "first": x.first} for x in people]})


@require_POST
def pick(request):
    """Who's using the app, after a code or link from an inbox two people share."""
    w = request.session.get("pick") or {}
    pk = as_id(body(request).get("id"))
    if not w or timezone.now().isoformat() > w.get("until", ""):  # (ISO times in UTC compare as text)
        request.session.pop("pick", None)
        return err("That took a while, so please ask for a new code.", 410, expired=True)
    if pk not in w.get("ids", []):
        return err("Please pick one of the names shown.", 400)
    p = Person.objects.filter(pk=pk, removed_on__isnull=True).first()
    if not p:
        return err("Not found.", 404)
    sign_in(request, p, w.get("how", "code"))  # which also uses up the choice
    return ok({"next": w.get("next", ""), "person": person_json(p)})


def _link(token):
    return SignIn.objects.select_related("person", "issued_by").filter(token_hash=SignIn.hash(token or ""), kind__in=SIGN_IN_KINDS).first()


@require_GET
def link_peek(request, token):
    s = _link(token)
    if not s or not s.person:
        return err("This link isn't valid. Ask for a new one.", 404)
    if not s.usable():
        why = "used" if s.used_at else "replaced" if s.replaced else "expired"
        return err({"used": "This link was already used.", "replaced": "A newer email replaced this link.",
                    "expired": "This link has expired."}[why], 410, why=why)
    returning = SignIn.objects.filter(person=s.person, used_at__isnull=False).exists()
    people = _sharers(s.person) if s.kind == "self" else [s.person]
    # One inbox, two people: greet them both; they pick a name after the tap.
    join = lambda xs: " or ".join(xs)
    return ok({"name": join([x.name for x in people]), "first": join([x.first for x in people]), "email": s.email, "kind": s.kind,
               "purpose": s.purpose, "returning": returning, "expires": timezone.localtime(s.expires).isoformat(),
               "issued_by": s.issued_by.name if s.issued_by else None,
               "issued_by_roles": s.issued_by.roles_now() if s.issued_by else []})


@require_POST
def link_confirm(request, token):
    with transaction.atomic():
        s = SignIn.objects.select_for_update().filter(token_hash=SignIn.hash(token or ""), kind__in=SIGN_IN_KINDS).first()
        if not s or not s.person or not s.usable():
            return err("This link no longer works. Ask for a new one.", 410)
        s.used_at = timezone.now()
        s.save(update_fields=["used_at"])
    return _signed_in_from_inbox(request, s, "link")


@require_POST
def sign_out(request):
    request.session.flush()
    return ok()


@require_POST
@signed_in
def sign_out_others(request):
    """Sign out on every phone and computer but this one (D1): for a library or a friend's computer
    left signed in. Fingerprint or face stays set up wherever it was; Remove on Profile does that."""
    with transaction.atomic():
        p = Person.objects.select_for_update().get(pk=request.person.pk)
        p.session_epoch += 1
        p.save(update_fields=["session_epoch"])
    request.session["epoch"] = p.session_epoch
    audit(request, "members", "signout-others", p)
    return ok()


# ---------- Fingerprint or face (passkeys) ----------

def _origin():
    return settings.SITE_URL


@require_POST
@signed_in
def passkey_register_options(request):
    p = request.person
    opts = generate_registration_options(
        rp_id=settings.RP_ID, rp_name=settings.RP_NAME, user_id=bytes(p.user_handle),
        # The name first: on a tablet a couple shares, the device's list must tell them apart.
        user_name=f"{p.name} ({p.inbox})", user_display_name=p.name,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED, user_verification=UserVerificationRequirement.PREFERRED),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=bytes(k.credential_id)) for k in p.passkeys.all()],
    )
    request.session["reg_challenge"] = bytes_to_base64url(opts.challenge)
    return ok(json.loads(options_to_json(opts)))


@require_POST
@signed_in
def passkey_register_verify(request):
    data = body(request)
    challenge = request.session.pop("reg_challenge", None)
    if not challenge:
        return err("Please start again.")
    cred = data.get("credential")
    if not isinstance(cred, dict):
        return err("Your phone's answer didn't check out. Please try again.")
    try:
        v = verify_registration_response(credential=cred, expected_challenge=base64url_to_bytes(challenge),
                                         expected_rp_id=settings.RP_ID, expected_origin=_origin())
    except Exception as e:  # any malformed answer is refused the same way; details go to the log only
        log.info("passkey registration refused: %s", e)
        return err("Your phone's answer didn't check out. Please try again.")
    k = Passkey.objects.create(person=request.person, credential_id=v.credential_id,
                               credential_id_b64=bytes_to_base64url(v.credential_id), public_key=v.credential_public_key,
                               sign_count=v.sign_count, device=str(data.get("device", ""))[:120])
    # Who can sign in to an account is a security fact: if someone got in and added their own
    # fingerprint or face, the audit log shows when and on what device (D21, OWASP A09).
    audit(request, "members", "passkey-add", request.person, detail=k.device)
    return ok({"id": k.pk, "credential": k.credential_id_b64})


@require_POST
def passkey_login_options(request):
    opts = generate_authentication_options(rp_id=settings.RP_ID, user_verification=UserVerificationRequirement.PREFERRED)
    request.session["auth_challenge"] = bytes_to_base64url(opts.challenge)
    return ok(json.loads(options_to_json(opts)))


@require_POST
def passkey_login_verify(request):
    data = body(request)
    cred = data.get("credential")
    cred = cred if isinstance(cred, dict) else {}
    challenge = request.session.pop("auth_challenge", None)
    if not challenge:
        return err("Please start again.")
    k = Passkey.objects.select_related("person").filter(credential_id_b64=str(cred.get("id", "")),
                                                        person__removed_on__isnull=True).first()
    if not k:
        return err("This phone's fingerprint or face sign-in isn't on file anymore. Use an emailed code instead.", 400, unknown=True)
    try:
        resp = cred.get("response")
        handle = resp.get("userHandle") if isinstance(resp, dict) else None
        if handle and base64url_to_bytes(handle) != bytes(k.person.user_handle):
            return err("That sign-in doesn't match. Use an emailed code instead.")
        v = verify_authentication_response(credential=cred, expected_challenge=base64url_to_bytes(challenge),
                                           expected_rp_id=settings.RP_ID, expected_origin=_origin(),
                                           credential_public_key=bytes(k.public_key), credential_current_sign_count=k.sign_count)
    except Exception as e:  # any malformed answer is refused the same way; details go to the log only
        log.info("passkey sign-in refused: %s", e)
        return err("Your phone's answer didn't check out. Please try again.")
    k.sign_count, k.last_used = v.new_sign_count, timezone.now()
    k.save(update_fields=["sign_count", "last_used"])
    sign_in(request, k.person, "passkey")
    return ok({"person": person_json(k.person)})


@require_POST
@signed_in
def passkey_delete(request, pk):
    k = Passkey.objects.filter(person=request.person, pk=pk).first()
    if not k:
        return ok({"deleted": 0})
    device = k.device
    k.delete()
    audit(request, "members", "passkey-remove", request.person, detail=device)
    return ok({"deleted": 1})
