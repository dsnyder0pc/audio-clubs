"""Load the club's membership spreadsheet into the database (manage.py import_roster).

The club's membership spreadsheet has one tab per year ("2026", "2025", ...), a row per person, with
the dues paid that year. Importing it is safe to repeat: a later copy of the sheet adds the new
people and payments and applies what changed, and nothing else.

Rules (2026-12-09, from the SC proposal's "Moving existing members over" and transition clause):
- The roster is everyone on the tabs from `since` on (default 2026). Earlier tabs say only when
  someone first appears ("member since") and the last year they paid, for those who haven't paid yet.
- Dues for a year up to 2026 are calendar-year dues: the term ends December 31 of that year.
  Dues for 2027 on are anniversary dues: twelve months from the day they were received.
- "Perpetual" or "Lifetime" in the tab's SC column makes a lifetime member, and "Industry" an
  Industry member (D36). Neither is ever taken away by a later import.
- A term is only ever extended, lifetime is never taken away, and nobody is ever deleted.
- Profile fields (name, email, phone, Arizona address) follow the sheet only until the member
  changes them in the app. Each person keeps a copy of what the sheet said last time
  (Person.sheet_row); a field that differs from that copy was changed in the app and is kept.
- One Payment per person and tab (Payment.source "sheet:2026"), corrected if the sheet changes.
  A payment with no date isn't recorded, since its date is what the transition clause needs.
"""
import re
from decimal import Decimal
from dataclasses import dataclass, field
from datetime import date, datetime, time

from django.db import transaction
from django.utils import timezone

from . import rules
from .auth_views import EMAIL_RE, norm_email
from .phones import tidy_or_keep
from .models import Payment, Person

FIRST_ANNIVERSARY_YEAR = rules.FIRST_ANNIVERSARY_YEAR  # from 2027 on, dues run twelve months from the day received
STATES = {"ARIZONA": "AZ", "ARIZ": "AZ", "CAL": "CA", "CALIF": "CA", "CALIFORNIA": "CA", "COLO": "CO",
          "MINN": "MN", "NEV": "NV", "WASH": "WA", "ILL": "IL", "MICH": "MI", "WIS": "WI"}
INVISIBLE = re.compile(r"[​-‏‪-‮⁦-⁩﻿\xa0]")


# ---------- Reading the sheet ----------

def _text(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return re.sub(r"\s+", " ", INVISIBLE.sub(" ", str(v))).strip()


def _amount(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    m = re.search(r"\d+(\.\d+)?", _text(v).replace(",", ""))
    return float(m.group()) if m else None


def _date(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)) and not isinstance(v, bool) and 20000 < v < 80000:
        from openpyxl.utils.datetime import from_excel  # an Excel day number the cell lost its format for
        return from_excel(v).date()
    m = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})[/-](\d{2}|\d{4})", _text(v))
    if m:
        mo, d, y = (int(x) for x in m.groups())
        try:
            return date(y + 2000 if y < 100 else y, mo, d)
        except ValueError:
            return None
    return None


def _method(v):
    t = _text(v).lower()
    for k in ("paypal", "check", "cash"):
        if k in t:
            return k
    return "other" if t else ""


def _phone(v):
    return tidy_or_keep(_text(v))  # 602-555-0123, like every number in the apps (club/phones.py)


def _address(street, csz):
    """("1 Main St", "Sun City West, AZ 85375") -> {line1, line2, city, state, zip, season}, or None."""
    street, csz = _text(street), _text(csz)
    if not street and not csz:
        return None, ""
    m = re.fullmatch(r"(.*?)[,\s]+([A-Za-z]{2,}\.?)[,\s]+(\d{5}(?:-\d{4})?)", csz)
    if not m:
        return None, f"couldn't read the city, state and ZIP ({csz!r})"
    city, state, zip_code = m.group(1).strip(" ,"), m.group(2).rstrip(".").upper(), m.group(3)
    state = STATES.get(state, state)
    note = "" if len(state) == 2 else f"unknown state {state!r}"
    return {"line1": street, "line2": "", "city": city.title() if city.isupper() or city.islower() else city,
            "state": state, "zip": zip_code, "season": ""}, note


