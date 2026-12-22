"""The club's records. One Person table for members, candidates and officers alike;
roles connect a person to the SC and Communications apps."""
import hashlib
import json
import secrets
from datetime import date

from django.db import models
from django.utils import timezone

CARD_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I


def new_card_token():
    pick = lambda n: "".join(secrets.choice(CARD_ALPHABET) for _ in range(n))
    return f"{pick(4)}-{pick(4)}"


def new_user_handle():
    return secrets.token_bytes(32)


def new_checkout_id():
    return secrets.token_urlsafe(16)


class Person(models.Model):
    name = models.CharField(max_length=120)
    nickname = models.CharField(max_length=60, blank=True)
    # Stored lowercased. Empty (None) only for a household member who uses their leader's
    # address (DESIGN.md D25): an email belongs to one membership. Send mail to `inbox`.
    email = models.EmailField(unique=True, null=True, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    # The member says their phone can get texts, and they don't mind texts from members they share
    # the number with (DESIGN.md D34). Off until they say so; a Site admin may set it for them.
    texts = models.BooleanField(default=False)
    addresses = models.JSONField(default=list, blank=True)  # up to 2: {line1,line2,city,state,zip,season}
    interests = models.JSONField(default=list, blank=True)
    system_note = models.CharField(max_length=500, blank=True)  # SYSTEM_MAX in member_views
    # {email, phone}: off by default; {days, times}: picking any shares them, like interests (D34)
    sharing = models.JSONField(default=dict, blank=True)
    # Map point of the Arizona home, for drive times only (club/geo.py). Never sent to a browser.
    home_lat = models.FloatField(null=True, blank=True)
    home_lon = models.FloatField(null=True, blank=True)
    home_key = models.CharField(max_length=16, blank=True)  # which address the point is for
    home_manual = models.BooleanField(default=False)  # placed by an officer; lookups leave it alone

    # Membership. term_end is the last day of the paid year.
    member_since = models.PositiveIntegerField(null=True, blank=True)
    lifetime = models.BooleanField(default=False)
    # An Industry member (bylaws, Chapter 4): bestowed by the Steering Committee on people or
    # organizations devoted to high-end audio or video. No dues, no vote; they get the newsletter
    # and may serve on the SC (DESIGN.md D36). Like lifetime, it never expires.
    industry = models.BooleanField(default=False)
    term_start = models.DateField(null=True, blank=True)
    term_end = models.DateField(null=True, blank=True)
    awaiting_welcome = models.BooleanField(default=False)  # joined in the app, not yet welcomed (D19): no names yet
    paid_on = models.DateTimeField(null=True, blank=True)  # first payment, exact time
    approved_on = models.DateField(null=True, blank=True)  # the day the club welcomed them (D19)
    auto_renew = models.BooleanField(default=False)
    # A household member (DESIGN.md D25): their membership comes with this leader's. Only the leader
    # adds them (or an officer). No dues of their own, no vote, no reminders. Null: their own membership.
    household_of = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="household")

    # Off the roster (DESIGN.md D26): moved away, died, left or removed by the SC. The record stays,
    # because payments and the audit log point at it, but the person is gone from every list, can't
    # sign in, and their card no longer works. A test or duplicate record also has its details erased.
    REMOVED_REASONS = [("moved", "Moved away"), ("died", "Passed away"), ("left", "Asked to leave the club"),
                       ("sc", "Removed by the Steering Committee"), ("duplicate", "A test or duplicate record"),
                       ("other", "Another reason")]
    removed_on = models.DateField(null=True, blank=True)
    removed_reason = models.CharField(max_length=10, choices=REMOVED_REASONS, blank=True)
    removed_note = models.CharField(max_length=200, blank=True)
    removed_by = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    # What the membership spreadsheet said at the last import (club/roster.py), so a later import
    # changes only what the sheet changed and never what the member has since changed in the app.
    sheet_row = models.JSONField(default=dict, blank=True)
    # For a record made on the test site rather than loaded from the club's spreadsheet: True for a
    # test account that stays behind at the move to production, False for a real person who moves
    # (a household member a real member added), None for not sorted yet. Joining through the app on
    # the test site marks True, since no real money moves there. See `manage.py test_accounts`.
    test_account = models.BooleanField(null=True, blank=True, default=None)
    # The member's drawn portrait (DESIGN.md D27): a random name for its files under MEDIA_ROOT/portraits,
    # served only through the API to people who may see this person's name. Empty: no portrait.
    portrait = models.CharField(max_length=32, blank=True)
    card_token = models.CharField(max_length=9, unique=True, default=new_card_token)
    user_handle = models.BinaryField(max_length=32, default=new_user_handle)
    # "Sign out everywhere else" (D1) adds one; a session made under an older number no longer works.
    session_epoch = models.PositiveIntegerField(default=0)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    # A household lives at its leader's addresses (owner, 2026-12-16, DESIGN.md D25): a household
    # member's copy always matches the leader's, and a change to the leader's reaches them all.
    HOME_FIELDS = ("addresses", "home_lat", "home_lon", "home_key", "home_manual")

    def save(self, *args, **kwargs):
        # Every phone number is stored as 602-555-0123, however it got here (club/phones.py).
        # Screens refuse what can't be tidied; anything else (an import) is kept as it was.
        from .phones import tidy_or_keep
        self.phone = tidy_or_keep(self.phone)
        fields = kwargs.get("update_fields")
        touches_home = fields is None or bool(set(fields) & set(self.HOME_FIELDS))
        if self.household_of_id and touches_home:
            lead = Person.objects.filter(pk=self.household_of_id).values(*self.HOME_FIELDS).first()
            if lead:
                for f in self.HOME_FIELDS:
                    setattr(self, f, lead[f])
                if fields is not None:
                    kwargs["update_fields"] = set(fields) | set(self.HOME_FIELDS)
        super().save(*args, **kwargs)
        if not self.household_of_id and touches_home:
            Person.objects.filter(household_of_id=self.pk).update(**{f: getattr(self, f) for f in self.HOME_FIELDS})

    @property
    def first(self):
        return self.nickname or self.name.split()[0]

    @property
    def inbox(self):
        """Where this person's email goes: their own address, or their household leader's."""
        if self.email:
            return self.email
        return self.household_of.email if self.household_of_id else ""

    @property
    def erased(self):
        return self.removed_reason == "duplicate"

    @property
    def shares_email(self):
        return not self.email and bool(self.household_of_id)

    def roles_now(self):
        today = timezone.localdate()
        return sorted({r.role for r in self.roles.all() if r.start <= today and (r.end is None or r.end >= today)})


