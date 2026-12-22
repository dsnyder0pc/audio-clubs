"""The SC app: roles, officer edits, the audit log, taking people off the roster (D7, D24, D26)."""
import json
from datetime import date, timedelta

from django.test import Client, override_settings

from club import rules
from club.models import AuditEntry, Passkey, Payment, Person, Role
from club.tests.base import HOME, Base, last_mail


class RoleAssignmentTests(Base):
    """Only club officers assign roles, never their own (DESIGN.md D7)."""
    def setUp(self):
        super().setUp()
        self.linda = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=self.linda, role="secretary")
        self.sign_in_as(self.linda)

    def test_officer_gives_and_ends_a_role(self):
        r = self.post("/api/sc/role/grant", {"person_id": self.bob.pk, "role": "greeter"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.bob.roles_now(), ["greeter"])
        self.post("/api/sc/role/grant", {"person_id": self.bob.pk, "role": "greeter"})
        self.assertEqual(Role.objects.filter(person=self.bob, role="greeter").count(), 1, "no duplicates")
        holders = self.client.get("/api/sc/roles").json()["holders"]
        rid = next(h["id"] for h in holders if h["person_id"] == self.bob.pk)
        self.assertEqual(self.post("/api/sc/role/end", {"id": rid}).status_code, 200)
        self.assertEqual(self.bob.roles_now(), [], "access ends at once, not at midnight")
        self.assertEqual(AuditEntry.objects.filter(action__in=["role-grant", "role-end"]).count(), 2)

    def test_vice_president_is_an_officer(self):
        self.post("/api/sc/role/grant", {"person_id": self.bob.pk, "role": "vice_president"})
        self.client.post("/api/auth/signout")
        self.sign_in_as(self.bob)
        self.assertTrue(self.client.get("/api/sc/me").json()["can"]["roles"])

    def test_no_one_changes_their_own_roles(self):
        self.assertEqual(self.post("/api/sc/role/grant", {"person_id": self.linda.pk, "role": "president"}).status_code, 403)
        mine = Role.objects.get(person=self.linda)
        self.assertEqual(self.post("/api/sc/role/end", {"id": mine.pk}).status_code, 403)
        self.assertEqual(self.linda.roles_now(), ["secretary"])

    def test_admin_role_is_not_assignable_here(self):
        self.assertEqual(self.post("/api/sc/role/grant", {"person_id": self.bob.pk, "role": "admin"}).status_code, 400)
        admin = Role.objects.create(person=self.bob, role="admin")
        self.assertEqual(self.post("/api/sc/role/end", {"id": admin.pk}).status_code, 404)

    def test_non_officers_cannot(self):
        greeter = Person.objects.exclude(pk__in=[self.linda.pk, self.bob.pk]).first()
        Role.objects.create(person=greeter, role="greeter")
        self.client.post("/api/auth/signout")
        self.sign_in_as(greeter)
        self.assertEqual(self.client.get("/api/sc/roles").status_code, 403)
        self.assertEqual(self.post("/api/sc/role/grant", {"person_id": self.bob.pk, "role": "president"}).status_code, 403)



class SCRealMembersFlagTests(Base):
    """The SC app's test tools card says the test site holds real members (MAIL_ONLY_TO set)."""
    def setUp(self):
        super().setUp()
        Role.objects.create(person=self.bob, role="admin", start=date(2026, 1, 1))
        self.sign_in_as(self.bob)

    def test_sample_data_locally(self):
        self.assertIs(self.client.get("/api/sc/me").json()["real_members"], False)

    def test_real_members_on_the_test_site(self):
        with override_settings(MAIL_ONLY_TO=["robert.hennessey@example.com"]):
            self.assertIs(self.client.get("/api/sc/me").json()["real_members"], True)



class SCJobsAndAuditTests(Base):
    """Every SC job can work the door; officers read the audit log, role changes included."""
    def test_every_sc_role_can_work_the_door(self):
        for role in ["sc_member", "webmaster", "editor"]:
            p = Person.objects.create(email=f"{role}@example.com", name=f"Test {role}")
            Role.objects.create(person=p, role=role)
            self.client.post("/api/auth/signout")
            self.sign_in_as(p)
            can = self.client.get("/api/sc/me").json()["can"]
            self.assertTrue(can["door"], role)
            self.assertFalse(can["roles"] or can["audit"] or can["members"], role)

    def test_officers_see_who_gave_which_role(self):
        paul = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=paul, role="treasurer")
        self.sign_in_as(paul)
        self.post("/api/sc/role/grant", {"person_id": self.bob.pk, "role": "webmaster"})
        r = self.client.get("/api/sc/audit?only=roles").json()
        self.assertEqual(r["entries"][0]["text"], f"{paul.name} gave {self.bob.name} the Webmaster role")
        self.assertTrue(r["chain_ok"])
        self.assertTrue(AuditEntry.objects.filter(action="audit-view").exists(), "reading the log is logged too")

    def test_the_log_filters_changes_views_and_check_ins(self):
        """The owner (2026-12-13): changes were buried among views. Filters as on the Members tab."""
        linda = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=linda, role="secretary")
        self.sign_in_as(linda)
        self.client.get(f"/api/sc/person/{self.bob.pk}")
        self.post(f"/api/sc/person/{self.bob.pk}/edit", {"interests": ["Headphones"]})
        from club.util import audit
        audit(None, "sc", "door-checkin", self.bob)
        audit(None, "sc", "something-new", self.bob)
        get = lambda f: self.client.get("/api/sc/audit" + (f"?only={f}" if f else "")).json()
        changes = [e["text"] for e in get("changes")["entries"]]
        self.assertIn(f"{linda.name} changed {self.bob.name}'s record", changes)
        self.assertTrue(any("something new" in t for t in changes), "an action not yet sorted shows as a change, never hidden")
        self.assertFalse(any("opened" in t or "checked" in t for t in changes))
        views = [e["text"] for e in get("views")["entries"]]
        self.assertTrue(views and all("changed" not in t for t in views))
        self.assertTrue(any(f"opened {self.bob.name}'s record" in t for t in views))
        self.assertEqual(len(get("checkins")["entries"]), 1)
        self.assertEqual(get("changes")["filter"], "changes")
        self.assertEqual(get("")["filter"], "", "no filter is everything")
        self.assertEqual(get("bogus")["filter"], "", "an unknown filter is everything")
        self.assertTrue(get("views")["chain_ok"])

    def test_done_by_one_member(self):
        """The owner (2026-12-18): suspecting a member, or someone signed in as them, they need everything that member did."""
        linda = Person.objects.get(email="linda.park@example.com")
        denise = Person.objects.get(email="denise.rowan@example.com")
        Role.objects.create(person=linda, role="secretary")
        Role.objects.create(person=denise, role="treasurer")
        self.sign_in_as(denise)
        self.client.get(f"/api/sc/person/{self.bob.pk}")  # Denise looked at Bob
        self.sign_in_as(self.bob)
        self.post("/api/auth/signout-others")  # Bob did something himself
        self.sign_in_as(linda)
        self.client.get(f"/api/sc/person/{denise.pk}")  # Linda looked at Denise: done to Denise, not by her
        r = self.client.get(f"/api/sc/audit?by={denise.pk}").json()
        self.assertEqual(r["by"], {"id": denise.pk, "name": denise.name})
        self.assertEqual([e["text"] for e in r["entries"]], [f"{denise.name} opened {self.bob.name}'s record"])
        # Whom to pick: everyone who did anything, by name, from the log itself.
        self.assertIn({"id": denise.pk, "name": denise.name}, r["people_by"])
        self.assertEqual(r["people_by"], sorted(r["people_by"], key=lambda p: p["name"]))
        # The kinds still apply within one member.
        self.assertEqual(self.client.get(f"/api/sc/audit?by={denise.pk}&only=changes").json()["matched"], 0)
        self.assertEqual(self.client.get(f"/api/sc/audit?by={denise.pk}&only=views").json()["matched"], 1)
        # Looking is itself recorded, in words, from the next look on.
        seen = [e["text"] for e in self.client.get("/api/sc/audit?only=views").json()["entries"]]
        self.assertIn(f"{linda.name} looked at what {denise.name} did, in the audit log", seen)

    def test_done_to_one_member(self):
        linda = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=linda, role="secretary")
        self.sign_in_as(linda)
        self.client.get(f"/api/sc/person/{self.bob.pk}")
        from club.util import audit
        audit(None, "sc", "door-checkin", self.bob)
        self.sign_in_as(self.bob)
        self.post("/api/auth/signout-others")  # by Bob and about Bob
        self.sign_in_as(linda)
        r = self.client.get(f"/api/sc/audit?to={self.bob.pk}").json()
        texts = [e["text"] for e in r["entries"]]
        self.assertEqual(r["to"]["id"], self.bob.pk)
        self.assertIn(f"{linda.name} opened {self.bob.name}'s record", texts)
        self.assertTrue(any("checked" in t and self.bob.name in t for t in texts))
        self.assertIn({"id": self.bob.pk, "name": self.bob.name}, r["people_to"])
        # Both at once: what Linda did to Bob.
        both = self.client.get(f"/api/sc/audit?by={linda.pk}&to={self.bob.pk}").json()
        # Her look a moment ago at what was done to Bob is itself something she did about Bob.
        self.assertEqual([e["text"] for e in both["entries"]], [
            f"{linda.name} looked at what was done to {self.bob.name}'s record, in the audit log",
            f"{linda.name} opened {self.bob.name}'s record"])
        seen = {(e["text"], e["detail"]) for e in self.client.get("/api/sc/audit?only=views").json()["entries"]}
        self.assertIn((f"{linda.name} looked at what was done to {self.bob.name}'s record, in the audit log", ""), seen)
        self.assertIn((f"{linda.name} looked at what {linda.name} did, in the audit log".replace(f"what {linda.name} did", "what they did"),
                       f"Only what was done to {self.bob.name}. "), seen)

    def test_entries_read_as_plain_sentences(self):
        """ux-review 2026-12-18: a list filter showed as "soon", and "Linda Park opened Linda Park's record"."""
        linda = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=linda, role="secretary")
        self.sign_in_as(linda)
        self.client.get("/api/sc/people?status=soon")
        self.client.get("/api/sc/people?q=hen")
        self.client.get(f"/api/sc/person/{linda.pk}")
        self.client.get("/api/sc/audit?only=roles")
        self.client.get(f"/api/sc/audit?by={linda.pk}")
        seen = {(e["text"], e["detail"]) for e in self.client.get("/api/sc/audit?only=views").json()["entries"]}
        self.assertIn((f"{linda.name} opened the members list", "Renewal due"), seen)
        self.assertIn((f"{linda.name} opened the members list", 'Searched for "hen"'), seen)
        self.assertIn((f"{linda.name} opened their own record", ""), seen)
        self.assertIn((f"{linda.name} opened the audit log", "Role changes"), seen)
        self.assertIn((f"{linda.name} looked at what they did, in the audit log", ""), seen)

    def test_member_filters_refuse_odd_ids(self):
        linda = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=linda, role="secretary")
        self.sign_in_as(linda)
        for key in ["by", "to"]:
            for bad in ["abc", "-1", "0", "1.5", "99999999", "9" * 40, "", "1%20OR%201=1"]:
                self.assertEqual(self.client.get(f"/api/sc/audit?{key}={bad}").status_code, 404, (key, bad))
        self.sign_in_as(self.bob)
        self.assertEqual(self.client.get(f"/api/sc/audit?by={self.bob.pk}").status_code, 403, "still officers only")

    def test_non_officers_cannot_read_the_log(self):
        self.sign_in_as(self.bob)
        self.assertEqual(self.client.get("/api/sc/audit").status_code, 403)



