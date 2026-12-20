"""Saving a fellow member to my phone's contacts (DESIGN.md D41): a vCard file with their name, their
portrait and only the email address or phone number they share with me. Nothing at all for someone
who shares neither, so a name and a face never leave the app on their own."""
import base64
import re
from io import BytesIO

from django.http import HttpResponse
from django.views.decorators.http import require_GET
from PIL import Image

from .. import portraits
from ..util import audit, err, signed_in
from .card_scan import _listed, _scanner
from .members import _grants_to, _member_card

ORG = "Arizona Audio/Video Club"
CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def _esc(s):
    """A vCard text value (RFC 2426): no control characters, line breaks included, so a name can never
    start a field of its own; backslash, comma and semicolon escaped."""
    s = " ".join(CONTROL.sub(" ", str(s)).split())
    return s.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")


def _fold(line):
    """Lines past 75 octets continue on the next line after one space (RFC 2426 section 2.6)."""
    raw, out = line.encode(), []
    while len(raw) > 75:
        cut = 75 if not out else 74
        while cut and (raw[cut] & 0xC0) == 0x80:  # never split a UTF-8 character
            cut -= 1
        out.append(raw[:cut])
        raw = raw[cut:]
    out.append(raw)
    return b"\r\n ".join(out).decode()


def _photo(token):
    """The small portrait as a JPEG in base64 (contacts apps don't all take WebP), or None."""
    f = portraits.path(token, "s") if token else None
    if not f:
        return None
    try:
        with Image.open(f) as img:
            buf = BytesIO()
            img.convert("RGB").save(buf, format="JPEG", quality=85)
    except (OSError, ValueError):
        return None
    return base64.b64encode(buf.getvalue()).decode()


def _filename(name):
    """A plain file name from the member's name ("Linda Park.vcf"), or "member.vcf"."""
    safe = " ".join(re.sub(r"[^A-Za-z0-9 .'-]", "", name).split())[:60].strip(" .")
    return f"{safe or 'member'}.vcf"


def vcard(card):
    """The vCard 3.0 text for a member's card as _member_card gives it."""
    words = card["name"].split()
    family, given = (words[-1], " ".join(words[:-1])) if len(words) > 1 else ("", card["name"])
    lines = ["BEGIN:VCARD", "VERSION:3.0", f"N:{_esc(family)};{_esc(given)};;;", f"FN:{_esc(card['name'])}",
             f"ORG:{_esc(ORG)}"]
    if card.get("email"):
        lines.append(f"EMAIL;TYPE=INTERNET:{_esc(card['email'])}")
    if card.get("phone"):
        lines.append(f"TEL;TYPE=CELL:{_esc(card['phone'])}")
    photo = _photo(card.get("portrait"))
    if photo:
        lines.append(f"PHOTO;ENCODING=b;TYPE=JPEG:{photo}")
    lines.append("END:VCARD")
    return "".join(_fold(x) + "\r\n" for x in lines)


@require_GET
@signed_in
def contact_card(request, pid):
    """GET /api/member/<id>/contact.vcf: the member's contact file, for a welcomed member in good
    standing who sees them on the Members tab, and only if they share an email address or phone
    number with this member, with everyone or personally (D33). Anyone else, or someone who shares
    neither, gets the same plain 404. Each save is in the audit log."""
    me, no = _scanner(request)
    if no:
        return no
    p = _listed(me, pid)
    card = _member_card(p, None, _grants_to(me, [p]).get(p.pk)) if p else None
    if not card or not (card.get("email") or card.get("phone")):
        return err("Not found.", 404)
    audit(request, "members", "contact-save", p,
          detail=", ".join(k for k in ("email", "phone") if card.get(k)) + (", picture" if card.get("portrait") else ""))
    r = HttpResponse(vcard(card), content_type="text/vcard; charset=utf-8")
    r["Content-Disposition"] = f'attachment; filename="{_filename(p.name)}"'
    r["Cache-Control"] = "private, no-store"
    r["X-Content-Type-Options"] = "nosniff"
    return r