class Role(models.Model):
    ROLES = [
        ("admin", "Site admin"),
        ("president", "President"),
        ("vice_president", "Vice President"),
        ("treasurer", "Treasurer"),
        ("secretary", "Secretary"),
        ("sc_member", "Steering Committee member"),
        ("webmaster", "Webmaster"),
        ("editor", "Newsletter editor"),
        ("greeter", "Greeter"),
        ("welcome_caller", "Welcome caller"),
    ]
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="roles")
    role = models.CharField(max_length=20, choices=ROLES)
    start = models.DateField(default=date.today)
    end = models.DateField(null=True, blank=True)  # access ends the day a term ends


class Payment(models.Model):
    METHODS = [("paypal", "PayPal"), ("cash", "Cash"), ("check", "Check"), ("pretend", "Pretend PayPal"),
               ("other", "Other")]
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="payments")
    purpose = models.CharField(max_length=10, choices=[("join", "Join"), ("renew", "Renew")])
    amount = models.DecimalField(max_digits=7, decimal_places=2)
    method = models.CharField(max_length=10, choices=METHODS)
    check_number = models.CharField(max_length=20, blank=True)
    paypal_order_id = models.CharField(max_length=40, blank=True)
    paypal_capture_id = models.CharField(max_length=40, blank=True)
    paid_at = models.DateTimeField(default=timezone.now)  # exact: the transition clause uses it
    recorded_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    term_end_after = models.DateField(null=True, blank=True)
    # "sheet:2026" for a payment loaded from that year's tab of the membership spreadsheet:
    # one per person and tab, so importing the sheet again updates it instead of adding another.
    source = models.CharField(max_length=20, blank=True, db_index=True)
    # Cash or a check someone other than the Treasurer took, until it reaches the Treasurer (D29).
    handoff = models.ForeignKey("Handoff", null=True, blank=True, on_delete=models.SET_NULL, related_name="payments")


