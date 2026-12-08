"""Print a fingerprint of the club's data as JSON: row counts for every table,
the newest id in each, and whether the audit log's hash chain is intact.
Migrations and restore tests compare the output before and after.
    manage.py data_check            (exit status 1 if the audit chain is broken)"""
import json

from django.apps import apps
from django.core.management.base import BaseCommand
from django.db.models import Max

from club.models import AuditEntry


class Command(BaseCommand):
    def handle(self, **_):
        tables = {}
        for model in apps.get_app_config("club").get_models():
            qs = model.objects.all()
            tables[model._meta.db_table] = {"rows": qs.count(), "max_id": qs.aggregate(m=Max("pk"))["m"]}
        count, broken, last = AuditEntry.verify_chain()
        out = {"tables": tables, "audit": {"entries": count, "chain_ok": broken is None,
                                            "broken_at": broken, "last_hash": last}}
        self.stdout.write(json.dumps(out, indent=1, sort_keys=True, default=str))
        if broken is not None:
            raise SystemExit(1)
