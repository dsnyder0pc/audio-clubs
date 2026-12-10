"""Find or create the club's yearly auto-renew plan at PayPal for the current dues, and
print its id for PAYPAL_PLAN_ID in the site's env file (DESIGN.md D11)."""
from django.core.management.base import BaseCommand, CommandError

from club import paypal, rules


class Command(BaseCommand):
    help = "Find or create the yearly membership plan at PayPal and print its id."

    def handle(self, *args, **opts):
        if paypal.configured_mode() not in ("sandbox", "live"):
            raise CommandError("PAYPAL_MODE must be sandbox or live.")
        plan = paypal.ensure_plan(rules.dues())
        self.stdout.write(f"{paypal.configured_mode()} plan for ${rules.dues():.2f} a year: {plan}")
        self.stdout.write(f"Set PAYPAL_PLAN_ID={plan} in the env file and restart.")