class Handoff(models.Model):
    """Cash and checks one SC member collected, on their way to the Treasurer (DESIGN.md D29). The
    collector names the day they expect to hand it over; both get reminders until the Treasurer
    marks it received and deposited."""
    collector = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
    planned_on = models.DateField(null=True, blank=True)
    changes = models.PositiveSmallIntegerField(default=0)  # new days after the first one
    created_at = models.DateTimeField(default=timezone.now)
    done_at = models.DateTimeField(null=True, blank=True)
    done_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    collector_reminded_on = models.DateField(null=True, blank=True)


class Checkout(models.Model):
    """A PayPal order in progress. Join data waits here until payment is captured,
    so nobody becomes a record before they've paid."""
    id = models.CharField(primary_key=True, max_length=32, default=new_checkout_id)
    purpose = models.CharField(max_length=10)
    person = models.ForeignKey(Person, null=True, blank=True, on_delete=models.CASCADE)
    join_data = models.JSONField(null=True, blank=True)
    amount = models.DecimalField(max_digits=7, decimal_places=2)
    auto_renew = models.BooleanField(default=False)
    paypal_order_id = models.CharField(max_length=40, blank=True)
    session_key = models.CharField(max_length=64, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    completed = models.DateTimeField(null=True, blank=True)
    result_person = models.ForeignKey(Person, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # A bank payment (eCheck) waits at PayPal for a few business days. Until it clears,
    # the checkout is pending; check_pending_payments finishes it or marks it failed.
    paypal_capture_id = models.CharField(max_length=40, blank=True)
    pending_since = models.DateTimeField(null=True, blank=True)
    failed = models.DateTimeField(null=True, blank=True)
    # When we asked PayPal to take the money. Saved before asking and cleared if PayPal says no, so if the
    # answer never comes (a timeout, a restart), someone goes back to PayPal to find out (pen test, 2026-12-21).
    capture_started = models.DateTimeField(null=True, blank=True)

    @property
    def since(self):
        """When the member paid, as far as we know."""
        return self.pending_since or self.capture_started

    @property
    def email(self):
        return self.join_data["email"] if self.purpose == "join" else self.person.email

    @property
    def first(self):
        if self.purpose != "join":
            return self.person.first
        return (self.join_data.get("nickname") or self.join_data["name"].split()[0]).strip()

    @classmethod
    def waiting(cls):
        """Payments PayPal is still holding."""
        return cls.objects.filter(pending_since__isnull=False, completed__isnull=True, failed__isnull=True)

    @classmethod
    def unsure(cls):
        """Payments we asked PayPal to take without hearing back. The money may or may not have moved."""
        return cls.objects.filter(capture_started__isnull=False, pending_since__isnull=True,
                                  completed__isnull=True, failed__isnull=True)

    @classmethod
    def unfinished(cls):
        """Both kinds: nobody with one of these should be asked to pay again."""
        return cls.waiting() | cls.unsure()


class SignIn(models.Model):
    """One emailed (or officer-issued) way in: a 6-digit code and a tap-to-confirm
    link, both single use. Only hashes are stored."""
    email = models.EmailField()
    person = models.ForeignKey(Person, null=True, blank=True, on_delete=models.CASCADE)
    # "email": a code that confirms a member's new email address (DESIGN.md D14). It never signs
    # anyone in: code_signin and the link screens accept only "self" and "officer".
    kind = models.CharField(max_length=10, choices=[("self", "Asked for it"), ("officer", "Sent by an officer"),
                                                    ("email", "Confirms a new email address")])
    purpose = models.CharField(max_length=20, blank=True)  # where to land: renew, profile, sc...
    token_hash = models.CharField(max_length=64, unique=True)
    code_hash = models.CharField(max_length=64, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    issued_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    ip = models.GenericIPAddressField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    expires = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    replaced = models.BooleanField(default=False)

    @staticmethod
    def hash(value):
        return hashlib.sha256(value.encode()).hexdigest()

    def usable(self):
        return not self.used_at and not self.replaced and self.expires > timezone.now()


class Passkey(models.Model):
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="passkeys")
    credential_id = models.BinaryField(max_length=1024)
    credential_id_b64 = models.CharField(max_length=1400, unique=True)
    public_key = models.BinaryField()
    sign_count = models.PositiveBigIntegerField(default=0)
    device = models.CharField(max_length=120, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    last_used = models.DateTimeField(null=True, blank=True)


class CheckIn(models.Model):
    KINDS = [("member", "Member"), ("guest", "Guest, first visit"), ("speaker", "Invited speaker or host")]
    day = models.DateField(default=timezone.localdate)
    at = models.DateTimeField(default=timezone.now)
    person = models.ForeignKey(Person, null=True, blank=True, on_delete=models.CASCADE)
    guest_name = models.CharField(max_length=120, blank=True)
    guest_email = models.EmailField(blank=True)
    kind = models.CharField(max_length=10, choices=KINDS)
    by = models.ForeignKey(Person, null=True, on_delete=models.SET_NULL, related_name="+")


class WelcomeCall(models.Model):
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="calls")
    by = models.ForeignKey(Person, null=True, on_delete=models.SET_NULL, related_name="+")
    at = models.DateTimeField(default=timezone.now)
    outcome = models.CharField(max_length=40)
    note = models.TextField(blank=True)


class Met(models.Model):
    """One member's own record of another member whose club card they scanned at a gathering
    (DESIGN.md D28), or wrote a note about from the Members tab (D32), with a note only they can
    see. Nobody else, officers included, reads it. The owner may also let this one person see their
    email address or phone number when they don't share it with the whole club (D33). A row is one of
    the owner's people, so taking it off the list takes back what they shared too."""
    owner = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="met")
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="+")
    note = models.TextField(blank=True)
    share_email = models.BooleanField(default=False)  # the owner's email, for this person only (D33)
    share_phone = models.BooleanField(default=False)  # the owner's phone, for this person only
    scanned = models.BooleanField(default=True)  # False: only a note, from the Members tab (D32)
    first_at = models.DateTimeField(default=timezone.now)
    last_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner", "person"], name="met_once")]


