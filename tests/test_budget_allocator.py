"""Unit tests for the $500 budget allocator."""

import pytest

from backlink_intelligence.budget_allocator import (
    DEFAULT_SPLIT,
    BudgetAllocator,
    BudgetExceeded,
    WARNING_UTILIZATION,
)
from backlink_intelligence.models import (
    BudgetCategory,
    PipelineRow,
    PipelineStatus,
)


def test_default_split_totals_500() -> None:
    assert sum(DEFAULT_SPLIT.values()) == 500.0


def test_default_split_matches_playbook() -> None:
    assert DEFAULT_SPLIT[BudgetCategory.GUEST_POST] == 200
    assert DEFAULT_SPLIT[BudgetCategory.NICHE_EDIT] == 150
    assert DEFAULT_SPLIT[BudgetCategory.DIGITAL_PR] == 100
    assert DEFAULT_SPLIT[BudgetCategory.TESTING] == 50


def test_charge_within_limit() -> None:
    a = BudgetAllocator()
    a.charge(BudgetCategory.GUEST_POST, 95)
    a.charge(BudgetCategory.GUEST_POST, 100)
    line = a.line(BudgetCategory.GUEST_POST)
    assert line.spent == 195.0
    assert line.remaining == 5.0


def test_charge_exceeding_raises() -> None:
    a = BudgetAllocator()
    a.charge(BudgetCategory.GUEST_POST, 195)
    with pytest.raises(BudgetExceeded):
        a.charge(BudgetCategory.GUEST_POST, 10)


def test_charge_negative_rejected() -> None:
    a = BudgetAllocator()
    with pytest.raises(ValueError):
        a.charge(BudgetCategory.TESTING, -5)


def test_can_afford_predicate() -> None:
    a = BudgetAllocator()
    a.charge(BudgetCategory.NICHE_EDIT, 140)
    assert a.can_afford(BudgetCategory.NICHE_EDIT, 10) is True
    assert a.can_afford(BudgetCategory.NICHE_EDIT, 11) is False


def test_warnings_fire_at_80pct() -> None:
    a = BudgetAllocator()
    # 80% of 200 = 160
    a.charge(BudgetCategory.GUEST_POST, 160)
    warnings = a.warnings()
    assert any("Guest Posts" in w for w in warnings)
    assert a.line(BudgetCategory.GUEST_POST).utilization >= WARNING_UTILIZATION


def test_warnings_silent_below_threshold() -> None:
    a = BudgetAllocator()
    a.charge(BudgetCategory.DIGITAL_PR, 75)  # 75% of 100
    assert a.warnings() == []


def test_from_pipeline_reconstructs_spend() -> None:
    rows = [
        PipelineRow(
            date="2026-04-01",
            site="a.com",
            link_type=BudgetCategory.GUEST_POST,
            cost=95,
            status=PipelineStatus.PAID,
        ),
        PipelineRow(
            date="2026-04-02",
            site="b.com",
            link_type=BudgetCategory.GUEST_POST,
            cost=80,
            status=PipelineStatus.LIVE,
        ),
        # Prospecting status should NOT count yet
        PipelineRow(
            date="2026-04-03",
            site="c.com",
            link_type=BudgetCategory.GUEST_POST,
            cost=200,
            status=PipelineStatus.PROSPECTING,
        ),
    ]
    a = BudgetAllocator.from_pipeline(rows)
    assert a.line(BudgetCategory.GUEST_POST).spent == 175.0
    assert a.total_budget == 500.0
    assert a.total_spent == 175.0