class OfficerEditTests(Base):
    """Officers correct member records from the Members tab (DESIGN.md D7)."""
    def setUp(self):
        super().setUp()
        self.linda = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=self.linda, role="treasurer")
        self.sign_in_as(self.linda)

    def edit(self, who, **data):
        return self.post(f"/api/sc/person/{who.pk}/edit", data)

    def test_officer_corrects_details_and_status(self):
        r = self.edit(self.bob, name="Robert J. Hennessey", phone="602-555-0199",
                      addresses=[{"line1": "1 Main St", "city": "Mesa", "state": "az", "zip": "85201"}],
                      term_end="2027-12-31", lifetime=True, since="2011")
        self.assertEqual(r.status_code, 200)
        self.bob.refresh_from_db()
        self.assertEqual((self.bob.name, self.bob.member_since, self.bob.lifetime), ("Robert J. Hennessey", 2011, True))
        self.assertEqual(self.bob.addresses[0]["state"], "AZ")
        e = AuditEntry.objects.filter(action="member-edit").last()
        self.assertIn("lifetime: False to True", e.detail)
        self.assertIn("edit", self.client.get(f"/api/sc/person/{self.bob.pk}").json()["person"])

    def test_officer_sets_interests_from_the_fixed_list(self):
        """The owner (2026-12-13): officers may pick interests for members they know. Only the
        fixed list, never free text; email and phone sharing stay the member's own choice."""
        Person.objects.filter(pk=self.bob.pk).update(interests=["Headphones"])
        r = self.edit(self.bob, interests=["Vinyl Collecting", "Headphones", "Listening in the nude", 7, "Vinyl Collecting"])
        self.assertEqual(r.status_code, 200)
        self.bob.refresh_from_db()
        self.assertEqual(self.bob.interests, ["Vinyl Collecting", "Headphones"])
        e = AuditEntry.objects.filter(action="member-edit").last()
        self.assertIn("interests: added Vinyl Collecting", e.detail)
        r = self.edit(self.bob, interests=["Vinyl Collecting"])
        self.assertIn("removed Headphones", AuditEntry.objects.filter(action="member-edit").last().detail)
        self.assertEqual(self.edit(self.bob, interests="Headphones").status_code, 400)
        ed = self.client.get(f"/api/sc/person/{self.bob.pk}").json()["person"]["edit"]
        self.assertIn("Live Music", ed["interest_choices"])
        sharing = dict(self.bob.sharing or {})
        self.edit(self.bob, sharing={"email": True, "phone": True})
        self.bob.refresh_from_db()
        self.assertEqual(self.bob.sharing or {}, sharing, "officers never change what a member shares")

    def test_only_what_the_officer_changed_is_logged(self):
        """The owner (2026-12-13): adding an interest also logged "addresses", though the
        address was untouched. The form sends every field back; a stored address may lack some."""
        stored = [{"line1": "1 Main St", "line2": "", "city": "Mesa", "state": "AZ", "zip": "85201"}]
        Person.objects.filter(pk=self.bob.pk).update(addresses=stored, nickname="", interests=[])
        self.bob.refresh_from_db()
        form = {"name": self.bob.name, "nickname": "", "email": self.bob.email, "phone": self.bob.phone,
                "addresses": [{**stored[0], "season": ""}, {"line1": "", "line2": "", "city": "", "state": "", "zip": "", "season": ""}],
                "since": str(self.bob.member_since or ""), "lifetime": self.bob.lifetime,
                "interests": ["Room Acoustics & DSP"]}
        if not self.bob.awaiting_welcome:
            form["term_end"] = self.bob.term_end.isoformat() if self.bob.term_end else ""
        r = self.edit(self.bob, **form)
        self.assertEqual(r.json()["changed"], 1)
        self.assertEqual(AuditEntry.objects.filter(action="member-edit").last().detail, "interests: added Room Acoustics & DSP")
        self.bob.refresh_from_db()
        self.assertEqual(self.bob.addresses, stored, "an untouched address is left as it was")

    def test_bad_values_are_refused(self):
        other = Person.objects.exclude(pk__in=[self.bob.pk, self.linda.pk]).first()
        self.assertEqual(self.edit(self.bob, email=other.email).status_code, 400)
        self.assertEqual(self.edit(self.bob, term_end="someday").status_code, 400)
        self.assertEqual(self.edit(self.bob, since="1800").status_code, 400)
        self.assertEqual(self.edit(self.bob, lifetime="yes").status_code, 400)
        self.assertEqual(self.edit(self.bob, name=" ").status_code, 400)

    def test_not_your_own_record(self):
        self.assertEqual(self.edit(self.linda, lifetime=True).status_code, 403)
        self.linda.refresh_from_db()
        self.assertFalse(self.linda.lifetime)

    def test_other_sc_roles_cannot_edit(self):
        greeter = Person.objects.exclude(pk__in=[self.bob.pk, self.linda.pk]).first()
        Role.objects.create(person=greeter, role="greeter")
        self.client.post("/api/auth/signout")
        self.sign_in_as(greeter)
        self.assertEqual(self.edit(self.bob, name="Bob").status_code, 403)



