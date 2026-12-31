"""C6 delivery (mock receiver, receipts, retry) and C5 recurrence forecast."""
import datetime

import pytest
from django.utils import timezone

from agents import actions, chat, receiver, sla
from agents.models import MockReceipt
from core.models import HistoricalCase
from grievances.models import Grievance, WorkOrder
from tests.conftest import ROUTINE

pytestmark = pytest.mark.django_db


def filed():
    s = chat.new_session("en")
    chat.handle_message(s, ROUTINE, "en")
    r = chat.confirm(s, {}, {})
    return Grievance.objects.get(reference_no=r["tracking"]["reference_no"])


def test_every_work_order_gets_one_receipt_even_when_replayed():
    wo = filed().work_orders.first()
    assert wo.status == "MOCK_DISPATCHED" and "RCPT-" in wo.response
    first = wo.response
    actions.dispatch_webhook(wo)
    assert wo.response == first
    assert MockReceipt.objects.filter(event_key=wo.payload["event_key"]).count() == 1


def test_receiver_down_then_up_is_retried_by_the_sweep(monkeypatch):
    real = receiver.receive

    def down(key, payload):
        import requests
        raise requests.ConnectionError("receiver down")

    monkeypatch.setattr(receiver, "receive", down)
    g = filed()
    assert g.work_orders.first().status == "FAILED"
    monkeypatch.setattr(receiver, "receive", real)
    out = sla.run_checks()
    assert out["redelivered"] >= 1
    assert not WorkOrder.objects.filter(status="FAILED").exists()


def test_retries_stop_after_the_attempt_limit(monkeypatch):
    def down(key, payload):
        import requests
        raise requests.ConnectionError("receiver down")

    monkeypatch.setattr(receiver, "receive", down)
    g = filed()
    for _ in range(actions.MAX_DELIVERY_ATTEMPTS + 2):
        actions.retry_failed_work_orders()
    assert g.work_orders.first().payload["delivery_attempts"] == actions.MAX_DELIVERY_ATTEMPTS


def test_recurrence_forecast_follows_the_history():
    g = filed()
    past = HistoricalCase.objects.filter(category_id=g.category_id)
    assert past.exists()
    past.update(taluka="Nowhere")
    today = timezone.localdate()
    for case, days in zip(HistoricalCase.objects.filter(category_id=g.category_id)[:2], (40, 100), strict=True):
        case.taluka, case.submission_date = g.taluka, today - datetime.timedelta(days=days)
        case.save()
    g.work_orders.all().delete()
    actions.create_work_order(g)
    g.refresh_from_db()
    assert g.likely_to_recur and g.recurrence_history_months == 2
    HistoricalCase.objects.filter(category_id=g.category_id).update(taluka="Nowhere")
    actions.create_work_order(g)
    g.refresh_from_db()
    assert not g.likely_to_recur and g.recurrence_history_months == 0
