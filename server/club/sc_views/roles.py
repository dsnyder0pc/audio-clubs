"""Roles, assigned by club officers only (D7)."""
from datetime import timedelta

from django.db.models import Q
from django.views.decorators.http import require_GET, require_POST

from .. import rules
from ..models import Person, Role
from ..util import as_id, audit, body, err, needs, ok
from .common import OFF_ROSTER, brief


# ---------- Roles (club officers only, DESIGN.md D7) ----------

# The Site admin role is granted only on the server (grant_role), never here.
ASSIGNABLE = [(k, label) for k, label in Role.ROLES if k != "admin"]


SELF_CHANGE = "Another officer has to change your own roles. That way no one can give themselves more access."


def _active_roles():
    today = rules.today()
    return (Role.objects.filter(start__lte=today).filter(Q(end__isnull=True) | Q(end__gte=today))
            .select_related("person").order_by("person__name", "role"))


@require_GET
@needs("roles")
def roles(request):
    labels = dict(Role.ROLES)
    return ok({"roles": [{"key": k, "label": label} for k, label in ASSIGNABLE],
               "holders": [{"id": r.pk, "person_id": r.person_id, "name": r.person.name, "role": r.role,
                            "portrait": brief(r.person)["portrait"],
                            "label": labels.get(r.role, r.role), "since": r.start.strftime("%b %-d, %Y"),
                            "mine": r.person_id == request.person.pk, "fixed": r.role == "admin"}
                           for r in _active_roles()]})


@require_POST
@needs("roles")
def role_grant(request):
    data = body(request)
    role = data.get("role")
    if not isinstance(role, str) or role not in dict(ASSIGNABLE):
        return err("Please pick a role.")
    p = Person.objects.filter(pk=as_id(data.get("person_id"))).first()
    if not p:
        return err("Not found.", 404)
    if p.pk == request.person.pk:
        return err(SELF_CHANGE, 403)
    if p.removed_on:
        return err(OFF_ROSTER, 409)
    if role not in p.roles_now():
        Role.objects.create(person=p, role=role, start=rules.today())
        audit(request, "sc", "role-grant", p, detail=role)
    return ok({"name": p.name, "roles": p.roles_now()})


@require_POST
@needs("roles")
def role_end(request):
    r = _active_roles().filter(pk=as_id(body(request).get("id"))).first()
    if not r or r.role == "admin":
        return err("Not found.", 404)
    if r.person_id == request.person.pk:
        return err(SELF_CHANGE, 403)
    # Access ends now, not at midnight: an active role is one whose end is today or later.
    r.end = rules.today() - timedelta(days=1)
    r.save(update_fields=["end"])
    audit(request, "sc", "role-end", r.person, detail=r.role)
    return ok({"name": r.person.name, "roles": r.person.roles_now()})
