"""C6: a work order that was recorded but never sent is sent by the sweep, once."""
from datetime import timedelta

import pytest
from django.utils import timezone

from agents import actions
from agents.models import MockReceipt
from grievances.models import WorkOrder
from tests.conftest import ROUTINE, make_grievance

pytestmark = pytest.mark.django_db


def test_a_stuck_queued_order_is_delivered_and_a_fresh_one_is_left_alone():
    g = make_grievance(ROUTINE)
    wo = g.work_orders.first()
    WorkOrder.objects.filter(pk=wo.pk).update(status="QUEUED", created_at=timezone.now())
    assert actions.retry_failed_work_orders() == 0
    WorkOrder.objects.filter(pk=wo.pk).update(created_at=timezone.now() - timedelta(minutes=5))
    assert actions.retry_failed_work_orders() == 1
    assert actions.retry_failed_work_orders() == 0
    wo.refresh_from_db()
    assert wo.status == "MOCK_DISPATCHED"
    assert MockReceipt.objects.filter(event_key=wo.payload["event_key"]).count() == 1
