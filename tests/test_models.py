"""Unit tests for data models and scoring logic — no API calls required."""

from __future__ import annotations

import pytest

from backlink_intelligence.models import (
    Competitor,
    LinkGapOpportunity,
    ClassifiedOpportunity,
    LinkType,
    Priority,
)
from backlink_intelligence.link_gap_analyzer import (
    _score_opportunity,
    _score_to_priority,
    _estimate_difficulty,
)
from backlink_intelligence.opportunity_classifier import (
    _heuristic_classify,
    _default_difficulty,
)


class TestScoringModel:
    def test_high_score_gives_high_priority(self) -> None:
        # 3 competitors (score += 9) + DR 70+ (score += 6) + traffic 10k+ (score += 2) = 17
        score = _score_opportunity(competitor_count=3, domain_rating=75, organic_traffic=15_000)
        assert score >= 9
        assert _score_to_priority(score) == Priority.HIGH

    def test_low_dr_low_traffic_gives_low_priority(self) -> None:
        score = _score_opportunity(competitor_count=1, domain_rating=20, organic_traffic=500)
        assert _score_to_priority(score) == Priority.LOW

    def test_medium_score(self) -> None:
        score = _score_opportunity(competitor_count=2, domain_rating=50, organic_traffic=2_000)
        assert _score_to_priority(score) in (Priority.MEDIUM, Priority.HIGH)


class TestDifficultyEstimate:
    def test_many_competitor_links_is_easy(self) -> None:
        assert _estimate_difficulty(dr=80, competitor_count=4) == "easy"

    def test_high_dr_few_competitors_is_hard(self) -> None:
        assert _estimate_difficulty(dr=75, competitor_count=1) == "hard"

    def test_low_dr_is_easy(self) -> None:
        assert _estimate_difficulty(dr=25, competitor_count=1) == "easy"


class TestHeuristicClassification:
    def test_news_domain(self) -> None:
        assert _heuristic_classify("techcrunchnews.com") == LinkType.DIGITAL_PR

    def test_directory_domain(self) -> None:
        assert _heuristic_classify("g2directory.com") == LinkType.DIRECTORY

    def test_resource_domain(self) -> None:
        assert _heuristic_classify("besttools.io") == LinkType.RESOURCE_PAGE

    def test_org_domain(self) -> None:
        assert _heuristic_classify("industryassociation.org") == LinkType.INDUSTRY_CITATION

    def test_unknown_returns_unknown(self) -> None:
        assert _heuristic_classify("randomdomain123.com") == LinkType.UNKNOWN


class TestDefaultDifficulty:
    def test_broken_link_is_easiest(self) -> None:
        assert _default_difficulty(LinkType.BROKEN_LINK, dr=30) <= 3

    def test_editorial_high_dr_is_hardest(self) -> None:
        assert _default_difficulty(LinkType.EDITORIAL, dr=80) >= 9

    def test_directory_low_dr_is_easy(self) -> None:
        assert _default_difficulty(LinkType.DIRECTORY, dr=20) <= 4


class TestCompetitorModel:
    def test_competitor_creation(self) -> None:
        comp = Competitor(
            domain="example.com",
            organic_traffic=50_000,
            domain_rating=65,
        )
        assert comp.domain == "example.com"
        assert comp.why_they_rank is None

    def test_link_gap_opportunity_defaults(self) -> None:
        opp = LinkGapOpportunity(
            domain="targetsite.com",
            domain_rating=55,
            linking_to_competitors=["comp1.com", "comp2.com"],
        )
        assert opp.competitor_count == 0  # set separately
        assert opp.priority == Priority.MEDIUM
