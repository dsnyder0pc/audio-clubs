"""Members near you, drive times, addresses and map points (D13)."""
import io
import json

from django.core.management import call_command
from django.test import TestCase, override_settings

from club import rules
from club.models import AuditEntry, Person, Role
from club.tests.base import HOME, Base


class NearbyTests(Base):
    """Unnamed "a member in <city> enjoys ..." examples (DESIGN.md D13)."""

    def names(self):
        return [p.name for p in Person.objects.all()] + [w for p in Person.objects.all() for w in p.name.split() if len(w) > 3]

    def test_visitors_get_cities_and_interests_never_names(self):
        r = self.client.get("/api/nearby").json()
        self.assertTrue(1 <= len(r["examples"]) <= 5)
        text = json.dumps(r)
        for n in self.names():
            if n not in ("Park",):  # "Linda Park" vs "Litchfield Park"
                self.assertNotIn(n, text)
        for k in ("email", "phone", "line1", "zip", "name"):
            self.assertNotIn(f'"{k}"', text)

    def test_one_common_interest_per_example_without_repeats(self):
        members = [p for p in Person.objects.all() if rules.status(p) in ("current", "soon", "grace", "lifetime")]
        count = lambda i: sum(i in p.interests for p in members)
        for signed_in in (False, True):
            if signed_in:
                self.sign_in_as(self.bob)
            ex = self.client.get("/api/nearby").json()["examples"]
            self.assertTrue(ex)
            for e in ex:
                self.assertEqual(len(e["interests"]), 1)
                self.assertGreaterEqual(count(e["interests"][0]), 3, e)
            pairs = [(e["city"], e["interests"][0]) for e in ex]
            self.assertEqual(len(pairs), len(set(pairs)))

    def test_a_city_with_fewer_than_three_members_is_never_named(self):
        cities = {e["city"] for e in self.client.get("/api/nearby").json()["examples"]}
        self.assertTrue(cities <= {"Peoria", "Sun City West", "Glendale"}, cities)

    def test_new_and_welcomed_members_see_more_led_by_their_interests(self):
        mike = Person.objects.get(email="mike.brandt@example.com")
        self.assertFalse(rules.welcomed(mike))
        self.sign_in_as(mike)
        ex = self.client.get("/api/nearby").json()["examples"]
        self.assertGreater(len(ex), 5)
        self.assertTrue(set(mike.interests) & set(ex[0]["interests"]))

    def test_odd_addresses_dont_break_it(self):
        for odd in ["Peoria", [None], [{"city": 5}], [{"city": ["x"]}], {"city": "Peoria"}, []]:
            Person.objects.filter(pk=self.bob.pk).update(addresses=odd)
            self.assertEqual(self.client.get("/api/nearby").status_code, 200, odd)