class Setting(models.Model):
    """Small site switches kept in the database, such as pretend payments on the test site."""
    key = models.CharField(max_length=40, primary_key=True)
    value = models.JSONField()

    @classmethod
    def get(cls, key, default=None):
        row = cls.objects.filter(key=key).first()
        return row.value if row else default


class OutboxEmail(models.Model):
    """Every message the app sends. Bodies are kept only in the test outbox mode."""
    to = models.EmailField()
    subject = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    created = models.DateTimeField(auto_now_add=True)
    backend = models.CharField(max_length=10)
    status = models.CharField(max_length=10, default="queued")
    error = models.TextField(blank=True)


class Newsletter(models.Model):
    """One monthly issue: a PDF the newsletter editor uploads, emailed as a link to paid-up members
    on a schedule (club/newsletter.py, DESIGN.md D16)."""
    month = models.DateField(unique=True)  # the first of the issue's month
    file = models.CharField(max_length=80)  # under MEDIA_ROOT/newsletters/; the name holds a random part
    size = models.PositiveIntegerField(default=0)
    original_name = models.CharField(max_length=120, blank=True)  # as on the editor's computer, to check
    uploaded_by = models.ForeignKey(Person, null=True, on_delete=models.SET_NULL, related_name="+")
    uploaded_at = models.DateTimeField(default=timezone.now)
    send_at = models.DateTimeField()
    sent_at = models.DateTimeField(null=True, blank=True)  # when the last email went out
    problem = models.CharField(max_length=200, blank=True)  # why a due send is waiting, such as the club's email being down
    cover = models.CharField(max_length=80, blank=True)  # the public site's picture of page 1, under MEDIA_ROOT/files/covers/