def _columns(header):
    """Map our names to column positions by header words, so a reordered sheet still reads."""
    h = [_text(c).lower() for c in header]
    def find(*words, exclude=()):
        for i, c in enumerate(h):
            if all(w in c for w in words) and not any(x in c for x in exclude):
                return i
        return None
    return {"first": find("first"), "last": find("last"), "amount": find("amount"),
            "method": find("method"), "sc": find("sc "), "email": find("email", exclude=("update",)),
            "new_email": find("update", "email"), "phone": find("phone"), "street": find("street"),
            "csz": find("city"), "date": find("date paid")}


@dataclass
class Row:
    year: int
    line: int  # the row number in Excel, for the report
    name: str
    email: str
    new_email: str
    phone: str
    address: dict | None
    amount: float | None
    method: str
    method_text: str
    paid: date | None
    sc: str
    notes: list = field(default_factory=list)

    @property
    def key(self):
        return self.new_email or self.email

    @property
    def lifetime(self):
        return bool(re.search(r"perpetual|lifetime", self.sc, re.I))

    @property
    def industry(self):
        return bool(re.search(r"industry", self.sc, re.I))

    @property
    def has_paid(self):
        return bool(self.amount and self.amount > 0) or self.lifetime or self.industry

    @property
    def free(self):
        """A lifetime or Industry row: no dues are owed, so none are recorded or expected."""
        return self.lifetime or self.industry


def read_workbook(path):
    """{year: [Row, ...]} for every tab named as a year."""
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True, read_only=True)
    tabs = {}
    for ws in wb.worksheets:
        if not re.fullmatch(r"\d{4}", ws.title.strip()):
            continue
        year = int(ws.title.strip())
        it = ws.iter_rows(values_only=True)
        cols = _columns(next(it, ()))
        if cols["first"] is None or cols["email"] is None:
            continue
        get = lambda r, k: r[cols[k]] if cols[k] is not None and cols[k] < len(r) else None
        rows = []
        for n, r in enumerate(it, start=2):
            name = _text(f"{_text(get(r, 'first'))} {_text(get(r, 'last'))}")
            if not name:
                continue
            addr, addr_note = _address(get(r, "street"), get(r, "csz"))
            new = norm_email(_text(get(r, "new_email")))
            row = Row(year=year, line=n, name=name, email=norm_email(_text(get(r, "email"))),
                      new_email=new if EMAIL_RE.match(new or "") else "", phone=_phone(get(r, "phone")),
                      address=addr, amount=_amount(get(r, "amount")), method=_method(get(r, "method")),
                      method_text=_text(get(r, "method")), paid=_date(get(r, "date")), sc=_text(get(r, "sc")))
            if addr_note:
                row.notes.append(addr_note)
            rows.append(row)
        tabs[year] = rows
    return tabs


# ---------- Working out each person ----------

def term_for(row):
    """(start, end) of the membership that row's dues paid for, or None."""
    if not row.has_paid or row.free:
        return None
    if row.year < FIRST_ANNIVERSARY_YEAR:
        return date(row.year, 1, 1), date(row.year, 12, 31)
    if not row.paid:
        return None  # anniversary dues need the day they were received
    return row.paid, rules.add_year(row.paid)


@dataclass
class Entry:
    """One person as the whole workbook describes them."""
    key: str
    rows: list  # their rows on the roster tabs, oldest first
    since: int | None = None  # first year on any tab
    last_paid_row: Row | None = None  # the latest row with dues paid, any tab
    issues: list = field(default_factory=list)

    @property
    def latest(self):
        return self.rows[-1]