class DriveTimeTests(Base):
    """Drive times from a member's Arizona home (DESIGN.md D13). Names only for welcomed members (D19)."""

    def test_a_member_not_yet_welcomed_gets_counts_by_interest_never_names(self):
        mike = Person.objects.get(email="mike.brandt@example.com")
        self.sign_in_as(mike)
        r = self.client.get("/api/nearby").json()
        d = r["drive"]
        self.assertEqual(d["minutes"], 30)
        self.assertTrue(d["approx"], "no routing engine in tests, so straight-line estimates")
        self.assertEqual(set(d["counts"]), set(mike.interests))
        for v in d["counts"].values():
            self.assertTrue(v == "few" or v == 0 or v >= 3, v)
        r = self.client.get("/api/finder")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["why"], "welcome")

    def test_a_lapsed_member_is_told_to_renew_not_to_wait_for_a_call(self):
        """Frank (lapsed) was told "after your welcome call", and his screen said no one lived nearby (2026-12-09)."""
        frank = Person.objects.get(email="frank.delgado@example.com")
        self.sign_in_as(frank)
        r = self.client.get("/api/finder")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json().get("why"), "lapsed")
        self.assertIn("renew", r.json()["error"].lower())
        self.assertNotIn("welcome call", r.json()["error"])

    def test_one_nearby_member_is_never_told_apart_from_two(self):
        """"1 member lives near you" beside "a few share Home Cinema" singled that member out (2026-12-09)."""
        tom = Person.objects.get(email="tom.reyes@example.com")
        near = Person.objects.get(email="gary.morales@example.com")
        Person.objects.exclude(pk__in=[tom.pk, near.pk]).update(home_lat=None, home_lon=None)
        Person.objects.filter(pk=near.pk).update(home_lat=tom.home_lat, home_lon=tom.home_lon)
        self.sign_in_as(tom)
        d = self.client.get("/api/nearby").json()["drive"]
        self.assertEqual(d["total"], "few")
        for v in d["counts"].values():
            self.assertIn(v, ("few", 0))

    def test_visitors_and_members_get_no_counts_block(self):
        self.assertNotIn("drive", self.client.get("/api/nearby").json())

    def test_an_approved_member_sees_names_drive_times_and_only_what_is_shared(self):
        self.sign_in_as(self.bob)
        before = AuditEntry.objects.filter(action="finder").count()
        r = self.client.get("/api/finder").json()
        self.assertTrue(r["members"])
        text = json.dumps(r)
        for leak in ("city", "line1", "zip", "home_lat", "lat", "Peoria", "Glendale", "Sun City", "Example Ave"):
            self.assertNotIn(leak, text)
        names = [m["name"] for m in r["members"]]
        self.assertNotIn("Robert Hennessey", names, "not myself")
        self.assertNotIn("Mike Brandt", names, "members not yet welcomed aren't listed")
        timed = [m["mins"] for m in r["members"] if m["mins"] is not None]
        for mins in timed:
            self.assertEqual(mins % 5, 0)
        self.assertEqual(timed, sorted(timed))
        by = {m["name"]: m for m in r["members"]}
        if "Frank Delgado" in by:
            self.assertNotIn("email", by["Frank Delgado"])
        if "Walt Brenner" in by:
            self.assertEqual(by["Walt Brenner"]["email"], "walt.brenner@example.com")
        self.assertEqual(AuditEntry.objects.filter(action="finder").count(), before + 1)

    def test_members_far_away_or_off_the_map_are_listed_too(self):
        """The President (2026-12-12): members should find each other however far apart they live. The
        page filters by distance; the server lists every approved member, nearest first, and
        members with no map point last."""
        others = [p for p in Person.objects.exclude(pk=self.bob.pk).filter(home_lat__isnull=False).order_by("pk")
                  if rules.named(p)]
        far, lost = others[0], others[1]
        Person.objects.filter(pk=far.pk).update(home_lat=35.2, home_lon=-111.65)  # Flagstaff, hours north
        Person.objects.filter(pk=lost.pk).update(home_lat=None, home_lon=None)
        self.sign_in_as(self.bob)
        members = self.client.get("/api/finder").json()["members"]
        by = {m["name"]: m for m in members}
        self.assertGreater(by[far.name]["mins"], 60)
        self.assertIsNone(by[lost.name]["mins"])
        self.assertIsNone(members[-1]["mins"], "no drive time goes last")

    def test_no_address_on_the_map_says_why(self):
        Person.objects.filter(pk=self.bob.pk).update(home_lat=None, home_lon=None, addresses=[])
        self.sign_in_as(self.bob)
        self.assertEqual(self.client.get("/api/finder").json()["missing"], "no-address")

    def test_saving_an_address_the_map_cant_find_says_so(self):
        """Dobby saved a street OpenStreetMap doesn't have and heard nothing on Profile (2026-12-09)."""
        from unittest import mock
        self.sign_in_as(self.bob)
        addr = [{"line1": "123 Nowhere Dr", "city": "Peoria", "state": "AZ", "zip": "85383"}]
        with override_settings(GEOCODER="nominatim"):
            with mock.patch("club.geo.lookup", return_value=None):
                r = self.post("/api/profile", {"addresses": addr})
            self.assertEqual(r.json()["person"]["home"], "not-found")
            self.assertEqual(self.client.get("/api/me").json()["person"]["home"], "not-found")
            self.assertEqual(self.client.get("/api/finder").json()["missing"], "not-found")
            addr[0]["line1"] = "124 Nowhere Dr"
            with mock.patch("club.geo.lookup", side_effect=TimeoutError):
                r = self.post("/api/profile", {"addresses": addr})
            self.assertEqual(r.json()["person"]["home"], "unchecked", "a timeout isn't the member's mistake")
            self.assertEqual(self.client.get("/api/finder").json()["missing"], "unchecked")
            with mock.patch("club.geo.lookup", return_value=(33.7, -112.3)):
                r = self.post("/api/profile", {"addresses": addr})
            self.assertEqual(r.json()["person"]["home"], "found")
            self.assertNotIn("33.7", json.dumps(r.json()), "map points never reach a browser")

    def test_a_lookup_happens_once_per_address(self):
        from unittest import mock
        from club import geo
        with override_settings(GEOCODER="census"), mock.patch("club.geo.lookup", return_value=(33.6, -112.2)) as look:
            p = Person.objects.create(name="Lu Lookup", email="lu@example.org",
                                      addresses=[{"line1": "1 Main St", "city": "Peoria", "state": "AZ", "zip": "85345"}])
            geo.refresh_home(p)
            geo.refresh_home(p)
            self.assertEqual(look.call_count, 1)
            self.assertEqual((p.home_lat, p.home_lon), (33.6, -112.2))
            p.addresses[0]["line1"] = "2 Main St"
            geo.refresh_home(p)
            self.assertEqual(look.call_count, 2)
            look.side_effect = TimeoutError
            p.addresses[0]["line1"] = "3 Main St"
            geo.refresh_home(p)  # never raises; tries again next time
            self.assertEqual(p.home_lat, 33.6)
        with mock.patch("club.geo.lookup") as look:
            p.addresses[0]["line1"] = "4 Main St"
            geo.refresh_home(p)
            look.assert_not_called()

    def test_a_zip_or_town_match_is_not_good_enough(self):
        from unittest import mock
        from club import geo
        a = {"line1": "1 Main St", "city": "Peoria", "state": "AZ", "zip": "85383"}
        reply = lambda rank: mock.Mock(raise_for_status=lambda: None,
                                       json=lambda: [{"lat": "33.7", "lon": "-112.3", "place_rank": rank}])
        with override_settings(GEOCODER="nominatim"):
            for rank, want in ((30, (33.7, -112.3)), (26, (33.7, -112.3)), (21, None), (16, None)):
                with mock.patch("club.geo.requests.get", return_value=reply(rank)) as get:
                    self.assertEqual(geo.lookup(a), want, rank)
                    self.assertNotIn("@", get.call_args.kwargs["headers"]["User-Agent"])
            with mock.patch("club.geo.requests.get", return_value=mock.Mock(raise_for_status=lambda: None, json=lambda: [])):
                self.assertIsNone(geo.lookup(a))

    def test_summer_address_is_not_the_arizona_home(self):
        from club import geo
        p = Person(addresses=[{"line1": "9 Lake Rd", "city": "Duluth", "state": "MN", "zip": "55803"},
                              {"line1": "5 Sun Ave", "city": "Surprise", "state": "az", "zip": "85374"}])
        self.assertEqual(geo.arizona_address(p)["city"], "Surprise")

    def test_rounding(self):
        from club import geo
        self.assertEqual([geo.rounded(m) for m in (0, 1, 5, 5.1, 22, 29.9)], [5, 5, 5, 10, 25, 30])



