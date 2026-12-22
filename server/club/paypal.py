"""PayPal Orders v2: create an order, send the member to PayPal, capture on return.

PAYPAL_MODE:
  sandbox  PayPal's test system, play money (api-m.sandbox.paypal.com)
  live     real money; credentials belong to the club's PayPal Business account
  pretend  no PayPal at all: a clearly labelled stand-in page for demos
Only PayPal's IDs are stored, never card data.
"""
import time

import requests
from django.conf import settings

from .util import pace

BASE = {"sandbox": "https://api-m.sandbox.paypal.com", "live": "https://api-m.paypal.com"}
_token = {"value": None, "expires": 0}


class PayPalError(Exception):
    """PayPal said no, or can't be used. No money moved."""


class PayPalUnsure(PayPalError):
    """No answer, or one that makes no sense: whatever was asked may still have happened."""


def _send(method, url, **kw):
    """One request to PayPal. A lost connection, a timeout or trouble at PayPal's end is PayPalUnsure,
    never an exception the caller didn't expect (pen test, 2026-12-21)."""
    try:
        r = requests.request(method, url, **kw)
    except requests.RequestException as e:
        raise PayPalUnsure(f"No answer from PayPal ({e.__class__.__name__})")
    if r.status_code >= 500:
        raise PayPalUnsure(f"PayPal had a problem ({r.status_code})")
    return r


def _json(r):
    try:
        data = r.json()
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise PayPalUnsure("PayPal's answer made no sense")
    return data


def configured_mode():
    """What the server's settings say: pretend, sandbox or live."""
    return settings.PAYPAL_MODE


def mode():
    """How new payments start. On a proof-of-concept site an admin can switch a
    sandbox site to pretend payments for a demo (Setting "pay_pretend")."""
    if settings.POC and settings.PAYPAL_MODE == "sandbox":
        from .models import Setting
        if Setting.get("pay_pretend", False):
            return "pretend"
    return settings.PAYPAL_MODE


def _base():
    # Orders already started at PayPal finish there, even if the switch flips meanwhile.
    return BASE[configured_mode()]


def _access_token():
    if _token["value"] and _token["expires"] > time.time() + 60:
        return _token["value"]
    pace("paypal", 0.5)
    r = _send("POST", f"{_base()}/v1/oauth2/token", timeout=8, data={"grant_type": "client_credentials"},
                      auth=(settings.PAYPAL_CLIENT_ID, settings.PAYPAL_SECRET))
    if r.status_code != 200:
        raise PayPalError(f"PayPal sign-in failed ({r.status_code})")
    data = _json(r)
    _token.update(value=data["access_token"], expires=time.time() + int(data.get("expires_in", 3000)))
    return _token["value"]


def create_order(checkout_id, amount, description, return_url, cancel_url):
    """Returns (order_id, approve_url)."""
    pace("paypal", 0.5)
    r = _send("POST", f"{_base()}/v2/checkout/orders", timeout=20,
                      headers={"Authorization": f"Bearer {_access_token()}", "PayPal-Request-Id": checkout_id},
                      json={
                          "intent": "CAPTURE",
                          "purchase_units": [{"custom_id": checkout_id, "description": description,
                                              "amount": {"currency_code": "USD", "value": f"{amount:.2f}"}}],
                          "payment_source": {"paypal": {"experience_context": {
                              "brand_name": "Arizona Audio/Video Club", "shipping_preference": "NO_SHIPPING",
                              "user_action": "PAY_NOW", "return_url": return_url, "cancel_url": cancel_url}}},
                      })
    if r.status_code not in (200, 201):
        raise PayPalError(f"PayPal didn't create the order ({r.status_code}): {r.text[:300]}")
    data = _json(r)
    link = next((l["href"] for l in data.get("links", []) if l.get("rel") in ("payer-action", "approve")), None)
    if not link:
        raise PayPalError("PayPal returned no checkout link")
    return data["id"], link


def create_button_order(checkout_id, amount, description, payer):
    """An order for PayPal's buttons on our own page (PayPal, or a card without an account).
    Returns the order id. payer fills in PayPal's card form ahead of time where it can:
    {"email", "given", "surname", "zip"}, any of them empty."""
    order = {
        "intent": "CAPTURE",
        "purchase_units": [{"custom_id": checkout_id, "description": description,
                            "amount": {"currency_code": "USD", "value": f"{amount:.2f}"}}],
        "application_context": {"brand_name": "Arizona Audio/Video Club", "shipping_preference": "NO_SHIPPING",
                                "user_action": "PAY_NOW"},
    }
    prefill = {}
    if payer.get("email"):
        prefill["email_address"] = payer["email"]
    if payer.get("given") and payer.get("surname"):
        prefill["name"] = {"given_name": payer["given"][:140], "surname": payer["surname"][:140]}
    if payer.get("zip"):
        prefill["address"] = {"postal_code": payer["zip"], "country_code": "US"}
    if prefill:
        order["payer"] = prefill
    pace("paypal", 0.5)
    r = _send("POST", f"{_base()}/v2/checkout/orders", timeout=20, json=order,
                      headers={"Authorization": f"Bearer {_access_token()}", "PayPal-Request-Id": checkout_id})
    if r.status_code not in (200, 201):
        raise PayPalError(f"PayPal didn't create the order ({r.status_code}): {r.text[:300]}")
    return _json(r)["id"]