def build_roster(tabs, since=2026):
    entries, seen_line = {}, {}
    alias = {}  # old email -> new email, from the "Update Email" column
    for year in sorted(tabs):
        for r in tabs[year]:
            if r.new_email and r.email:
                alias[r.email] = r.new_email
    resolve = lambda e: alias.get(e, e)
    first_year, last_paid = {}, {}
    for year in sorted(tabs):
        for r in tabs[year]:
            if not EMAIL_RE.match(r.email or "") and not r.new_email:
                continue
            k = resolve(r.key)
            first_year.setdefault(k, year)
            if r.has_paid:
                last_paid[k] = r
    skipped, sharers, seen_name = [], {}, {}
    for year in sorted(y for y in tabs if y >= since):
        for r in tabs[year]:
            if not r.new_email and not EMAIL_RE.match(r.email or ""):
                skipped.append((r, "no usable email address"))
                continue
            k = resolve(r.key)
            if (year, k) in seen_line:
                first = seen_name[(year, k)]
                if _same_name(first, r.name):
                    skipped.append((r, f"same email as row {seen_line[(year, k)]} on the {year} tab"))
                else:
                    # Two people on one tab with one email: a couple sharing an inbox. The second
                    # becomes a household member who uses the first one's address (DESIGN.md D25).
                    sharers[(k, r.name.strip().lower())] = (r, first)
                continue
            seen_line[(year, k)] = r.line
            seen_name[(year, k)] = r.name
            e = entries.setdefault(k, Entry(key=k, rows=[]))
            e.rows.append(r)
    for k, e in entries.items():
        e.since = first_year.get(k)
        e.last_paid_row = last_paid.get(k)
        for r in e.rows:
            e.issues += [f"{r.year} tab row {r.line}: {n}" for n in r.notes]
            if r.has_paid and not r.free and not r.paid:
                e.issues.append(f"{r.year} tab row {r.line}: dues paid, but no date, so no payment is recorded")
            if r.method == "other":
                e.issues.append(f"{r.year} tab row {r.line}: payment method {r.method_text!r} recorded as Other")
            if r.paid and r.has_paid and r.year < FIRST_ANNIVERSARY_YEAR and r.paid < date(r.year - 1, 10, 1):
                before = next((x for x in tabs.get(r.year - 1, []) if resolve(x.key) == k and x.paid == r.paid), None)
                e.issues.append(f"{r.year} tab row {r.line}: paid {r.paid:%b %-d, %Y}, before the fourth quarter of "
                                f"{r.year - 1}" + (f"; the {r.year - 1} tab shows the same payment, so this row may be "
                                                   f"carried over and {r.year} unpaid" if before else "")
                                + f". Counted for {r.year} because it's on that tab")
            if r.amount and 0 < r.amount < 35 and not r.free:
                e.issues.append(f"{r.year} tab row {r.line}: paid ${r.amount:.2f}")
    return list(entries.values()), skipped, list(sharers.items())


def _same_name(a, b):
    """The same person written two ways ("Bob Hennessey", "Robert Hennessey  ") or two people?
    Only the exact name, ignoring case and spaces, counts as the same: a nickname is a second
    person here, and the report says so, so whoever imports can check."""
    norm = lambda x: " ".join(str(x).lower().split())
    return norm(a) == norm(b)


# ---------- Applying it ----------

@dataclass
class Report:
    created: list = field(default_factory=list)
    updated: list = field(default_factory=list)  # (person name, [changes])
    unchanged: int = 0
    kept: list = field(default_factory=list)  # (person name, what the app has that we kept)
    skipped: list = field(default_factory=list)  # (name, why)
    issues: list = field(default_factory=list)  # (name, note)
    gone: list = field(default_factory=list)  # imported before, not on the sheet now


def _noon(d):
    return timezone.make_aware(datetime.combine(d, time(12)))


def _addr_key(a):
    return tuple(str((a or {}).get(k, "")).strip().lower() for k in ("line1", "city", "state", "zip"))


