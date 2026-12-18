"""Drive times for "Members near you" (DESIGN.md D13).

A member's Arizona address becomes map coordinates once, through OpenStreetMap's free Nominatim
service (the US Census Bureau's geocoder refuses DigitalOcean servers), and the coordinates stay on our server: they are never sent to a browser, and only
rounded drive times ever leave it. Drive times come from our own OSRM routing engine
(ops/templates/osrm.service). If that is down, a straight-line estimate stands in, marked as
approximate, so the screens still work.
"""
import hashlib
import logging
import math
import re

import requests
from django.conf import settings

log = logging.getLogger(__name__)
CENSUS = "https://geocoding.geo.census.gov/geocoder/locations/address"
NOMINATIM = "https://nominatim.openstreetmap.org/search"
# Nominatim's usage policy asks for a name that identifies the app (no contact details sent).
AGENT = "AZAVClub-members-app/1.0"


def arizona_address(p):
    """The member's Arizona home: the first address in Arizona (or with no state given)."""
    for a in p.addresses if isinstance(p.addresses, list) else []:
        if isinstance(a, dict) and str(a.get("state", "")).strip().upper() in ("AZ", "ARIZONA", "") \
                and (a.get("line1") or a.get("zip")):
            return a
    return None


def _key(a):
    parts = [str(a.get(k, "")).strip().lower() for k in ("line1", "city", "state", "zip")]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


UNIT = re.compile(r"[\s,]+(apt|apartment|unit|ste|suite|#|lot|spc|space|bldg)\.?\s*#?\s*[A-Za-z-]*\d[\w-]*$", re.I)  # a unit has a digit


def street_for_lookup(line1):
    """The street line as the map knows it: no apartment or unit part, no periods.
    "4241 N 3rd Ave. Apt 2" -> "4241 N 3rd Ave". The member's address itself is unchanged."""
    return UNIT.sub("", str(line1 or "").replace(".", "")).strip(" ,")


# Seconds between calls, across the whole site (util.pace). Nominatim's policy allows one a second.
PACE = {"nominatim": 1.1, "census": 1.0}


def _nominatim(params):
    from .util import pace
    pace("nominatim", PACE["nominatim"])
    r = requests.get(NOMINATIM, timeout=6, headers={"User-Agent": AGENT},
                     params={**params, "countrycodes": "us", "format": "jsonv2", "limit": 1})
    r.raise_for_status()
    hits = r.json()
    if not hits or int(hits[0].get("place_rank", 0)) < 26:  # 26 = a street, 30 = a house
        return None
    return float(hits[0]["lat"]), float(hits[0]["lon"])


def lookup(a):
    """(lat, lon) for an address, or None if it can't be matched to a house or at least its street.
    A match only to the ZIP code or town is refused: in a big ZIP like 85383 its middle can be
    18 minutes' drive from the house."""
    if settings.GEOCODER == "nominatim":
        # Unit parts and periods made 7 of 61 real addresses unfindable (2026-12-09). If the
        # structured search still misses, one line of text sometimes matches.
        street, state = street_for_lookup(a.get("line1")), a.get("state") or "AZ"
        hit = _nominatim({"street": street, "city": a.get("city", ""), "state": state, "postalcode": a.get("zip", "")})
        if hit:
            return hit
        return _nominatim({"q": f"{street}, {a.get('city', '')}, {state} {a.get('zip', '')}"})
    from .util import pace
    pace("census", PACE["census"])
    r = requests.get(CENSUS, timeout=6, params={
        "street": a.get("line1", ""), "city": a.get("city", ""), "state": a.get("state") or "AZ",
        "zip": a.get("zip", ""), "benchmark": "Public_AR_Current", "format": "json"})
    r.raise_for_status()
    matches = r.json().get("result", {}).get("addressMatches") or []
    if not matches:
        return None
    c = matches[0]["coordinates"]
    return float(c["y"]), float(c["x"])