class RosterRemovalTests(Base):
    """Officers take people off the roster: moved, died, left, removed, or a test record (DESIGN.md D26)."""
    def setUp(self):
        super().setUp()
        self.linda = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=self.linda, role="treasurer")
        self.officer = Client()
        self.client, self.officer = self.officer, self.client  # sign_in_as uses self.client
        self.sign_in_as(self.linda)
        self.client, self.officer = self.officer, self.client
        # Bob is signed in on his own device, with a passkey and an unused sign-in code.
        self.sign_in_as(self.bob)
        Passkey.objects.create(person=self.bob, credential_id=b"x", credential_id_b64="eA", public_key=b"k")
        self.post("/api/auth/email", {"email": self.bob.email})

    def remove(self, who, **data):
        return self.officer.post(f"/api/sc/person/{who.pk}/remove", json.dumps(data), content_type="application/json")

    def test_moved_away_takes_them_off_every_list_and_signs_them_out(self):
        token = self.bob.card_token
        Role.objects.create(person=self.bob, role="greeter")
        self.assertEqual(self.client.get("/api/me").status_code, 200)
        r = self.remove(self.bob, reason="moved", note="To Oregon")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["person"]["membership"]["status"], "removed")
        self.bob.refresh_from_db()
        self.assertEqual(rules.status(self.bob), "removed")
        self.assertNotEqual(self.bob.card_token, token)
        self.assertEqual(self.bob.name, "Robert Hennessey")  # kept: only a test record is erased
        self.assertFalse(self.bob.passkeys.exists())
        self.assertEqual(self.bob.roles_now(), [])
        self.assertTrue(AuditEntry.objects.filter(action="role-end", subject=self.bob, detail="greeter").exists())
        e = AuditEntry.objects.filter(action="member-remove", subject=self.bob).get()
        self.assertEqual((e.actor, e.detail), (self.linda, "Moved away; To Oregon"))
        # Signed out at once, and the unused code no longer works.
        self.assertEqual(self.client.get("/api/me").json().get("person"), None)
        _, code, _ = last_mail()
        self.assertEqual(self.post("/api/auth/code", {"email": self.bob.email, "code": code}).status_code, 400)
        # A new request gets a "membership has ended" email, with no code.
        self.post("/api/auth/email", {"email": self.bob.email})
        m, code, link = last_mail()
        self.assertIn("membership has ended", m.body)
        self.assertEqual((code, link), (None, None))
        # Not at the door: by card, by name, by id, or as a "new" guest.
        o = lambda url, d: self.officer.post(url, json.dumps(d), content_type="application/json")
        self.assertTrue(o("/api/sc/checkin", {"code": token}).json().get("unknown"))
        self.assertEqual(o("/api/sc/checkin", {"person_id": self.bob.pk}).status_code, 404)
        self.assertEqual(self.officer.get("/api/sc/search?q=Robert").json()["people"], [])
        self.assertEqual(o("/api/sc/guest", {"name": "Robert Hennessey"}).status_code, 409)
        self.assertEqual(o("/api/sc/payment", {"person_id": self.bob.pk, "method": "cash"}).status_code, 404)
        # Gone from the member lists, except the officers' own "Off the roster" filter.
        people = self.officer.get("/api/sc/people?status=current").json()
        self.assertEqual(people["counts"].get("removed"), 1)
        self.assertNotIn(self.bob.pk, [p["id"] for p in people["people"]])
        self.assertEqual([p["id"] for p in self.officer.get("/api/sc/people?status=removed").json()["people"]], [self.bob.pk])
        from club import newsletter
        self.assertNotIn(self.bob, newsletter.recipients())
        # Nothing to edit, email or grant until they're put back.
        self.assertEqual(self.officer.post(f"/api/sc/person/{self.bob.pk}/edit", json.dumps({"phone": "1"}),
                                           content_type="application/json").status_code, 409)
        self.assertEqual(o("/api/sc/send-link", {"person_id": self.bob.pk}).status_code, 409)
        self.assertEqual(o("/api/sc/role/grant", {"person_id": self.bob.pk, "role": "greeter"}).status_code, 409)
        # Joining again with the same address sends them to an officer, not round in circles.
        r = self.post("/api/join", {"phone": "602-555-0142", "addresses": HOME, "name": "Robert Hennessey", "email": self.bob.email})
        self.assertEqual(r.status_code, 409)
        self.assertIn("ended", r.json()["error"])

    def test_put_back_on_the_roster(self):
        before = rules.status(self.bob)
        self.remove(self.bob, reason="left")
        r = self.officer.post(f"/api/sc/person/{self.bob.pk}/restore", "{}", content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        self.bob.refresh_from_db()
        self.assertEqual(rules.status(self.bob), before)
        self.assertTrue(AuditEntry.objects.filter(action="member-restore", subject=self.bob).exists())
        self.client.post("/api/auth/signout")
        self.assertEqual(self.sign_in_as(self.bob).status_code, 200)

    def test_a_test_record_is_erased_but_payments_and_the_audit_log_stay(self):
        Payment.objects.create(person=self.bob, purpose="renew", amount=35, method="cash")
        r = self.remove(self.bob, reason="duplicate")
        self.assertEqual(r.status_code, 200, r.content)
        self.bob.refresh_from_db()
        self.assertEqual((self.bob.name, self.bob.email, self.bob.phone, self.bob.addresses), ("Removed record", None, "", []))
        self.assertIsNone(self.bob.home_lat)
        self.assertTrue(self.bob.payments.exists())
        self.assertIn("was Robert Hennessey", AuditEntry.objects.get(action="member-remove").detail)
        self.assertEqual(AuditEntry.verify_chain()[1], None)
        self.assertEqual(self.officer.get("/api/sc/people?status=removed").json()["people"], [])
        r = self.officer.post(f"/api/sc/person/{self.bob.pk}/restore", "{}", content_type="application/json")
        self.assertEqual(r.status_code, 409)
        # The address is free for a fresh join.
        self.assertFalse(Person.objects.filter(email="robert.hennessey@example.com").exists())

    def test_what_is_refused(self):
        self.assertEqual(self.remove(self.bob).status_code, 400)  # a reason is needed
        self.assertEqual(self.remove(self.bob, reason="because").status_code, 400)
        self.assertEqual(self.remove(self.bob, reason="other").status_code, 400)  # "other" says why
        self.assertEqual(self.remove(self.linda, reason="moved").status_code, 403)  # never yourself
        carol = Person.objects.create(name="Carol Hennessey", email="carol.h@example.com", household_of=self.bob)
        r = self.remove(self.bob, reason="died")
        self.assertEqual(r.status_code, 409)
        self.assertIn("leads a household", r.json()["error"])
        # A household member can go; the leader's membership is untouched.
        self.assertEqual(self.remove(carol, reason="moved").status_code, 200)
        carol.refresh_from_db()
        self.assertIsNone(carol.household_of)
        self.assertEqual(self.remove(self.bob, reason="died").status_code, 200)
        self.assertEqual(self.remove(self.bob, reason="died").status_code, 409)  # already off
        # Members and greeters can't do it.
        self.client.post("/api/auth/signout")
        self.sign_in_as(Person.objects.get(email="mike.brandt@example.com"))
        self.assertEqual(self.post(f"/api/sc/person/{self.linda.pk}/remove", {"reason": "moved"}).status_code, 403)

    def test_reminders_skip_people_off_the_roster(self):
        from club import reminders
        Person.objects.filter(pk=self.bob.pk).update(term_end=rules.today() + timedelta(days=7), lifetime=False,
                                                     awaiting_welcome=False)
        self.remove(self.bob, reason="moved")
        reminders.send_due(only=self.bob.email)
        self.assertFalse(self.bob.reminders.exists())
        self.officer.post(f"/api/sc/person/{self.bob.pk}/restore", "{}", content_type="application/json")
        reminders.send_due(only=self.bob.email)
        self.assertTrue(self.bob.reminders.exists())  # so the filter, not something else, held it back