def _find(e):
    emails = {r.email for r in e.rows if r.email} | {r.new_email for r in e.rows if r.new_email}
    p = Person.objects.filter(email__in=[e.key]).first() or Person.objects.filter(email__in=emails).first()
    if p:
        return p
    # Imported before under an email the sheet has since changed outright: match on the name we imported.
    same = [q for q in Person.objects.exclude(sheet_row={}) if q.sheet_row.get("name") == e.latest.name]
    return same[0] if len(same) == 1 else None


def merge(e, report):
    r = e.latest
    sheet = {"name": r.name, "email": e.key, "phone": r.phone, "address": r.address}
    terms = [t for t in (term_for(x) for x in e.rows) if t]
    paid_now = any(x.has_paid for x in e.rows)
    if not paid_now and e.last_paid_row:
        t = term_for(e.last_paid_row)
        if t:
            terms.append(t)
    lifetime = any(x.lifetime for x in e.rows)
    industry = any(x.industry for x in e.rows)
    if not terms and not lifetime and not industry:
        report.skipped.append((r.name, f"on the {r.year} tab, but no dues paid on any tab"))
        return
    start, end = max(terms, key=lambda t: t[1]) if terms else (None, None)

    p = _find(e)
    if p and p.removed_on:
        # Taken off the roster in the app (DESIGN.md D26): the sheet never puts them back.
        report.skipped.append((r.name, "taken off the roster in the SC app; an officer can put them back"))
        return p
    created = p is None
    if created:
        p = Person(email=e.key, name=r.name)
    last = p.sheet_row or {}
    changes = []

    def take(field_name, current, new, apply):
        if not new or current == new:
            return
        if not current or (last and current == last.get(field_name)):
            apply(new)
            if not created:
                changes.append(field_name)
        elif not created:
            report.kept.append((p.name, f"{field_name}: kept what's in the app"))

    take("name", p.name, sheet["name"], lambda v: setattr(p, "name", v))
    take("phone", p.phone, sheet["phone"], lambda v: setattr(p, "phone", v))

    def set_email(v):
        if Person.objects.filter(email=v).exclude(pk=p.pk).exists():
            report.issues.append((r.name, f"the sheet's email {v} belongs to another member; not changed"))
        else:
            p.email = v
    if not created:
        take("email", p.email, sheet["email"], set_email)

    cur_addr = p.addresses[0] if isinstance(p.addresses, list) and p.addresses else None
    if sheet["address"] and _addr_key(cur_addr) != _addr_key(sheet["address"]):
        if not cur_addr or (last.get("address") and _addr_key(cur_addr) == _addr_key(last["address"])):
            p.addresses = [sheet["address"]] + (p.addresses[1:] if isinstance(p.addresses, list) else [])
            p.home_lat = p.home_lon = None
            p.home_key = ""
            if not created:
                changes.append("address")
        elif not created:
            report.kept.append((p.name, "address: kept what's in the app"))

    if lifetime and not p.lifetime:
        p.lifetime = True
        p.industry = False
        changes.append("lifetime member")
    if industry and not p.industry and not p.lifetime:  # never both; Lifetime wins (D36)
        p.industry = True
        changes.append("Industry member")
    if end and (not p.term_end or end > p.term_end):
        p.term_start, p.term_end = start, end
        if not created:
            changes.append(f"term to {end:%b %-d, %Y}")
    if e.since and (not p.member_since or e.since < p.member_since):
        p.member_since = e.since
        if not created:
            changes.append(f"member since {e.since}")
    if p.awaiting_welcome and paid_now:
        report.issues.append((p.name, "joined in the app and not yet welcomed, but the sheet shows dues paid; left as is"))
    elif not p.approved_on and not p.awaiting_welcome:
        # Everyone on the club's membership sheet was welcomed the old way; the welcome (D19) is only
        # for people who join in the app (owner, 2026-12-09). Recorded as welcomed on the
        # first dues the roster tabs show, or January 1 of their first year on any tab if earlier.
        dates = [x.paid for x in e.rows if x.paid]
        if p.member_since:
            dates.append(date(p.member_since, 1, 1))
        p.approved_on = min(dates) if dates else date((start or rules.today()).year, 1, 1)
        if not created:
            changes.append("welcomed (from the sheet)")

    p.sheet_row = {k: v for k, v in sheet.items() if v}
    p.save()

    for x in e.rows:
        t = term_for(x)
        if not (t and x.paid and x.amount):
            continue
        src = f"sheet:{x.year}"
        want = dict(purpose="renew", amount=Decimal(f"{x.amount:.2f}"), method=x.method or "other",
                    paid_at=_noon(x.paid), term_end_after=t[1])
        pay = Payment.objects.filter(person=p, source=src).first()
        if not pay:
            Payment.objects.create(person=p, source=src, **want)
            if not created:
                changes.append(f"{x.year} payment")
        elif any(getattr(pay, k) != v for k, v in want.items()):
            for k, v in want.items():
                setattr(pay, k, v)
            pay.save()
            changes.append(f"{x.year} payment corrected")

    report.issues += [(p.name, i) for i in e.issues]
    if created:
        report.created.append(p.name)
    elif changes:
        report.updated.append((p.name, changes))
    else:
        report.unchanged += 1
    return p


