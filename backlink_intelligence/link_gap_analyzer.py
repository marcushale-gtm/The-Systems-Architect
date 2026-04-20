"""
Module 3: Link Gap Analyzer

Compares our domain's referring domain set against each competitor's and
identifies domains that link to competitors but NOT to us — these are our
highest-priority acquisition targets.

Scoring model:
  gap_score = (competitor_count * 3) + (dr_bucket * 2) + traffic_score
  - competitor_count: how many competitors the domain links to
  - dr_bucket: 3 = DR 70+, 2 = DR 50-69, 1 = DR 30-49, 0 = DR <30
  - traffic_score: 2 = traffic 10k+, 1 = traffic 1k-10k, 0 = traffic <1k
"""

from __future__ import annotations

import logging
from typing import Any

from ahrefs_client import AhrefsClient
from config import get_config
from .models import LinkGapOpportunity, Priority, ReferringDomain

logger = logging.getLogger(__name__)


class LinkGapAnalyzer:
    """Identifies domains that link to competitors but not to our domain."""

    def __init__(self, ahrefs: AhrefsClient) -> None:
        self._ahrefs = ahrefs
        self._cfg = get_config()

    async def analyze(
        self,
        competitor_profiles: dict[str, Any],
        our_referring_domains: list[ReferringDomain] | None = None,
        limit: int = 100,
    ) -> list[LinkGapOpportunity]:
        """
        Find link gap opportunities.

        Args:
            competitor_profiles: dict of domain -> BacklinkProfile
            our_referring_domains: pre-fetched list of our referring domains
            limit: max gap opportunities to return

        Returns:
            List of LinkGapOpportunity sorted by priority score (highest first).
        """
        target = self._cfg.target.domain

        # Fetch our referring domains if not provided
        if our_referring_domains is None:
            logger.info("Fetching our referring domains for %s...", target)
            try:
                result = await self._ahrefs.referring_domains(target, limit=500)
                our_referring_domains = [
                    ReferringDomain(
                        domain=rd.get("domain", ""),
                        domain_rating=rd.get("domain_rating_source", 0),
                    )
                    for rd in result.get("refdomains", [])
                ]
            except Exception as exc:
                logger.warning("Could not fetch our referring domains: %s", exc)
                our_referring_domains = []

        our_domains: set[str] = {rd.domain for rd in our_referring_domains}
        logger.info("We have %d referring domains", len(our_domains))

        # Build domain -> {competitor: True, dr: N, traffic: N} map
        domain_index: dict[str, dict[str, Any]] = {}

        for comp_domain, profile in competitor_profiles.items():
            for rd in profile.top_referring_domains:
                if not rd.domain or rd.domain == target:
                    continue
                if rd.domain not in domain_index:
                    domain_index[rd.domain] = {
                        "domain_rating": rd.domain_rating,
                        "organic_traffic": rd.organic_traffic,
                        "competitors": [],
                        "is_dofollow": rd.is_dofollow,
                        "top_linking_page": rd.top_linking_page,
                    }
                domain_index[rd.domain]["competitors"].append(comp_domain)
                # Update with best DR seen
                if rd.domain_rating > domain_index[rd.domain]["domain_rating"]:
                    domain_index[rd.domain]["domain_rating"] = rd.domain_rating

        # Filter to domains NOT linking to us
        gap_domains = {d: v for d, v in domain_index.items() if d not in our_domains}
        logger.info("Found %d potential link gap domains", len(gap_domains))

        # Score and classify each gap domain
        opportunities: list[LinkGapOpportunity] = []
        for domain, data in gap_domains.items():
            competitors_linked = list(set(data["competitors"]))
            score = _score_opportunity(
                competitor_count=len(competitors_linked),
                domain_rating=data["domain_rating"],
                organic_traffic=data["organic_traffic"],
            )
            priority = _score_to_priority(score)
            difficulty = _estimate_difficulty(data["domain_rating"], len(competitors_linked))

            opp = LinkGapOpportunity(
                domain=domain,
                domain_rating=data["domain_rating"],
                organic_traffic=data["organic_traffic"],
                linking_to_competitors=competitors_linked,
                competitor_count=len(competitors_linked),
                priority=priority,
                acquisition_difficulty=difficulty,
                estimated_traffic_impact=_estimate_traffic_impact(
                    data["domain_rating"], data["organic_traffic"]
                ),
                notes=_build_notes(competitors_linked, data["domain_rating"]),
            )
            opportunities.append(opp)

        # Sort by score descending
        opportunities.sort(
            key=lambda o: _score_opportunity(
                o.competitor_count, o.domain_rating, o.organic_traffic
            ),
            reverse=True,
        )

        return opportunities[:limit]

    def group_by_priority(
        self, opportunities: list[LinkGapOpportunity]
    ) -> dict[str, list[LinkGapOpportunity]]:
        """Group opportunities into High / Medium / Low buckets."""
        grouped: dict[str, list[LinkGapOpportunity]] = {
            "high": [],
            "medium": [],
            "low": [],
        }
        for opp in opportunities:
            grouped[opp.priority.value].append(opp)
        return grouped


def _score_opportunity(
    competitor_count: int, domain_rating: int, organic_traffic: int
) -> float:
    dr_score = (
        3 if domain_rating >= 70
        else 2 if domain_rating >= 50
        else 1 if domain_rating >= 30
        else 0
    )
    traffic_score = (
        2 if organic_traffic >= 10_000
        else 1 if organic_traffic >= 1_000
        else 0
    )
    return (competitor_count * 3) + (dr_score * 2) + traffic_score


def _score_to_priority(score: float) -> Priority:
    if score >= 9:
        return Priority.HIGH
    elif score >= 5:
        return Priority.MEDIUM
    return Priority.LOW


def _estimate_difficulty(dr: int, competitor_count: int) -> str:
    """Domains that link to many competitors are more link-friendly."""
    if competitor_count >= 3:
        return "easy"
    if dr >= 70:
        return "hard"
    if dr >= 50:
        return "medium"
    return "easy"


def _estimate_traffic_impact(dr: int, traffic: int) -> str:
    if dr >= 70 and traffic >= 10_000:
        return "high"
    if dr >= 50 or traffic >= 5_000:
        return "medium"
    return "low"


def _build_notes(competitors_linked: list[str], dr: int) -> str:
    if len(competitors_linked) >= 4:
        return f"Links to {len(competitors_linked)} of your competitors — very link-friendly domain"
    if dr >= 70:
        return "High DR domain; editorial placement likely requires strong content asset"
    if len(competitors_linked) >= 2:
        return f"Actively linking to {', '.join(competitors_linked[:2])} — warm outreach opportunity"
    return ""
