"""
$500 monthly budget allocator (Step 4 of the monthly loop).

Fixed split (per playbook):
    Guest Posts  $200
    Niche Edits  $150
    Digital PR   $100
    Testing      $50

Use:
    allocator = BudgetAllocator()
    allocator.charge(BudgetCategory.GUEST_POST, 95)   # ok
    allocator.charge(BudgetCategory.GUEST_POST, 120)  # raises BudgetExceeded

The allocator is the gate between Notion `Negotiating → Paid` transitions
and the Sheet `BACKLINK_PIPELINE` `Status=Paid` write. If charge() raises,
the orchestrator refuses the transition and posts a Slack warning.
"""

from __future__ import annotations

import logging
from typing import Iterable

from backlink_intelligence.models import BudgetCategory, BudgetLine, PipelineRow

logger = logging.getLogger(__name__)


DEFAULT_SPLIT: dict[BudgetCategory, float] = {
    BudgetCategory.GUEST_POST: 200.0,
    BudgetCategory.NICHE_EDIT: 150.0,
    BudgetCategory.DIGITAL_PR: 100.0,
    BudgetCategory.TESTING: 50.0,
}

WARNING_UTILIZATION = 0.80  # Slack warning above 80% spent


class BudgetExceeded(ValueError):
    """Raised when a charge would push a category over budget."""


class BudgetAllocator:
    def __init__(self, split: dict[BudgetCategory, float] | None = None) -> None:
        split = split or DEFAULT_SPLIT
        self._lines: dict[BudgetCategory, BudgetLine] = {
            cat: BudgetLine(category=cat, budget=amount) for cat, amount in split.items()
        }

    @classmethod
    def from_pipeline(
        cls,
        pipeline: Iterable[PipelineRow],
        split: dict[BudgetCategory, float] | None = None,
    ) -> "BudgetAllocator":
        """Reconstruct in-month spend from existing pipeline rows
        (Status >= Paid counts as committed)."""
        from backlink_intelligence.models import PipelineStatus

        a = cls(split=split)
        for row in pipeline:
            if row.status in (PipelineStatus.PAID, PipelineStatus.LIVE):
                a._lines[row.link_type].spent += row.cost
        return a

    @property
    def total_budget(self) -> float:
        return round(sum(b.budget for b in self._lines.values()), 2)

    @property
    def total_spent(self) -> float:
        return round(sum(b.spent for b in self._lines.values()), 2)

    def line(self, category: BudgetCategory) -> BudgetLine:
        return self._lines[category]

    def lines(self) -> list[BudgetLine]:
        return list(self._lines.values())

    def can_afford(self, category: BudgetCategory, amount: float) -> bool:
        return self._lines[category].remaining >= amount

    def charge(self, category: BudgetCategory, amount: float) -> BudgetLine:
        if amount < 0:
            raise ValueError("amount must be >= 0")
        line = self._lines[category]
        if amount > line.remaining + 0.001:
            raise BudgetExceeded(
                f"{category.value}: ${amount:.2f} requested, "
                f"only ${line.remaining:.2f} remaining"
            )
        line.spent = round(line.spent + amount, 2)
        return line

    def warnings(self) -> list[str]:
        """Lines whose utilization >= WARNING_UTILIZATION."""
        out: list[str] = []
        for line in self._lines.values():
            if line.utilization >= WARNING_UTILIZATION:
                out.append(
                    f"{line.category.value} at {line.utilization * 100:.0f}% "
                    f"(${line.spent:.2f} of ${line.budget:.2f})"
                )
        return out
