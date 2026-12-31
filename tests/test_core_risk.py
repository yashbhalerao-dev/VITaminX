"""C2: critical risk goes to a person even when the category allows automation."""
import pytest

from agents import policy
from core.models import Category
from tests.conftest import ROUTINE, make_grievance

pytestmark = pytest.mark.django_db


def routine_category():
    return Category.objects.filter(sensitive=False, auto_resolution_allowed=True).exclude(default_priority="CRITICAL").first()


def test_stated_critical_urgency_is_never_automatic():
    category = routine_category()
    assert not policy.evaluate(category, 0.99, [], [], []).human_review
    d = policy.evaluate(category, 0.99, [], [], [], urgency="CRITICAL")
    assert d.human_review and not d.auto_resolve_allowed and not d.identity_hiding


def test_a_critical_priority_category_is_never_automatic():
    category = routine_category()
    category.default_priority = "CRITICAL"
    assert policy.evaluate(category, 0.99, [], [], []).human_review


def test_the_pipeline_holds_a_critical_report():
    g = make_grievance(ROUTINE, urgency="CRITICAL", confidence=0.99)
    assert g.requires_human_review and not g.auto_resolved
    assert any("critical risk" in r for r in g.policy_reasons)
