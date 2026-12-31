"""Recurrence forecast: has this kind of problem kept coming back in this taluka?

A transparent counting rule, not a trained model: the problem is flagged when reports of the same category in the same
taluka fall in at least MIN_MONTHS different calendar months of the last year (historical and live records together),
or when the live recurrence count is already MIN_MONTHS or more.
"""
from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

from core.models import HistoricalCase
from grievances.models import Grievance

WINDOW_DAYS = 365
MIN_MONTHS = 2


def months_with_reports(g: Grievance) -> int:
    """Distinct months, before this report's month, with a report of the same category in the same taluka."""
    if not g.category_id or not g.taluka:
        return 0
    since = timezone.now() - timedelta(days=WINDOW_DAYS)
    dates = list(HistoricalCase.objects.filter(category_id=g.category_id, taluka=g.taluka, submission_date__gte=since.date())
                 .values_list("submission_date", flat=True))
    live = Grievance.objects.filter(category_id=g.category_id, taluka=g.taluka, created_at__gte=since).exclude(pk=g.pk)
    if g.group_id:
        live = live.exclude(group_id=g.group_id)  # other reports of the same incident are not a return of an old one
    dates += [timezone.localtime(d) for d in live.values_list("created_at", flat=True)]
    today = timezone.localdate()
    return len({(d.year, d.month) for d in dates} - {(today.year, today.month)})


def apply(g: Grievance) -> bool:
    months = months_with_reports(g)
    g.recurrence_history_months = months
    g.likely_to_recur = months >= MIN_MONTHS or g.recurrence_count >= MIN_MONTHS
    g.save(update_fields=["recurrence_history_months", "likely_to_recur"])
    return g.likely_to_recur