class NewsletterSend(models.Model):
    """One member's copy of one issue, so a send interrupted part-way never emails anyone twice."""
    newsletter = models.ForeignKey(Newsletter, on_delete=models.CASCADE, related_name="sends")
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="+")
    at = models.DateTimeField(default=timezone.now)
    result = models.CharField(max_length=10)  # sent, held (test site) or failed

    class Meta:
        constraints = [models.UniqueConstraint(fields=["newsletter", "person"], name="one_copy_per_member")]


class AuditEntry(models.Model):
    """Append-only, hash-chained log of every view of member information.
    In production the app's database user gets INSERT and SELECT only."""
    at = models.DateTimeField(default=timezone.now)
    actor = models.ForeignKey(Person, null=True, on_delete=models.PROTECT, related_name="+")
    app = models.CharField(max_length=10)
    action = models.CharField(max_length=40)
    subject = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    detail = models.CharField(max_length=200, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=200, blank=True)
    session = models.CharField(max_length=16, blank=True)  # first 16 hex of a hash of the session key
    prev_hash = models.CharField(max_length=64)
    hash = models.CharField(max_length=64)

    def compute_hash(self):
        payload = json.dumps([self.at.isoformat(), self.actor_id, self.app, self.action, self.subject_id,
                              self.detail, self.ip, self.user_agent, self.session, self.prev_hash], sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()

    @classmethod
    def verify_chain(cls):
        """(count, id of the first bad entry or None, hash of the last entry)."""
        prev, broken, n = "0" * 64, None, 0
        for e in cls.objects.order_by("id").iterator():
            n += 1
            if broken is None and (e.prev_hash != prev or e.compute_hash() != e.hash):
                broken = e.pk
            prev = e.hash
        return n, broken, prev


class RenewalReminder(models.Model):
    """One renewal reminder email (club/reminders.py), so each goes out once per member and year.
    term_end ties it to the year being renewed: after a renewal the next year's reminders start fresh."""
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="reminders")
    term_end = models.DateField()
    stage = models.SmallIntegerField()  # days from term_end, as in REMINDER_DAYS
    at = models.DateTimeField(default=timezone.now)
    result = models.CharField(max_length=10)  # sent, or held (test site)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["person", "term_end", "stage"], name="one_reminder_per_stage")]


class SiteEvent(models.Model):
    """An event on the public site (DESIGN.md D39). The fields are the editor's draft, saved as it's
    typed; `live` is the copy on the website, set only by "Put it on the website" (None: not on it)."""
    KINDS = [("event", "Club event"), ("music", "Live music")]
    kind = models.CharField(max_length=10, choices=KINDS, default="event")
    day = models.DateField()
    time = models.CharField(max_length=40, blank=True)  # as words: "7 to 9 PM"
    title = models.CharField(max_length=120)
    place = models.CharField(max_length=200, blank=True)
    summary = models.TextField(blank=True)  # plain text: the first paragraph, shown on the home page
    body = models.TextField(blank=True)  # cleaned HTML (club/website.py, clean_html)
    picture = models.CharField(max_length=80, blank=True)  # under MEDIA_ROOT/files/pictures/
    picture_alt = models.CharField(max_length=300, blank=True)
    picture_w = models.PositiveIntegerField(default=0)
    picture_h = models.PositiveIntegerField(default=0)
    live = models.JSONField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(default=timezone.now)
    updated_by = models.ForeignKey(Person, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")


class SiteDocument(models.Model):
    """A PDF on the public site: an event review, or a newsletter issue from before the app sent
    them (issues the app sends are Newsletter rows). Public as soon as it's saved."""
    KINDS = [("review", "Event review"), ("newsletter", "Newsletter")]
    kind = models.CharField(max_length=12, choices=KINDS)
    title = models.CharField(max_length=160)
    day = models.DateField()  # a review's event date; an issue's month, as its first day
    caption = models.CharField(max_length=120, blank=True)  # in place of the date, such as "A buying guide"
    file = models.CharField(max_length=120)  # under MEDIA_ROOT/files/docs/
    cover = models.CharField(max_length=80, blank=True)  # under MEDIA_ROOT/files/covers/
    event = models.ForeignKey(SiteEvent, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviews")
    added_at = models.DateTimeField(default=timezone.now)
