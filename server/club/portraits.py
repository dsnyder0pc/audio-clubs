"""Member portraits (DESIGN.md D27): a drawn head-and-shoulders picture of each member, in one
style, made from a selfie and approved by the member before an officer adds it.

A face counts as a name: a portrait is shown to exactly the people who may see that person's
name, and nowhere else. The files live under MEDIA_ROOT/portraits, which Nginx never serves;
the API hands them out after checking who is asking. Each portrait has a random name, which
changes when the portrait is replaced, so a browser may keep a copy for a while."""
import os
import secrets
from io import BytesIO

from django.conf import settings
from django.db.models import Q
from PIL import Image, ImageOps, UnidentifiedImageError

from . import rules
from .models import Person, Role

MAX_MB = 15
# What the screens use: a round thumbnail beside a name, and the large view. The original
# stays for printing badges, and is never sent to a browser.
SIZES = {"s": 256, "l": 1024}
ORIGINAL_MAX = 2048
FORMATS = {"JPEG", "PNG", "WEBP"}
TOKEN_CHARS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")

# Refuse a "decompression bomb": a small file that opens into an enormous picture.
Image.MAX_IMAGE_PIXELS = 40_000_000


class NotAPicture(ValueError):
    pass


def folder():
    return settings.MEDIA_ROOT / "portraits"


def _file(token, size):
    return folder() / (f"{token}.jpg" if size == "original" else f"{token}-{size}.webp")


def path(token, size):
    """The file for a token and size, or None. The token is checked first, so a request can
    never name a file outside the folder."""
    if size not in SIZES or not isinstance(token, str) or not (16 <= len(token) <= 32) or not set(token) <= TOKEN_CHARS:
        return None
    f = _file(token, size)
    return f if f.is_file() else None


def _open(upload, square=True):
    if upload.size > MAX_MB * 1048576:
        raise NotAPicture(f"That file is larger than {MAX_MB} MB. Please choose a smaller picture.")
    data = upload.read()
    try:
        with Image.open(BytesIO(data)) as probe:
            fmt = probe.format
            probe.verify()  # catches a damaged or doctored file before it is decoded
        if fmt not in FORMATS:
            raise NotAPicture("Please choose a JPEG, PNG or WebP picture.")
        img = Image.open(BytesIO(data))
        img.load()
    except NotAPicture:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError):
        raise NotAPicture("That file isn't a picture the app can read. Please choose a JPEG, PNG or WebP picture.")
    img = ImageOps.exif_transpose(img)  # a phone photo taken sideways comes out upright
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        flat = Image.new("RGB", img.size, (26, 24, 22))  # the portraits' own charcoal
        flat.paste(img, mask=img.getchannel("A"))
        img = flat
    else:
        img = img.convert("RGB")
    w, h = img.size
    if min(w, h) < 256:
        raise NotAPicture("That picture is too small. Please choose one at least 256 pixels across.")
    if square and w != h:  # the portraits are square; centre a crop on the face, which sits high in the frame
        side = min(w, h)
        left, top = (w - side) // 2, (h - side) // 4
        img = img.crop((left, top, left + side, top + side))
    return img


def selfie(upload):
    """A member's photo as a clean JPEG to email to the role holder: checked, turned upright, and without
    what a phone hides in the file, such as where it was taken. Nothing is stored. Raises NotAPicture."""
    img = _open(upload, square=False)
    img.thumbnail((ORIGINAL_MAX, ORIGINAL_MAX), Image.LANCZOS)
    out = BytesIO()
    img.save(out, format="JPEG", quality=90, optimize=True)
    return out.getvalue()


def check(upload):
    """Raises NotAPicture if store() would refuse this. Writes nothing."""
    _open(upload)


def original(person):
    """The largest copy we keep, as a JPEG file's bytes. Raises OSError if it isn't there."""
    return _file(person.portrait, "original").read_bytes()


def discard(token):
    """Delete a portrait's files, for a record that was never saved."""
    _delete_files(token)


def _write(img, f, **kw):
    tmp = f.with_name(f.name + ".tmp")
    img.save(tmp, **kw)  # no exif= argument: nothing from the original file is copied
    os.chmod(tmp, 0o600)
    os.replace(tmp, f)


def store(person, upload):
    """Check the upload is a picture, re-encode it (dropping anything hidden in the file, such
    as where a photo was taken), save the sizes the screens use, and point the person at it.
    The old portrait's files are deleted. Raises NotAPicture with a message for the officer."""
    img = _open(upload)
    folder().mkdir(mode=0o700, parents=True, exist_ok=True)
    token = secrets.token_urlsafe(18)
    original = img if img.width <= ORIGINAL_MAX else img.resize((ORIGINAL_MAX, ORIGINAL_MAX), Image.LANCZOS)
    _write(original, _file(token, "original"), format="JPEG", quality=92, optimize=True)
    for size, px in SIZES.items():
        _write(img.resize((px, px), Image.LANCZOS), _file(token, size), format="WEBP", quality=82, method=6)
    old = person.portrait
    person.portrait = token
    person.save(update_fields=["portrait"])
    _delete_files(old)
    return token


def remove(person):
    old = person.portrait
    person.portrait = ""
    person.save(update_fields=["portrait"])
    _delete_files(old)


def _delete_files(token):
    if not token:
        return
    for size in ["original", *SIZES]:
        try:
            _file(token, size).unlink()
        except FileNotFoundError:
            pass


def may_see(viewer, target):
    """Whether `viewer` may see `target`'s portrait: exactly when they may see target's name.
    - Their own, always.
    - Anyone with an SC role: the SC app shows names at the door, on the welcome list and in records.
    - A household: the leader and the people they added see each other's names on Profile.
    - Welcomed members see other welcomed members, as in the finder (D13, D19). Never members not
      yet welcomed, lapsed members or the public.
    Someone off the roster is shown to no one."""
    if not viewer or not target or target.removed_on or not target.portrait:
        return False
    if viewer.pk == target.pk:
        return True
    from .util import SC_ROLES
    if set(viewer.roles_now()) & SC_ROLES:
        return True
    if target.household_of_id == viewer.pk or viewer.household_of_id == target.pk or (
            viewer.household_of_id and viewer.household_of_id == target.household_of_id):
        return True
    return rules.named(viewer) and rules.named(target)


def keeper(person):
    """Whether this person adds and takes down portraits: only the PORTRAIT_ROLE holder (the
    Secretary for now, owner 2026-12-15), not every officer. They may add their own, since no one
    else can."""
    return bool(person) and settings.PORTRAIT_ROLE in person.roles_now()


def contact():
    """Who members send their selfie to: whoever holds the PORTRAIT_ROLE role (the Secretary for
    now). One role, never a chain; if two people hold it, the one who has held it longest. None if
    no one does, and then the screen says nothing about getting a portrait."""
    today = rules.today()
    r = (Role.objects.filter(role=settings.PORTRAIT_ROLE, start__lte=today, person__removed_on__isnull=True)
         .filter(Q(end__isnull=True) | Q(end__gte=today)).select_related("person", "person__household_of")
         .order_by("start", "id").first())
    if not r or not r.person.inbox:
        return None
    return {"first": r.person.first, "email": r.person.inbox}
