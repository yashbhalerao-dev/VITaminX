import logging
import time

from django.core.management.base import BaseCommand

from agents import sla

log = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Run the deadline sweep (alerts, escalations, redelivery) once, or every N minutes."

    def add_arguments(self, parser):
        parser.add_argument("--every", type=int, default=0, help="minutes between sweeps; 0 runs once")

    def handle(self, *args, every: int = 0, **options):
        while True:
            try:
                self.stdout.write(f"sweep: {sla.run_checks()}")
            except Exception:
                if every <= 0:
                    raise
                log.exception("deadline sweep failed; trying again at the next interval")
            if every <= 0:
                return
            time.sleep(every * 60)
