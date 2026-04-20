"""
Module 4: Opportunity Classifier

Takes raw link gap domains and classifies each as:
  - editorial        : organic mention/link within content
  - guest_post       : author placement opportunity
  - resource_page    : curated list or resource hub
  - digital_pr       : news / press mention
  - broken_link      : dead link they could replace with ours
  - industry_citation: directories, roundups, awards, citations
  - directory        : general web directory

Classification uses a two-pass approach:
  1. Heuristic signal matching (fast, low-cost)
  2. Claude AI classification for ambiguous cases (higher accuracy)
"""

from __future__ import annotations

import logging
import re
from typing import Any

from ahrefs_client import AhrefsClient
from claude_client import ClaudeClient
from config import get_config
from .models import ClassifiedOpportunity, LinkGapOpportunity, LinkType, Priority

logger = logging.getLogger(__name__)

# Domain-level signals
_SIGNALS: dict[LinkType, list[str]] = {
    LinkType.DIGITAL_PR: [
        "news", "press", "media", "journal", "times", "post", "herald",
        "report", "wire", "gazette", "chronicle", "magazine", "blog",
    ],
    LinkType.GUEST_POST: [
        "write-for-us", "contribute", "guest", "submission", "author",
        "contributors", "guest-post", "become-a-contributor",
    ],
    LinkType.RESOURCE_PAGE: [
        "resource", "tools", "directory", "list", "hub", "collection",
        "awesome", "best", "top", "recommended", "links",
    ],
    LinkType.INDUSTRY_CITATION: [
        "awards", "ranking", "index", "benchmark", "report", "survey",
        "association", "institute", "foundation", "council",
    ],
    LinkType.DIRECTORY: [
        "directory", "listing", "catalog", "marketplace", "review",
        "compare", "comparison", "capterra", "g2", "trustradius",
        "getapp", "softwareadvice",
    ],
}


class OpportunityClassifier:
    """Classifies link gap opportunities by link type and acquisition strategy."""

    def __init__(
        self,
        ahrefs: AhrefsClient,
        claude: ClaudeClient,
    ) -> None:
        self._ahrefs = ahrefs
        self._claude = claude
        self._cfg = get_config()

    async def classify(
        self,
        opportunities: list[LinkGapOpportunity],
        competitor_profiles: dict[str, Any],
        batch_size: int = 20,
    ) -> list[ClassifiedOpportunity]:
        """
        Classify each gap opportunity and enrich with acquisition details.

        Uses heuristics first, then Claude for batch disambiguation.
        """
        classified: list[ClassifiedOpportunity] = []
        needs_ai: list[LinkGapOpportunity] = []

        # Pass 1: Heuristic classification
        for opp in opportunities:
            link_type = _heuristic_classify(opp.domain)
            if link_type != LinkType.UNKNOWN:
                classified.append(
                    _build_classified(opp, link_type, competitor_profiles)
                )
            else:
                needs_ai.append(opp)

        logger.info(
            "Heuristic classified %d, sending %d to AI",
            len(classified),
            len(needs_ai),
        )

        # Pass 2: AI classification for ambiguous domains
        if needs_ai:
            ai_results = await self._ai_classify_batch(
                needs_ai, competitor_profiles, batch_size
            )
            classified.extend(ai_results)

        # Sort: HIGH priority first, then by DR desc
        classified.sort(
            key=lambda c: (
                0 if c.priority == Priority.HIGH else 1 if c.priority == Priority.MEDIUM else 2,
                -c.domain_rating,
            )
        )
        return classified

    async def _ai_classify_batch(
        self,
        opportunities: list[LinkGapOpportunity],
        competitor_profiles: dict[str, Any],
        batch_size: int,
    ) -> list[ClassifiedOpportunity]:
        results: list[ClassifiedOpportunity] = []

        for i in range(0, len(opportunities), batch_size):
            batch = opportunities[i : i + batch_size]
            batch_data = [
                {
                    "domain": opp.domain,
                    "domain_rating": opp.domain_rating,
                    "competitor_count": opp.competitor_count,
                    "linking_to_competitors": opp.linking_to_competitors,
                }
                for opp in batch
            ]

            prompt = """Classify each domain as a link building opportunity type.

Link types to use (pick the MOST specific fit):
- "editorial": organic editorial content mentions
- "guest_post": site that accepts external authors
- "resource_page": curated list/resource hub of tools or articles
- "digital_pr": news or media publication
- "broken_link": likely has outdated/dead links to replace
- "industry_citation": industry report, award, benchmark, or association
- "directory": software directory or review site

Also estimate:
- difficulty_score (1-10, 1 = easiest)
- outreach_angle: one specific outreach angle for this domain type

Return JSON array:
[{"domain": "...", "link_type": "...", "difficulty_score": N, "outreach_angle": "..."}]"""

            try:
                ai_results = self._claude.analyze_json(
                    prompt, context={"domains": batch_data}
                )
                ai_map = {r["domain"]: r for r in ai_results}

                for opp in batch:
                    ai = ai_map.get(opp.domain, {})
                    link_type_str = ai.get("link_type", "editorial")
                    try:
                        link_type = LinkType(link_type_str)
                    except ValueError:
                        link_type = LinkType.EDITORIAL

                    c = _build_classified(opp, link_type, competitor_profiles)
                    c.difficulty_score = ai.get("difficulty_score", 5)
                    c.outreach_angle = ai.get("outreach_angle", "")
                    results.append(c)
            except Exception as exc:
                logger.warning("AI classification batch failed: %s", exc)
                # Fallback: mark as editorial
                for opp in batch:
                    results.append(
                        _build_classified(opp, LinkType.EDITORIAL, competitor_profiles)
                    )

        return results


