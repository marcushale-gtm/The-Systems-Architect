"""
Module 1: Competitor Discovery

Identifies top SERP competitors for target keywords using:
1. Ahrefs SERP Overview for each keyword
2. Ahrefs Organic Competitors for the target domain
3. Claude AI to explain WHY they rank and their link-building strengths
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from ahrefs_client import AhrefsClient
from claude_client import ClaudeClient
from config import get_config
from .models import Competitor

logger = logging.getLogger(__name__)


class CompetitorDiscovery:
    """Discovers and ranks SERP competitors for target keywords."""

    def __init__(
        self,
        ahrefs: AhrefsClient,
        claude: ClaudeClient,
    ) -> None:
        self._ahrefs = ahrefs
        self._claude = claude
        self._cfg = get_config()

    async def discover(
        self,
        keywords: list[str] | None = None,
        country: str = "us",
    ) -> list[Competitor]:
        """
        Discover top competitors for the given keywords.

        Returns competitors sorted by relevance (common keywords + traffic share).
        """
        cfg = self._cfg
        keywords = keywords or cfg.target.target_keywords
        target_domain = cfg.target.domain

        logger.info("Discovering competitors for %d keywords...", len(keywords))

        # 1. Get SERP results for each keyword
        serp_domains: dict[str, set[str]] = {}  # keyword -> set of competitor domains
        keyword_data: dict[str, Any] = {}

        serp_tasks = [self._ahrefs.serp_overview(kw, country=country) for kw in keywords]
        serp_results = await asyncio.gather(*serp_tasks, return_exceptions=True)

        for kw, result in zip(keywords, serp_results):
            if isinstance(result, Exception):
                logger.warning("SERP fetch failed for '%s': %s", kw, result)
                continue
            positions = result.get("positions", [])
            domains = set()
            for pos in positions[:10]:
                domain = pos.get("domain_name", "")
                if domain and domain != target_domain and not _is_noise_domain(domain):
                    domains.add(domain)
            serp_domains[kw] = domains
            keyword_data[kw] = {
                "volume": result.get("volume", 0),
                "top_positions": [
                    {
                        "domain": p.get("domain_name"),
                        "position": p.get("position"),
                        "url": p.get("url"),
                        "traffic": p.get("traffic", 0),
                    }
                    for p in positions[:5]
                ],
            }

        # 2. Also pull organic competitors from Ahrefs Site Explorer
        try:
            organic_comps = await self._ahrefs.organic_competitors(
                target_domain, country=country, limit=15
            )
            for comp in organic_comps.get("competitors", []):
                d = comp.get("domain", "")
                if d and not _is_noise_domain(d):
                    # Add to all keyword sets to boost their score
                    for kw in keywords:
                        serp_domains.setdefault(kw, set()).add(d)
        except Exception as exc:
            logger.warning("Organic competitors fetch failed: %s", exc)

        # 3. Aggregate and score domains
        domain_scores: dict[str, dict[str, Any]] = {}
        for kw, domains in serp_domains.items():
            for domain in domains:
                if domain not in domain_scores:
                    domain_scores[domain] = {"keywords": [], "serp_count": 0}
                domain_scores[domain]["keywords"].append(kw)
                domain_scores[domain]["serp_count"] += 1

        # Sort by SERP presence
        ranked_domains = sorted(
            domain_scores.items(),
            key=lambda x: x[1]["serp_count"],
            reverse=True,
        )[: cfg.max_competitors]

        top_domains = [d for d, _ in ranked_domains]

        # 4. Fetch metrics for all top competitors in parallel
        metrics_data = await self._ahrefs.batch_metrics(top_domains)

        # 5. Build Competitor objects
        competitors: list[Competitor] = []
        for domain, score_data in ranked_domains:
            m = metrics_data.get(domain, {}).get("metrics", {})
            comp = Competitor(
                domain=domain,
                organic_traffic=m.get("org_traffic", 0),
                organic_keywords=m.get("org_keywords", 0),
                domain_rating=m.get("domain_rating", 0),
                referring_domains=m.get("refdomains", 0),
                common_keywords=score_data["serp_count"],
                traffic_share=round(score_data["serp_count"] / len(keywords) * 100, 1),
            )
            competitors.append(comp)

        # 6. Ask Claude to explain WHY each competitor ranks
        competitors = await self._enrich_with_ai_insights(competitors, keyword_data)

        logger.info("Discovered %d competitors", len(competitors))
        return competitors

    async def _enrich_with_ai_insights(
        self,
        competitors: list[Competitor],
        keyword_data: dict[str, Any],
    ) -> list[Competitor]:
        """Use Claude to explain competitor ranking factors and link strengths."""
        comp_data = [
            {
                "domain": c.domain,
                "dr": c.domain_rating,
                "referring_domains": c.referring_domains,
                "organic_traffic": c.organic_traffic,
                "organic_keywords": c.organic_keywords,
                "keyword_overlap": c.common_keywords,
            }
            for c in competitors
        ]

        prompt = """Analyze these competitor domains competing for our target keywords.
For each competitor, provide a 1-2 sentence explanation of WHY they rank well and
what their apparent link-building/content strengths are.

Focus on:
- Domain authority signals
- Content breadth vs depth
- Likely link acquisition strategy
- Niche authority indicators

Return JSON array with this schema:
[{"domain": "...", "why_they_rank": "..."}]"""

        try:
            insights = self._claude.analyze_json(
                prompt,
                context={
                    "competitors": comp_data,
                    "target_keywords": list(keyword_data.keys()),
                },
            )
            insight_map = {item["domain"]: item["why_they_rank"] for item in insights}
            for comp in competitors:
                comp.why_they_rank = insight_map.get(comp.domain, "")
        except Exception as exc:
            logger.warning("AI insight enrichment failed: %s", exc)

        return competitors


def _is_noise_domain(domain: str) -> bool:
    """Filter out non-competitor domains like Wikipedia, YouTube, etc."""
    noise = {
        "wikipedia.org", "youtube.com", "amazon.com", "reddit.com",
        "quora.com", "linkedin.com", "twitter.com", "facebook.com",
        "instagram.com", "tiktok.com", "pinterest.com", "medium.com",
        "forbes.com", "businessinsider.com", "techcrunch.com",
        "inc.com", "entrepreneur.com",
    }
    return any(domain.endswith(n) for n in noise)