class JoinAddressTests(Base):
    """A tester at the party: a made-up address went through with no word (owner, 2026-12-13)."""

    def join(self, **a):
        return self.post("/api/join", {"phone": "602-555-0142", "name": "Pat Joiner", "email": "pat.joiner@example.org",
                                       "addresses": [{**HOME[0], **a}]})

    def test_an_incomplete_address_is_refused_at_the_field(self):
        self.assertEqual(self.post("/api/join", {"phone": "602-555-0142", "name": "Pat Joiner", "email": "p@example.org"}).json()["field"], "j-a1")
        self.assertEqual(self.join(line1="Main Street").json()["field"], "j-a1", "no house number")
        self.assertEqual(self.join(line1="PO Box 12").status_code, 200)
        self.assertEqual(self.join(city="").json()["field"], "j-city")
        self.assertEqual(self.join(zip="853").json()["field"], "j-zip")
        self.assertEqual(self.join(zip="85375-1234").status_code, 200, "ZIP+4 is fine")
        r = self.post("/api/join", {"phone": "602-555-0142", "name": "Pat Two", "email": "pat2@example.org",
                                    "addresses": [HOME[0], {"line1": "9 Lake Rd", "city": "Duluth", "state": "MN", "zip": "x"}]})
        self.assertEqual(r.json()["field"], "j-bzip")

    def test_the_map_check(self):
        from unittest import mock
        with override_settings(GEOCODER="census"):
            with mock.patch("club.geo.lookup", return_value=None):
                self.assertIs(self.post("/api/address-check", HOME[0]).json()["found"], False)
            with mock.patch("club.geo.lookup", return_value=(33.6, -112.4)):
                self.assertIs(self.post("/api/address-check", HOME[0]).json()["found"], True)
            with mock.patch("club.geo.lookup", side_effect=TimeoutError):
                self.assertIsNone(self.post("/api/address-check", HOME[0]).json()["found"], "the map's trouble isn't theirs")
            r = self.post("/api/address-check", {**HOME[0], "zip": ""}).json()
            self.assertEqual((r["found"], r["field"]), (False, "zip"))
            from django.core.cache import cache
            cache.clear()
            with mock.patch("club.geo.lookup", return_value=None) as look:
                for _ in range(25):
                    last = self.post("/api/address-check", HOME[0]).json()
                self.assertEqual(look.call_count, 20, "a limit per hour from one place")
                self.assertIsNone(last["found"])



