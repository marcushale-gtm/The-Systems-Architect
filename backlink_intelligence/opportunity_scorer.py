"""
GSC opportunity scoring (Step 1 of the monthly loop).

Score formula (from the playbook):
    score = (impressions / 100) * (20 - position)

Bands:
    score >= 50  → priority
    position 5..20 only (LHF window)
    impressions  >= MIN_IMPRESSIONS (default 100)

`build_opportunities()` is the single entry point used by the orchestrator.
"""

from __future__ import annotations

import logging
from typing import Any, Iterable

from backlink_intelligence.models import GSCAction, GSCOpportunity

logger = logging.getLogger(__name__)

LHF_POS_MIN = 5.0
LHF_POS_MAX = 20.0
PRIORITY_SCORE_THRESHOLD = 50.0
MIN_IMPRESSIONS_DEFAULT = 100


def opportunity_score(impressions: int, position: float) -> float:
    """Pure formula — exposed for tests and re-use."""
    if position <= 0:
        return 0.0
    return round((impressions / 100.0) * max(0.0, 20.0 - position), 2)


def _action_for(position: float, ctr: float) -> GSCAction:
    """Pick a recommended action band based on where the page sits."""
    if position <= 10 and ctr < 0.02:
        return GSCAction.REFRESH  # ranking is fine, snippet/title underperforms
    if position <= 10:
        return GSCAction.EARN_LINKS  # push from page 1 bottom into top 5
    if position <= 15:
        return GSCAction.INTERNAL_LINKS  # internal cluster boost first
    return GSCAction.BUILD_CONTENT  # weak relevance — needs depth


def build_opportunities(
    gsc_rows: Iterable[dict[str, Any]],
    min_impressions: int = MIN_IMPRESSIONS_DEFAULT,
    pos_min: float = LHF_POS_MIN,
    pos_max: float = LHF_POS_MAX,
) -> list[GSCOpportunity]:
    """Filter GSC rows to LHF band and score them.

    Sorted highest-score first. `is_priority` is set when score >= 50.
    """
    out: list[GSCOpportunity] = []
    for r in gsc_rows:
        position = float(r.get("position", 0))
        impressions = int(r.get("impressions", 0))
        if impressions < min_impressions:
            continue
        if position < pos_min or position > pos_max:
            continue

        score = opportunity_score(impressions, position)
        ctr = float(r.get("ctr", 0.0))
        opp = GSCOpportunity(
            page=r.get("page", ""),
            query=r.get("query", ""),
            impressions=impressions,
            position=position,
            ctr=ctr,
            clicks=int(r.get("clicks", 0)),
            opportunity_score=score,
            action=_action_for(position, ctr),
            is_priority=score >= PRIORITY_SCORE_THRESHOLD,
        )
        out.append(opp)

    out.sort(key=lambda o: o.opportunity_score, reverse=True)
    logger.info(
        "Scored %d GSC rows → %d in LHF band, %d priority",
        sum(1 for _ in gsc_rows) if hasattr(gsc_rows, "__len__") else len(out),
        len(out),
        sum(1 for o in out if o.is_priority),
    )
    return out


def group_by_page(opps: Iterable[GSCOpportunity]) -> dict[str, list[GSCOpportunity]]:
    """Bucket opportunities by target page (used by the page prioritizer)."""
    groups: dict[str, list[GSCOpportunity]] = {}
    for o in opps:
        groups.setdefault(o.page, []).append(o)
    for page in groups:
        groups[page].sort(key=lambda o: o.opportunity_score, reverse=True)
    return groups
