"""Built-in mock department receiver. No real department is contacted; it only stores what it was sent, exactly once."""
from __future__ import annotations

from .models import MockReceipt


def receive(event_key: str, payload: dict) -> str:
    """Store the work order and return its receipt number. Replaying the same key returns the same receipt."""
    receipt, _ = MockReceipt.objects.get_or_create(event_key=event_key, defaults={"payload": payload})
    return receipt.receipt_no