class MapPointTests(Base):
    """An address the map can't place is kept, and an officer places it by hand."""
    def setUp(self):
        super().setUp()
        self.officer = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=self.officer, role="secretary")
        self.bob.addresses = [{"line1": "123 Nowhere Dr", "city": "Peoria", "state": "AZ", "zip": "85383"}]
        self.bob.email = "bob.real@club.test"  # geocode_members skips the sample members
        self.bob.save()

    def test_parse_point(self):
        from club.geo import parse_point
        self.assertEqual(parse_point("33.6375, -112.2401"), (33.6375, -112.2401))
        self.assertEqual(parse_point("33.6375 112.2401"), (33.6375, -112.2401), "minus sign forgotten")
        self.assertEqual(parse_point("(33.6375,-112.2401)"), (33.6375, -112.2401))
        for bad in ("", "33.6", "40.7, -74.0", "nowhere", None, "1, 2, 3"):
            self.assertIsNone(parse_point(bad), bad)

    def test_officer_places_a_flagged_address_and_a_new_address_clears_it(self):
        from unittest import mock
        from club import geo
        with override_settings(GEOCODER="nominatim"):
            with mock.patch("club.geo.lookup", return_value=None):
                geo.refresh_home(self.bob)
            self.sign_in_as(self.officer)
            r = self.client.get("/api/sc/map-checks").json()
            self.assertEqual([p["name"] for p in r["people"]], [self.bob.name])
            self.assertIn("Nowhere Dr", r["people"][0]["address"])
            url = f"/api/sc/person/{self.bob.pk}/map-point"
            self.assertEqual(self.post(url, {"point": "40.7, -74.0"}).status_code, 400, "not in Arizona")
            r = self.post(url, {"point": "33.71, -112.30"})
            self.assertEqual(r.status_code, 200)
            self.assertNotIn("33.71", json.dumps(r.json()), "map points never reach a browser")
            self.assertEqual(self.client.get("/api/sc/map-checks").json()["people"], [])
            self.bob.refresh_from_db()
            self.assertEqual((self.bob.home_lat, self.bob.home_manual), (33.71, True))
            with mock.patch("club.geo.lookup") as look:  # a run of geocode_members keeps it
                call_command("geocode_members", "--missing", stdout=io.StringIO())
                call_command("geocode_members", "--again", stdout=io.StringIO())
                look.assert_not_called()
            self.bob.refresh_from_db()
            self.assertEqual(self.bob.home_lat, 33.71)
            self.bob.addresses[0]["line1"] = "125 Nowhere Dr"  # the member moves
            self.bob.save()
            with mock.patch("club.geo.lookup", return_value=None):
                geo.refresh_home(self.bob)
            self.assertEqual((self.bob.home_lat, self.bob.home_manual), (None, False))
            with mock.patch("club.geo.lookup", return_value=(33.6, -112.2)):
                r = self.post(url, {"again": True})
            self.assertEqual(r.json()["person"]["status"], "found")
        self.assertTrue(AuditEntry.objects.filter(action="map-point", subject=self.bob).exists())

    def test_only_officers(self):
        self.sign_in_as(self.bob)
        self.assertEqual(self.client.get("/api/sc/map-checks").status_code, 403)
        self.assertEqual(self.post(f"/api/sc/person/{self.bob.pk}/map-point", {"point": "33.7, -112.3"}).status_code, 403)



class StreetForLookupTests(TestCase):
    def test_unit_parts_and_periods_are_left_out_of_the_lookup(self):
        """7 of 61 real Arizona addresses weren't found only because of these (2026-12-09)."""
        from club.geo import street_for_lookup as s
        self.assertEqual(s("4241 N 3rd Ave. Apt 2"), "4241 N 3rd Ave")
        self.assertEqual(s("100 W Main St, Unit 14B"), "100 W Main St")
        self.assertEqual(s("12 E Elm Dr #3"), "12 E Elm Dr")
        self.assertEqual(s("5 Suite Rd"), "5 Suite Rd", "a street named Suite is kept")
        self.assertEqual(s("8 Lot Ln Lot 7"), "8 Lot Ln")
