"""
Module 2: Backlink Extraction

For each competitor, extracts:
- Full referring domain list with DR, traffic, and link signals
- Top linked pages (by backlinks and by traffic)
- Anchor text distribution
- Link type classification signals
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from ahrefs_client import AhrefsClient, cents_to_usd
from .models import (
    AnchorText,
    BacklinkProfile,
    Competitor,
    ReferringDomain,
    TopPage,
)

logger = logging.getLogger(__name__)

# Anchor text patterns that signal link type
_BRANDED_SIGNALS = {"brand", "company", "official", "website", "homepage"}
_GUEST_POST_SIGNALS = {"author", "contributor", "expert", "guest", "bio"}
_RESOURCE_SIGNALS = {"resource", "tool", "list", "guide", "best", "top"}
_BROKEN_SIGNALS = {"broken", "dead", "404", "removed", "deleted"}


class BacklinkExtractor:
    """Extracts and structures backlink profiles for multiple domains."""

    def __init__(self, ahrefs: AhrefsClient) -> None:
        self._ahrefs = ahrefs

    async def extract_all(
        self,
        competitors: list[Competitor],
        limit: int = 100,
    ) -> dict[str, BacklinkProfile]:
        """Extract backlink profiles for all competitors concurrently."""
        sem = asyncio.Semaphore(3)  # Max 3 concurrent domain extractions

        async def _extract_one(comp: Competitor) -> tuple[str, BacklinkProfile]:
            async with sem:
                profile = await self.extract(comp.domain, limit=limit)
                return comp.domain, profile

        tasks = [_extract_one(c) for c in competitors]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        profiles: dict[str, BacklinkProfile] = {}
        for result in results:
            if isinstance(result, Exception):
                logger.error("Extraction failed: %s", result)
                continue
            domain, profile = result
            profiles[domain] = profile

        return profiles

    async def extract(self, domain: str, limit: int = 100) -> BacklinkProfile:
        """Extract full backlink profile for a single domain."""
        logger.info("Extracting backlink profile for %s", domain)

        # Fire all API calls concurrently
        (
            stats_result,
            refdomains_result,
            pages_backlinks_result,
            pages_traffic_result,
            anchors_result,
        ) = await asyncio.gather(
            self._ahrefs.backlink_stats(domain),
            self._ahrefs.referring_domains(domain, limit=limit),
            self._ahrefs.pages_by_backlinks(domain, limit=30),
            self._ahrefs.top_pages(domain, limit=30),
            self._ahrefs.anchors(domain, limit=50),
            return_exceptions=True,
        )

        # Parse stats
        stats = _safe_get(stats_result, "stats", {})
        profile = BacklinkProfile(
            domain=domain,
            domain_rating=stats.get("domain_rating", 0),
            url_rating=stats.get("url_rating", 0),
            referring_domains=stats.get("refdomains_dofollow", 0)
            + stats.get("refdomains_nofollow", 0),
            backlinks_total=stats.get("backlinks", 0),
            dofollow_domains=stats.get("refdomains_dofollow", 0),
            organic_traffic=stats.get("org_traffic", 0),
            organic_keywords=stats.get("org_keywords", 0),
        )

        # Parse referring domains
        if not isinstance(refdomains_result, Exception):
            profile.top_referring_domains = _parse_referring_domains(
                refdomains_result.get("refdomains", [])
            )

        # Pages by backlinks
        if not isinstance(pages_backlinks_result, Exception):
            profile.top_pages_by_backlinks = _parse_top_pages(
                pages_backlinks_result.get("pages", [])
            )

        # Pages by traffic
        if not isinstance(pages_traffic_result, Exception):
            profile.top_pages_by_traffic = _parse_top_pages(
                pages_traffic_result.get("pages", [])
            )

        # Anchor text distribution
        if not isinstance(anchors_result, Exception):
            profile.anchor_distribution = _parse_anchors(
                anchors_result.get("anchors", [])
            )

        # Infer link type distribution from anchors + domain signals
        profile.link_type_distribution = _infer_link_type_distribution(
            profile.anchor_distribution,
            profile.top_referring_domains,
        )

        return profile


def _safe_get(result: Any, key: str, default: Any) -> Any:
    if isinstance(result, Exception):
        return default
    return result.get(key, default)


def _parse_referring_domains(raw: list[dict[str, Any]]) -> list[ReferringDomain]:
    domains = []
    for item in raw:
        domains.append(
            ReferringDomain(
                domain=item.get("domain", ""),
                domain_rating=item.get("domain_rating_source", 0),
                backlinks_count=item.get("backlinks", 0),
                organic_traffic=item.get("traffic", 0),
                first_seen=item.get("first_seen"),
                last_seen=item.get("last_seen"),
                is_dofollow=item.get("dofollow", True),
                top_linking_page=item.get("url_from"),
            )
        )
    return domains


def _parse_top_pages(raw: list[dict[str, Any]]) -> list[TopPage]:
    pages = []
    for item in raw:
        pages.append(
            TopPage(
                url=item.get("url", ""),
                title=item.get("title"),
                organic_traffic=item.get("traffic", 0),
                referring_domains=item.get("refdomains", 0),
                backlinks=item.get("backlinks", 0),
            )
        )
    return pages


def _parse_anchors(raw: list[dict[str, Any]]) -> list[AnchorText]:
    total = sum(item.get("backlinks", 0) for item in raw) or 1
    anchors = []
    for item in raw:
        count = item.get("backlinks", 0)
        anchors.append(
            AnchorText(
                text=item.get("anchor", ""),
                count=count,
                percentage=round(count / total * 100, 1),
            )
        )
    return anchors


def _infer_link_type_distribution(
    anchors: list[AnchorText],
    refdomains: list[ReferringDomain],
) -> dict[str, float]:
    """Heuristic breakdown of link types based on available signals."""
    # In production this would use page-level data; here we use anchor signals
    total_anchors = sum(a.count for a in anchors) or 1

    editorial = 0
    guest_post = 0
    resource = 0
    branded = 0

    for anchor in anchors:
        text = anchor.text.lower()
        w = anchor.count / total_anchors
        if any(s in text for s in _BRANDED_SIGNALS):
            branded += w
        elif any(s in text for s in _GUEST_POST_SIGNALS):
            guest_post += w
        elif any(s in text for s in _RESOURCE_SIGNALS):
            resource += w
        else:
            editorial += w

    remainder = max(0, 1.0 - editorial - guest_post - resource - branded)

    return {
        "editorial": round(editorial * 100, 1),
        "guest_post": round(guest_post * 100, 1),
        "resource_page": round(resource * 100, 1),
        "branded": round(branded * 100, 1),
        "other": round(remainder * 100, 1),
    }