def capture(order_id):
    """Capture an approved order. Returns (capture_id, amount, status) or raises: PayPalError if
    PayPal said no, PayPalUnsure if it may have taken the money without telling us (look_up() finds out).
    status is COMPLETED, or PENDING while PayPal holds the money (a bank payment, an eCheck,
    takes a few business days to clear). check_capture() follows a pending one up."""
    try:
        token = _access_token()
    except PayPalUnsure as e:
        raise PayPalError(f"{e}, before asking for the payment")  # so nothing was taken
    pace("paypal", 0.5)
    # Token and capture together stay under uWSGI's 30-second limit (ops/templates/uwsgi.ini).
    r = _send("POST", f"{_base()}/v2/checkout/orders/{order_id}/capture", timeout=18,
              headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                       "PayPal-Request-Id": f"cap-{order_id}"})
    if r.status_code == 422 and "ORDER_ALREADY_CAPTURED" in r.text:
        found = look_up(order_id)
        if not found:
            raise PayPalUnsure("PayPal says the order was paid but shows no payment")
    elif r.status_code not in (200, 201):
        raise PayPalError(f"PayPal didn't take the payment ({r.status_code}): {r.text[:300]}")
    else:
        data = _json(r)
        found = _captured(data)
        if not found:
            raise PayPalError(f"PayPal order status is {data.get('status')}")
    if found[2] not in ("COMPLETED", "PENDING"):
        raise PayPalError(f"PayPal capture status is {found[2]}")
    return found


def _captured(order):
    """(capture_id, amount, status) of the payment in an order, or None if there isn't one."""
    try:
        cap = order["purchase_units"][0]["payments"]["captures"][0]
        return cap["id"], _usd(cap), cap.get("status", "")
    except (KeyError, IndexError, TypeError):
        return None


def look_up(order_id):
    """What became of an order we asked PayPal to capture: (capture_id, amount, status), or None if
    PayPal took nothing. Raises PayPalError if PayPal can't say. It never moves money."""
    pace("paypal", 0.5)
    r = _send("GET", f"{_base()}/v2/checkout/orders/{order_id}", timeout=8,
              headers={"Authorization": f"Bearer {_access_token()}"})
    if r.status_code == 404:
        return None  # an order nobody paid for, expired and gone
    if r.status_code != 200:
        raise PayPalError(f"PayPal didn't find the order ({r.status_code}): {r.text[:300]}")
    data = _json(r)
    found = _captured(data)
    if not found and data.get("status") == "COMPLETED":
        raise PayPalUnsure("PayPal says the order is complete but shows no payment")
    return found


def check_capture(capture_id):
    """Where a captured payment stands now: (status, amount). status is COMPLETED, PENDING,
    DECLINED, FAILED, REFUNDED, PARTIALLY_REFUNDED or REVERSED."""
    pace("paypal", 0.5)
    r = _send("GET", f"{_base()}/v2/payments/captures/{capture_id}", timeout=20,
                     headers={"Authorization": f"Bearer {_access_token()}"})
    if r.status_code != 200:
        raise PayPalError(f"PayPal didn't find the payment ({r.status_code}): {r.text[:300]}")
    cap = _json(r)
    return cap.get("status", ""), _usd(cap)


def _usd(cap):
    amount = cap.get("amount") or {}
    return amount.get("value") if amount.get("currency_code") == "USD" else None


# ---------- Subscriptions: auto-renew for members who pay with a PayPal account (DESIGN.md D11) ----------

def _call(method, path, json=None, request_id=None):
    pace("paypal", 0.5)
    headers = {"Authorization": f"Bearer {_access_token()}", "Content-Type": "application/json"}
    if request_id:
        headers["PayPal-Request-Id"] = request_id
    r = _send(method, f"{_base()}{path}", json=json, headers=headers, timeout=20)
    if r.status_code >= 300:
        raise PayPalError(f"PayPal {method} {path.split('?')[0]} failed ({r.status_code}): {r.text[:300]}")
    return r.json() if r.content else {}


PRODUCT_ID = "AZAVCLUB-MEMBERSHIP"


def ensure_plan(amount):
    """The club's yearly membership plan at this amount: found if it exists, else created.
    Returns the plan id. Safe to run again; a new amount makes a new plan."""
    try:
        _call("GET", f"/v1/catalogs/products/{PRODUCT_ID}")
    except PayPalError as e:
        if "(404)" not in str(e):
            raise
        _call("POST", "/v1/catalogs/products", request_id=f"product-{PRODUCT_ID}",
              json={"id": PRODUCT_ID, "name": "AZAVClub membership", "type": "SERVICE", "category": "MEMBERSHIP_CLUBS_AND_ORGANIZATIONS",
                    "description": "Yearly membership in the Arizona Audio/Video Club"})
    value = f"{amount:.2f}"
    plans = _call("GET", f"/v1/billing/plans?product_id={PRODUCT_ID}&page_size=20").get("plans", [])
    for p in plans:
        if p.get("status") == "ACTIVE" and p.get("name") == f"Yearly membership, ${value}":
            return p["id"]
    plan = _call("POST", "/v1/billing/plans", request_id=f"plan-{PRODUCT_ID}-{value}", json={
        "product_id": PRODUCT_ID, "name": f"Yearly membership, ${value}", "status": "ACTIVE",
        "description": "Renews automatically each year on the member's renewal date.",
        "billing_cycles": [{"frequency": {"interval_unit": "YEAR", "interval_count": 1}, "tenure_type": "REGULAR",
                            "sequence": 1, "total_cycles": 0,
                            "pricing_scheme": {"fixed_price": {"value": value, "currency_code": "USD"}}}],
        # One failed charge suspends it; the member gets the usual renewal reminders instead.
        "payment_preferences": {"auto_bill_outstanding": False, "payment_failure_threshold": 1},
    })
    return plan["id"]
