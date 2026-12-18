"""Households, added by their leader (D25)."""
import re
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.views.decorators.http import require_POST

from .. import mail, phones, rules
from ..auth_views import EMAIL_RE, issue, link_url, norm_email
from ..models import AuditEntry, Person
from ..util import as_id, audit, body, err, ok, signed_in


HOUSEHOLD_MAX = 6
# Each add emails an address the member typed. Adding and removing over and over mustn't make the
# club's mailbox a way to email strangers (pen test, 2026-12-18); a whole household fits in one day.
HOUSEHOLD_ADDS_PER_DAY = 8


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
    if AuditEntry.objects.filter(actor=lead, action="household-add", at__gte=timezone.now() - timedelta(days=1)).count() >= HOUSEHOLD_ADDS_PER_DAY:
        return err("You've added several people today. Please try again tomorrow, or ask a club officer.", 429)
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
