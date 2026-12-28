"""The error log, for people and AI agents: `./scripts/dev.sh manage errors [--site doko-logistics] [--json]`.

Prints open errors newest first, tracebacks included (this runs on the server, for the platform's
own developers). `--fixed <id>` marks one fixed; `--prune-days 90` deletes fixed ones older than that."""
import json
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.portal.models import ErrorLog


class Command(BaseCommand):
    help = "Show the error log (server errors and page problems on every site)."

    def add_arguments(self, parser):
        parser.add_argument("--site", help="Only this site (schema name or the start of a domain)")
        parser.add_argument("--all", action="store_true", help="Fixed ones too")
        parser.add_argument("--limit", type=int, default=20)
        parser.add_argument("--json", action="store_true", help="JSON, for an AI agent")
        parser.add_argument("--no-traceback", action="store_true")
        parser.add_argument("--fixed", type=int, metavar="ID", help="Mark this error fixed")
        parser.add_argument("--prune-days", type=int, metavar="DAYS", help="Delete fixed errors older than this")

    def handle(self, *args, **o):
        if o["fixed"]:
            n = ErrorLog.objects.filter(pk=o["fixed"]).update(resolved_at=timezone.now(), resolved_by="manage.py errors")
            if not n:
                raise CommandError(f"No error #{o['fixed']}")
            self.stdout.write(f"Error #{o['fixed']} marked fixed.")
            return
        if o["prune_days"]:
            n, _ = ErrorLog.objects.filter(resolved_at__lt=timezone.now() - timedelta(days=o["prune_days"])).delete()
            self.stdout.write(f"Deleted {n} fixed errors.")
            return
        qs = ErrorLog.objects.select_related("tenant")
        if not o["all"]:
            qs = qs.filter(resolved_at__isnull=True)
        if o["site"]:
            s = o["site"]
            qs = qs.filter(tenant__schema_name=s.replace("-", "_")) | qs.filter(tenant__domains__domain__startswith=s)
            qs = qs.distinct()
        rows = []
        for e in qs.order_by("-last_seen")[: o["limit"]]:
            rows.append({
                "id": e.pk, "site": e.tenant.schema_name if e.tenant else "platform",
                "domain": (e.tenant.domains.filter(is_primary=True).values_list("domain", flat=True).first() if e.tenant else ""),
                "kind": e.kind, "request": f"{e.method} {e.path}".strip(), "error": e.summary, "where": e.where,
                "count": e.count, "first_seen": e.first_seen.isoformat(), "last_seen": e.last_seen.isoformat(),
                "user": e.user, "fixed": bool(e.resolved_at),
                **({} if o["no_traceback"] else {"traceback": e.traceback}),
            })
        if o["json"]:
            self.stdout.write(json.dumps(rows, indent=2))
            return
        if not rows:
            self.stdout.write("No open errors.")
            return
        for r in rows:
            self.stdout.write(f"#{r['id']} [{r['site']}] {r['kind']} {r['request']}  ({r['count']}x, last {r['last_seen'][:19]})")
            self.stdout.write(f"    {r['error']}")
            if r["where"]:
                self.stdout.write(f"    at {r['where']}")
            if r.get("traceback"):
                self.stdout.write("    " + r["traceback"].strip().replace("\n", "\n    "))
            self.stdout.write("")
