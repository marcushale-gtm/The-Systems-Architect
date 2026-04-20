"""
Module 6: Content Gap Recommendations

Analyzes competitor backlink profiles to identify:
1. Which content FORMATS attract the most links (data studies, tools, guides, etc.)
2. Which TOPICS are under-served by our domain
3. Specific content pieces we should create to win backlinks

The recommendations are ordered by:
  - Estimated linking domains
  - Production effort vs. link return ratio
  - Keyword opportunity
"""

from __future__ import annotations

import logging
from collections import Counter
from typing import Any

from claude_client import ClaudeClient
from config import get_config
from .models import BacklinkProfile, ContentRecommendation, Competitor, Priority

logger = logging.getLogger(__name__)

# Heuristic URL pattern → content type mapping
_URL_PATTERNS: dict[str, str] = {
    "/blog/": "blog_post",
    "/guide/": "guide",
    "/guides/": "guide",
    "/tool/": "tool",
    "/tools/": "tool",
    "/calculator/": "tool",
    "/template/": "template",
    "/templates/": "template",
    "/report/": "data_study",
    "/research/": "data_study",
    "/study/": "data_study",
    "/survey/": "data_study",
    "/statistics/": "data_study",
    "/stats/": "data_study",
    "/comparison/": "comparison",
    "/compare/": "comparison",
    "/vs/": "comparison",
    "/alternatives/": "comparison",
    "/glossary/": "glossary",
    "/definition/": "glossary",
    "/checklist/": "template",
    "/infographic/": "infographic",
    "/podcast/": "podcast",
    "/case-study/": "case_study",
    "/case-studies/": "case_study",
}

_CONTENT_TYPE_LABELS = {
    "data_study": "Data Study / Original Research",
    "tool": "Free Tool / Calculator",
    "comparison": "Comparison / Alternatives Page",
    "guide": "Ultimate Guide / Pillar Page",
    "template": "Template / Checklist",
    "glossary": "Glossary / Definition Hub",
    "infographic": "Infographic / Visual Asset",
    "case_study": "Case Study",
    "blog_post": "Blog Post",
}


class ContentRecommender:
    """Recommends content to create for maximum link acquisition ROI."""

    def __init__(self, claude: ClaudeClient) -> None:
        self._claude = claude
        self._cfg = get_config()

    async def recommend(
        self,
        competitor_profiles: dict[str, BacklinkProfile],
        competitors: list[Competitor],
        target_keywords: list[str] | None = None,
    ) -> list[ContentRecommendation]:
        """
        Generate content recommendations based on competitor backlink analysis.
        """
        keywords = target_keywords or self._cfg.target.target_keywords

        # Step 1: Aggregate top-linked pages across all competitors
        content_signals = _extract_content_signals(competitor_profiles)

        # Step 2: Identify dominant content formats
        format_distribution = _analyze_format_distribution(content_signals)

        logger.info(
            "Content format distribution: %s",
            {k: v for k, v in format_distribution.most_common(5)},
        )

        # Step 3: Build competitor context for Claude
        competitor_context = _build_competitor_context(
            competitor_profiles, competitors
        )

        # Step 4: AI-powered content recommendations
        recommendations = await self._generate_recommendations(
            content_signals, format_distribution, competitor_context, keywords
        )

        return recommendations

    async def _generate_recommendations(
        self,
        content_signals: list[dict[str, Any]],
        format_distribution: Counter,
        competitor_context: str,
        keywords: list[str],
    ) -> list[ContentRecommendation]:
        """Use Claude to generate specific, link-worthy content recommendations."""

        top_linked = content_signals[:20]  # Top 20 competitor pages by linking domains
        top_formats = format_distribution.most_common(5)

        prompt = f"""Analyze this competitor backlink and content data to recommend 8-10 specific
content pieces our site should create to win backlinks in the {self._cfg.target.niche} space.

For each recommendation:
1. Be SPECIFIC — not "write a guide about X" but "The Definitive 2026 {self._cfg.target.niche} Stack Report: Survey of 500 Teams"
2. Explain exactly WHY it will attract links (the link magnet mechanism)
3. Reference COMPETITOR examples we could improve on
4. Honest effort estimate

Content types to consider:
- data_study: Original research/survey (highest link potential, high effort)
- tool: Free calculator or interactive tool (compounds over time, medium effort)
- comparison: [Our Tool] vs [Competitor] pages (transactional + links, low effort)
- guide: Comprehensive pillar page (reliable, medium effort)
- template: Downloadable template/checklist (wide appeal, low effort)
- glossary: Term definitions (accumulates long-tail links, low effort)
- infographic: Visual data (visual-first publications, medium effort)

Target keywords context: {', '.join(keywords)}

Return JSON array (8-10 items):
[{{
  "title": "Specific, compelling content title",
  "content_type": "one of: data_study|tool|comparison|guide|template|glossary|infographic",
  "target_keywords": ["kw1", "kw2"],
  "estimated_linking_domains": N,
  "link_magnet_reason": "Specific explanation of WHY this attracts links",
  "competitor_examples": ["https://example.com/their-page"],
  "production_effort": "low|medium|high",
  "priority": "high|medium|low"
}}]"""

        try:
            raw_recs = self._claude.analyze_json(
                prompt,
                context={
                    "top_linked_competitor_pages": top_linked,
                    "format_distribution": dict(top_formats),
                },
                cached_context=competitor_context,
            )

            recs: list[ContentRecommendation] = []
            for item in raw_recs:
                try:
                    priority_str = item.get("priority", "medium")
                    priority = Priority(priority_str)
                except ValueError:
                    priority = Priority.MEDIUM

                recs.append(
                    ContentRecommendation(
                        title=item.get("title", ""),
                        content_type=item.get("content_type", "guide"),
                        target_keywords=item.get("target_keywords", []),
                        estimated_linking_domains=item.get("estimated_linking_domains", 0),
                        link_magnet_reason=item.get("link_magnet_reason", ""),
                        competitor_examples=item.get("competitor_examples", []),
                        production_effort=item.get("production_effort", "medium"),
                        priority=priority,
                    )
                )
            return recs

        except Exception as exc:
            logger.warning("Content recommendation generation failed: %s", exc)
            return _fallback_recommendations(self._cfg.target.niche, keywords)