def import_roster(tabs, since=2026):
    """Apply the workbook to the database. Returns a Report; the caller decides whether to commit."""
    entries, skipped, sharers = build_roster(tabs, since)
    report = Report(skipped=[(r.name, f"{r.year} tab row {r.line}: {why}") for r, why in skipped])
    seen = set()
    with transaction.atomic():
        for e in entries:
            p = merge(e, report)
            if p:
                seen.add(p.pk)
        for (k, _), (r, lead_name) in sharers:
            p = _household_member(k, r, lead_name, report)
            if p:
                seen.add(p.pk)
        report.gone = list(Person.objects.exclude(sheet_row={}).exclude(pk__in=seen).filter(removed_on__isnull=True)
                           .values_list("name", flat=True))
    return report


def _household_member(email, r, lead_name, report):
    """Someone on the same tab as the member whose email they share: a household member who
    uses that address and signs in by picking their name (DESIGN.md D25)."""
    lead = Person.objects.filter(email=email, removed_on__isnull=True).first()
    if not lead or lead.household_of_id:
        report.skipped.append((r.name, f"{r.year} tab row {r.line}: shares {lead_name}'s email, but "
                                       f"{lead_name} wasn't imported, so there's no membership to add them to"))
        return None
    # By name, or by the name the sheet gave last time: a name corrected in the app since then must
    # not bring in the same person twice.
    p = (lead.household.filter(name__iexact=r.name.strip()).first()
         or next((h for h in lead.household.exclude(sheet_row={}) if _same_name(h.sheet_row.get("name", ""), r.name)), None))
    created = not p
    if created:
        p = Person(name=r.name.strip(), household_of=lead, addresses=lead.addresses, home_lat=lead.home_lat,
                   home_lon=lead.home_lon, home_key=lead.home_key, home_manual=lead.home_manual)
    if r.phone and not p.phone:
        p.phone = r.phone
    p.member_since = p.member_since or lead.member_since
    p.approved_on = p.approved_on or lead.approved_on
    p.sheet_row = {k: v for k, v in {"name": r.name, "email": email, "household_of": lead.name}.items() if v}
    p.save()
    if r.has_paid and not r.free:
        report.issues.append((p.name, f"{r.year} tab row {r.line}: paid dues of their own, but shares {lead.name}'s "
                                      "email, so they were added to that household, which pays one set of dues. "
                                      "If they want their own membership and vote, they need their own email address"))
    if created:
        report.created.append(f"{p.name} (in {lead.name}'s household, using the same email address)")
    else:
        report.unchanged += 1
    return p