def home_status(p):
    """Whether the member's Arizona home is on the map, for the Profile and Members tabs:
    "found", "not-found" (looked up, no street-level match), "unchecked" (the lookup service
    didn't answer; geocode_members tries again), "no-address", or None when lookups are off."""
    if settings.GEOCODER == "off":
        return None
    a = arizona_address(p)
    if not a:
        return "no-address"
    if p.home_lat is not None and p.home_key == _key(a):
        return "found"  # by the lookup, or set by an officer (home_manual)
    return "not-found" if p.home_key == _key(a) else "unchecked"


def new_home_key(p):
    """A short hash of the member's Arizona home if it differs from the one last looked up, else
    None (and always None with lookups off). Never the address itself, so it can go in the audit log."""
    if settings.GEOCODER == "off":
        return None
    a = arizona_address(p)
    key = _key(a) if a else ""
    return key if key != p.home_key else None


def refresh_home(p, save=True):
    """Look up the member's Arizona home again if it changed. Never raises: a failed lookup
    leaves the member without a drive time until the next try (geocode_members)."""
    if settings.GEOCODER == "off":
        return
    a = arizona_address(p)
    key = _key(a) if a else ""
    if key == p.home_key:  # same address as last time: matched, known not to match, or set by hand
        return
    p.home_manual = False  # a new address: a point an officer set was for the old one
    try:
        found = lookup(a) if a else None
    except Exception as e:  # network, timeout or a changed reply: try again later
        log.warning("address lookup failed for person %s: %s", p.pk, e.__class__.__name__)
        return
    p.home_lat, p.home_lon = found if found else (None, None)
    p.home_key = key
    if save:
        p.save(update_fields=["home_lat", "home_lon", "home_key", "home_manual"])


# Arizona's bounding box, for a map point an officer pastes in.
AZ_BOX = (31.3, 37.0, -114.9, -109.0)


def parse_point(text):
    """"33.6375, -112.2401" (as a map app copies it) -> (lat, lon) in Arizona, or None."""
    nums = re.findall(r"-?\d+(?:\.\d+)?", str(text or ""))
    if len(nums) != 2:
        return None
    lat, lon = float(nums[0]), float(nums[1])
    if lon > 0 and AZ_BOX[2] <= -lon <= AZ_BOX[3]:
        lon = -lon  # pasted without the minus sign
    if not (AZ_BOX[0] <= lat <= AZ_BOX[1] and AZ_BOX[2] <= lon <= AZ_BOX[3]):
        return None
    return round(lat, 6), round(lon, 6)


def set_point(p, point):
    """An officer places the member's Arizona home by hand. Kept until the address changes."""
    a = arizona_address(p)
    p.home_lat, p.home_lon = point
    p.home_key, p.home_manual = _key(a), True
    p.save(update_fields=["home_lat", "home_lon", "home_key", "home_manual"])


def needs_checking(p):
    """Whether an officer should look at this member's Arizona address."""
    return home_status(p) in ("not-found", "unchecked")


def _straight_minutes(a, b):
    """A rough drive time from the straight-line distance: roads wind about 1.35 times the
    straight line, at about 50 km/h door to door across the Valley."""
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    km = 2 * 6371 * math.asin(math.sqrt(h))
    return km * 1.35 / 50 * 60


def drive_minutes(origin, dests):
    """Minutes from origin to each of dests (lists of (lat, lon)), and whether they're estimates.
    A destination OSRM can't reach comes back as None."""
    if not dests:
        return [], False
    coords = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in [origin, *dests])
    try:
        r = requests.get(f"{settings.OSRM_URL}/table/v1/driving/{coords}", timeout=4,
                         params={"sources": "0", "annotations": "duration"})
        r.raise_for_status()
        row = r.json()["durations"][0][1:]
        return [None if s is None else s / 60 for s in row], False
    except Exception as e:
        log.warning("routing engine unavailable (%s); using straight-line estimates", e.__class__.__name__)
        return [_straight_minutes(origin, d) for d in dests], True


def rounded(minutes):
    """Rounded up to the next 5 minutes, never less than 5: "Under 25 minutes away"."""
    return max(5, math.ceil(minutes / 5) * 5)