def _heuristic_classify(domain: str) -> LinkType:
    """Fast pattern-matching classification against known domain signals."""
    domain_lower = domain.lower()

    for link_type, signals in _SIGNALS.items():
        if any(signal in domain_lower for signal in signals):
            return link_type

    # TLD-based signals
    if domain_lower.endswith(".edu") or domain_lower.endswith(".gov"):
        return LinkType.EDITORIAL
    if domain_lower.endswith(".org"):
        return LinkType.INDUSTRY_CITATION

    return LinkType.UNKNOWN


def _build_classified(
    opp: LinkGapOpportunity,
    link_type: LinkType,
    competitor_profiles: dict[str, Any],
) -> ClassifiedOpportunity:
    """Build a ClassifiedOpportunity from a LinkGapOpportunity."""
    # Find which competitor this domain links to with the most authority
    primary_competitor = opp.linking_to_competitors[0] if opp.linking_to_competitors else ""
    competitor_page = _find_competitor_page(primary_competitor, competitor_profiles)

    return ClassifiedOpportunity(
        domain=opp.domain,
        domain_rating=opp.domain_rating,
        organic_traffic=opp.organic_traffic,
        link_type=link_type,
        priority=opp.priority,
        competitor_linked=primary_competitor,
        competitor_content_url=competitor_page,
        difficulty_score=_default_difficulty(link_type, opp.domain_rating),
        outreach_angle=_default_angle(link_type),
    )


def _find_competitor_page(
    competitor: str, competitor_profiles: dict[str, Any]
) -> str | None:
    """Return the top linked page URL for the given competitor."""
    profile = competitor_profiles.get(competitor)
    if not profile:
        return None
    pages = getattr(profile, "top_pages_by_backlinks", [])
    if pages:
        return pages[0].url
    return None


def _default_difficulty(link_type: LinkType, dr: int) -> int:
    base = {
        LinkType.BROKEN_LINK: 2,
        LinkType.RESOURCE_PAGE: 3,
        LinkType.DIRECTORY: 3,
        LinkType.INDUSTRY_CITATION: 4,
        LinkType.GUEST_POST: 5,
        LinkType.DIGITAL_PR: 7,
        LinkType.EDITORIAL: 8,
        LinkType.UNKNOWN: 5,
    }.get(link_type, 5)
    # DR penalty: high-DR sites are harder to get links from
    dr_penalty = 0 if dr < 50 else 1 if dr < 70 else 2
    return min(10, base + dr_penalty)


def _default_angle(link_type: LinkType) -> str:
    angles = {
        LinkType.BROKEN_LINK: "Identify their broken outbound links and offer our resource as a replacement",
        LinkType.RESOURCE_PAGE: "Pitch our tool/guide as a valuable addition to their curated list",
        LinkType.DIRECTORY: "Submit a free listing or claim our profile on this review platform",
        LinkType.INDUSTRY_CITATION: "Provide original data or a quote for their next report/roundup",
        LinkType.GUEST_POST: "Pitch a unique, data-backed article their audience would find valuable",
        LinkType.DIGITAL_PR: "Offer an expert comment or exclusive data point for their next piece",
        LinkType.EDITORIAL: "Build a link-worthy asset and pitch it as a helpful resource for their readers",
        LinkType.UNKNOWN: "Research their site and find the best angle before outreach",
    }
    return angles.get(link_type, "")
