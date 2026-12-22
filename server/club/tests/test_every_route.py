"""Every API route, found from urls.py rather than listed by hand (D4).

HostileInputTests lists endpoints by name, so a new one can be missed. These tests walk the
URL table itself: a route added without a decision here fails until someone says who may
use it. The pen-test skill (.claude/skills/pen-test) starts from these.
"""
import json

from django.test import Client
from django.urls import URLPattern, get_resolver

from club.models import Person, Role
from club.tests.base import Base

# Routes anyone may call without signing in: signing in itself, joining and paying, and
# the visitor's view of the club (D13). Everything else needs a signed-in person.
PUBLIC = {
    "me", "auth/email", "auth/code", "auth/link/{s}", "auth/link/{s}/confirm", "auth/pick", "auth/signout",
    "passkey/login/options", "passkey/login/verify",
    "join", "address-check", "renew", "pay/return", "pay/capture", "pay/check", "pay/cancel", "pay/pretend/{s}",
    "profile/email/confirm", "interest-counts", "nearby",
}
# Routes a signed-in member with no role may use; every other "sc/..." route must refuse them.
SC_OPEN_TO_MEMBERS = {"sc/me", "sc/checkin-me"}


def routes():
    """Each API route as a path with sample values: "sc/person/{n}/edit" -> ("sc/person/{n}/edit", "sc/person/1/edit")."""
    out = []
    for p in get_resolver().url_patterns:
        if str(p.pattern) != "api/":
            continue
        for r in p.url_patterns:
            assert isinstance(r, URLPattern)
            shape = str(r.pattern).replace("<int:pk>", "{n}").replace("<int:pid>", "{n}").replace("<str:token>", "{s}") \
                .replace("<str:size>", "{s}").replace("<str:checkout_id>", "{s}")
            assert "<" not in shape, f"teach routes() this converter: {shape}"
            out.append((shape, shape.replace("{n}", "1").replace("{s}", "x")))
    return out


class EveryRouteTests(Base):
    def setUp(self):
        super().setUp()
        self.linda = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=self.linda, role="admin")

    def call(self, client, method, url, raw=b"{}"):
        if method == "GET":
            return client.get(f"/api/{url}")
        return client.post(f"/api/{url}", raw, content_type="application/json")

    def test_the_route_list_is_known(self):
        shapes = {s for s, _ in routes()}
        self.assertGreater(len(shapes), 60)
        self.assertEqual(PUBLIC - shapes, set(), "a PUBLIC route no longer exists")

    def test_signed_out_gets_nothing_private(self):
        for shape, url in routes():
            if shape in PUBLIC:
                continue
            for method in ("GET", "POST"):
                r = self.call(self.client, method, url)
                self.assertIn(r.status_code, (401, 403, 404, 405), (method, url, r.status_code))

    def test_a_member_with_no_role_cannot_use_sc_routes(self):
        self.sign_in_as(self.bob)
        for shape, url in routes():
            if not shape.startswith("sc/") or shape in SC_OPEN_TO_MEMBERS:
                continue
            for method in ("GET", "POST"):
                r = self.call(self.client, method, url)
                self.assertIn(r.status_code, (403, 404, 405), (method, url, r.status_code))

    def test_every_post_needs_csrf(self):
        c = Client(enforce_csrf_checks=True)
        for _, url in routes():
            r = self.call(c, "POST", url)
            # 405: the route takes GET only, so there's nothing to forge.
            self.assertIn(r.status_code, (403, 405), (url, r.status_code))

    def test_odd_bodies_never_crash_anywhere(self):
        self.sign_in_as(self.linda)
        for _, url in routes():
            for raw in [b"not json", b"[1,2]", b'"text"', b"null", b"42", b"\xff\xfe", json.dumps({"id": {"$ne": 1}}).encode()]:
                r = self.call(self.client, "POST", url, raw)
                self.assertLess(r.status_code, 500, (url, raw))
                if r.status_code == 401:  # a case signed us out
                    self.sign_in_as(self.linda)
            self.assertLess(self.call(self.client, "GET", url + "?id=<script>&n=-1").status_code, 500, url)
