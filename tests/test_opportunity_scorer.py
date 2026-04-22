"""Unit tests for the GSC opportunity scorer."""

import pytest

from backlink_intelligence.models import GSCAction
from backlink_intelligence.opportunity_scorer import (
    PRIORITY_SCORE_THRESHOLD,
    build_opportunities,
    group_by_page,
    opportunity_score,
)


def test_score_formula_basic() -> None:
    # (impressions / 100) * (20 - position)
    # 5000 / 100 * (20 - 10) = 50 * 10 = 500
    assert opportunity_score(5000, 10) == 500.0


def test_score_zero_when_position_at_or_above_20() -> None:
    assert opportunity_score(10000, 20) == 0.0


def test_score_zero_when_invalid_position() -> None:
    assert opportunity_score(1000, 0) == 0.0


def test_build_opportunities_filters_lhf_band() -> None:
    rows = [
        # in band
        {"page": "/a", "query": "k1", "impressions": 4000, "position": 8.0, "ctr": 0.05, "clicks": 10},
        # out of band — position < 5
        {"page": "/b", "query": "k2", "impressions": 4000, "position": 2.0, "ctr": 0.5, "clicks": 50},
        # out of band — position > 20
        {"page": "/c", "query": "k3", "impressions": 4000, "position": 25.0, "ctr": 0.0, "clicks": 0},
        # too few impressions
        {"page": "/d", "query": "k4", "impressions": 30, "position": 12.0, "ctr": 0.0, "clicks": 0},
    ]
    out = build_opportunities(rows, min_impressions=100)
    assert len(out) == 1
    assert out[0].page == "/a"
    assert out[0].query == "k1"


def test_priority_threshold_marks_high_score() -> None:
    rows = [
        {"page": "/big", "query": "k1", "impressions": 5000, "position": 6.0, "ctr": 0.04, "clicks": 100},
        {"page": "/small", "query": "k2", "impressions": 200, "position": 18.0, "ctr": 0.0, "clicks": 0},
    ]
    out = build_opportunities(rows)
    by_query = {o.query: o for o in out}
    assert by_query["k1"].opportunity_score >= PRIORITY_SCORE_THRESHOLD
    assert by_query["k1"].is_priority is True
    assert by_query["k2"].is_priority is False


def test_action_recommendation_bands() -> None:
    rows = [
        # position 7 with low CTR → REFRESH
        {"page": "/a", "query": "k1", "impressions": 1000, "position": 7.0, "ctr": 0.005, "clicks": 5},
        # position 7 with healthy CTR → EARN_LINKS
        {"page": "/b", "query": "k2", "impressions": 1000, "position": 7.0, "ctr": 0.08, "clicks": 80},
        # position 13 → INTERNAL_LINKS
        {"page": "/c", "query": "k3", "impressions": 1000, "position": 13.0, "ctr": 0.0, "clicks": 0},
        # position 18 → BUILD_CONTENT
        {"page": "/d", "query": "k4", "impressions": 1000, "position": 18.0, "ctr": 0.0, "clicks": 0},
    ]
    out = {o.query: o for o in build_opportunities(rows)}
    assert out["k1"].action == GSCAction.REFRESH
    assert out["k2"].action == GSCAction.EARN_LINKS
    assert out["k3"].action == GSCAction.INTERNAL_LINKS
    assert out["k4"].action == GSCAction.BUILD_CONTENT


def test_results_sorted_descending_by_score() -> None:
    rows = [
        {"page": "/a", "query": "k1", "impressions": 200, "position": 18.0, "ctr": 0.0, "clicks": 0},
        {"page": "/b", "query": "k2", "impressions": 5000, "position": 6.0, "ctr": 0.04, "clicks": 100},
        {"page": "/c", "query": "k3", "impressions": 1500, "position": 12.0, "ctr": 0.01, "clicks": 5},
    ]
    out = build_opportunities(rows)
    scores = [o.opportunity_score for o in out]
    assert scores == sorted(scores, reverse=True)


def test_group_by_page_buckets_correctly() -> None:
    rows = [
        {"page": "/a", "query": "k1", "impressions": 1000, "position": 8.0, "ctr": 0.04, "clicks": 30},
        {"page": "/a", "query": "k2", "impressions": 2000, "position": 11.0, "ctr": 0.02, "clicks": 20},
        {"page": "/b", "query": "k3", "impressions": 800,  "position": 14.0, "ctr": 0.01, "clicks": 5},
    ]
    opps = build_opportunities(rows)
    grouped = group_by_page(opps)
    assert set(grouped.keys()) == {"/a", "/b"}
    assert len(grouped["/a"]) == 2
    # Within a page, highest score first
    assert grouped["/a"][0].opportunity_score >= grouped["/a"][1].opportunity_score