def _extract_content_signals(
    profiles: dict[str, BacklinkProfile]
) -> list[dict[str, Any]]:
    """Extract top-linked pages with content type signals from competitor profiles."""
    all_pages: list[dict[str, Any]] = []

    for domain, profile in profiles.items():
        for page in profile.top_pages_by_backlinks[:15]:
            content_type = _classify_url(page.url)
            all_pages.append(
                {
                    "url": page.url,
                    "domain": domain,
                    "referring_domains": page.referring_domains,
                    "backlinks": page.backlinks,
                    "content_type": content_type,
                    "title": page.title or "",
                }
            )

    # Sort by referring domains desc
    all_pages.sort(key=lambda p: p["referring_domains"], reverse=True)
    return all_pages


def _analyze_format_distribution(signals: list[dict[str, Any]]) -> Counter:
    """Count how many times each content type appears among top linked pages."""
    types = [s["content_type"] for s in signals]
    return Counter(types)


def _classify_url(url: str) -> str:
    """Map a URL to a content type using pattern matching."""
    url_lower = url.lower()
    for pattern, content_type in _URL_PATTERNS.items():
        if pattern in url_lower:
            return content_type
    return "blog_post"


def _build_competitor_context(
    profiles: dict[str, BacklinkProfile],
    competitors: list[Competitor],
) -> str:
    """Build a static context string about competitors for Claude caching."""
    lines = ["## Competitor Backlink Intelligence\n"]
    for comp in competitors[:5]:
        profile = profiles.get(comp.domain)
        if not profile:
            continue
        top_pages = [p.url for p in profile.top_pages_by_backlinks[:5]]
        lines.append(
            f"### {comp.domain}\n"
            f"- DR: {comp.domain_rating} | Referring Domains: {comp.referring_domains}\n"
            f"- Why they rank: {comp.why_they_rank or 'N/A'}\n"
            f"- Top linked pages: {', '.join(top_pages)}\n"
        )
    return "\n".join(lines)


def _fallback_recommendations(niche: str, keywords: list[str]) -> list[ContentRecommendation]:
    """Static fallback recommendations when AI call fails."""
    return [
        ContentRecommendation(
            title=f"The {niche} Benchmark Report 2026",
            content_type="data_study",
            target_keywords=keywords[:2],
            estimated_linking_domains=150,
            link_magnet_reason="Original data is the highest link-earning format; "
            "journalists, bloggers, and industry sites cite primary research heavily.",
            production_effort="high",
            priority=Priority.HIGH,
        ),
        ContentRecommendation(
            title=f"{niche} ROI Calculator",
            content_type="tool",
            target_keywords=[f"{niche} ROI", f"{niche} cost"],
            estimated_linking_domains=80,
            link_magnet_reason="Free interactive tools generate recurring links as people "
            "discover and share them through resource pages and blog posts.",
            production_effort="medium",
            priority=Priority.HIGH,
        ),
        ContentRecommendation(
            title=f"Best {niche} Tools: The Complete 2026 Comparison",
            content_type="comparison",
            target_keywords=[f"best {niche} tools", f"{niche} software comparison"],
            estimated_linking_domains=50,
            link_magnet_reason="Comparison pages earn editorial links from review sites, "
            "newsletters, and anyone recommending tools in the space.",
            production_effort="medium",
            priority=Priority.MEDIUM,
        ),
    ]
