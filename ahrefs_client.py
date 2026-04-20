"""
Ahrefs API v3 client — thin async wrapper around the REST endpoints.

All monetary values from Ahrefs are in USD cents; this client returns them
as-is but exposes `cents_to_usd()` for display conversion.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional
from urllib.parse import quote

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from config import AhrefsConfig, get_config

logger = logging.getLogger(__name__)


def cents_to_usd(cents: int | None) -> float:
    """Convert Ahrefs monetary value (cents) to USD dollars."""
    if cents is None:
        return 0.0
    return round(cents / 100, 2)


class AhrefsClient:
    """Async Ahrefs API v3 client with automatic retry and rate-limit handling."""

    def __init__(self, config: AhrefsConfig | None = None) -> None:
        self._cfg = config or get_config().ahrefs
        self._client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> "AhrefsClient":
        self._client = httpx.AsyncClient(
            base_url=self._cfg.base_url,
            headers={
                "Authorization": f"Bearer {self._cfg.api_key}",
                "Accept": "application/json",
            },
            timeout=self._cfg.timeout,
        )
        return self

    async def __aexit__(self, *_: Any) -> None:
        if self._client:
            await self._client.aclose()

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    async def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        assert self._client, "Use async context manager"
        # Remove None values
        params = {k: v for k, v in params.items() if v is not None}
        resp = await self._client.get(path, params=params)
        if resp.status_code == 429:
            retry_after = int(resp.headers.get("Retry-After", 5))
            logger.warning("Rate limited — waiting %ds", retry_after)
            await asyncio.sleep(retry_after)
            resp = await self._client.get(path, params=params)
        resp.raise_for_status()
        return resp.json()

    # ------------------------------------------------------------------ #
    # Site Explorer endpoints
    # ------------------------------------------------------------------ #

    async def domain_rating(self, target: str) -> dict[str, Any]:
        """Get current Domain Rating for a target domain."""
        return await self._get(
            "/site-explorer/domain-rating",
            {"target": target, "output": "json"},
        )

    async def domain_rating_history(
        self, target: str, date_from: str, date_to: str
    ) -> dict[str, Any]:
        return await self._get(
            "/site-explorer/domain-rating-history",
            {
                "target": target,
                "date_from": date_from,
                "date_to": date_to,
                "output": "json",
            },
        )

    async def backlink_stats(self, target: str, mode: str = "domain") -> dict[str, Any]:
        """Summary backlink stats: live/all counts, DR, UR, etc."""
        return await self._get(
            "/site-explorer/backlinks-stats",
            {"target": target, "mode": mode, "output": "json"},
        )

    async def referring_domains(
        self,
        target: str,
        mode: str = "domain",
        limit: int = 100,
        order_by: str = "domain_rating_source:desc",
    ) -> dict[str, Any]:
        """Return referring domains sorted by DR desc by default."""
        return await self._get(
            "/site-explorer/referring-domains",
            {
                "target": target,
                "mode": mode,
                "limit": limit,
                "order_by": order_by,
                "output": "json",
            },
        )

    async def all_backlinks(
        self,
        target: str,
        mode: str = "domain",
        limit: int = 100,
        order_by: str = "domain_rating_source:desc",
    ) -> dict[str, Any]:
        return await self._get(
            "/site-explorer/all-backlinks",
            {
                "target": target,
                "mode": mode,
                "limit": limit,
                "order_by": order_by,
                "output": "json",
            },
        )

    async def top_pages(
        self,
        target: str,
        mode: str = "domain",
        country: str = "us",
        limit: int = 50,
    ) -> dict[str, Any]:
        """Pages with the most organic traffic."""
        return await self._get(
            "/site-explorer/top-pages",
            {
                "target": target,
                "mode": mode,
                "country": country,
                "limit": limit,
                "output": "json",
            },
        )

    async def pages_by_backlinks(
        self,
        target: str,
        mode: str = "domain",
        limit: int = 50,
    ) -> dict[str, Any]:
        """Pages ordered by number of referring domains."""
        return await self._get(
            "/site-explorer/pages-by-backlinks",
            {"target": target, "mode": mode, "limit": limit, "output": "json"},
        )

    async def anchors(
        self, target: str, mode: str = "domain", limit: int = 50
    ) -> dict[str, Any]:
        """Anchor text distribution."""
        return await self._get(
            "/site-explorer/anchors",
            {"target": target, "mode": mode, "limit": limit, "output": "json"},
        )

    async def organic_competitors(
        self, target: str, country: str = "us", limit: int = 10
    ) -> dict[str, Any]:
        """Organic search competitors."""
        return await self._get(
            "/site-explorer/organic-competitors",
            {
                "target": target,
                "country": country,
                "limit": limit,
                "output": "json",
            },
        )

    async def organic_keywords(
        self,
        target: str,
        country: str = "us",
        limit: int = 100,
        order_by: str = "traffic:desc",
    ) -> dict[str, Any]:
        return await self._get(
            "/site-explorer/organic-keywords",
            {
                "target": target,
                "country": country,
                "limit": limit,
                "order_by": order_by,
                "output": "json",
            },
        )

    async def metrics(self, target: str, mode: str = "domain") -> dict[str, Any]:
        """Overview metrics: DR, UR, backlinks, org traffic, org keywords."""
        return await self._get(
            "/site-explorer/metrics",
            {"target": target, "mode": mode, "output": "json"},
        )

    async def broken_backlinks(
        self, target: str, mode: str = "domain", limit: int = 50
    ) -> dict[str, Any]:
        return await self._get(
            "/site-explorer/broken-backlinks",
            {"target": target, "mode": mode, "limit": limit, "output": "json"},
        )

    async def linked_domains(
        self, target: str, mode: str = "domain", limit: int = 50
    ) -> dict[str, Any]:
        """External domains this target links to."""
        return await self._get(
            "/site-explorer/linked-domains",
            {"target": target, "mode": mode, "limit": limit, "output": "json"},
        )

    async def refdomains_history(
        self, target: str, date_from: str, date_to: str
    ) -> dict[str, Any]:
        return await self._get(
            "/site-explorer/refdomains-history",
            {
                "target": target,
                "date_from": date_from,
                "date_to": date_to,
                "output": "json",
            },
        )

    # ------------------------------------------------------------------ #
    # Keywords Explorer endpoints
    # ------------------------------------------------------------------ #

    async def keywords_overview(
        self, keywords: list[str], country: str = "us"
    ) -> dict[str, Any]:
        return await self._get(
            "/keywords-explorer/overview",
            {
                "keywords": ",".join(keywords),
                "country": country,
                "output": "json",
            },
        )

    async def keywords_matching_terms(
        self,
        keywords: list[str],
        country: str = "us",
        limit: int = 100,
    ) -> dict[str, Any]:
        return await self._get(
            "/keywords-explorer/matching-terms",
            {
                "keywords": ",".join(keywords),
                "country": country,
                "limit": limit,
                "output": "json",
            },
        )

    async def keywords_related_terms(
        self, keywords: list[str], country: str = "us", limit: int = 50
    ) -> dict[str, Any]:
        return await self._get(
            "/keywords-explorer/related-terms",
            {
                "keywords": ",".join(keywords),
                "country": country,
                "limit": limit,
                "output": "json",
            },
        )

    # ------------------------------------------------------------------ #
    # SERP Overview
    # ------------------------------------------------------------------ #

    async def serp_overview(
        self, keyword: str, country: str = "us"
    ) -> dict[str, Any]:
        """Full SERP overview for a keyword."""
        return await self._get(
            "/serp-overview",
            {"keyword": keyword, "country": country, "output": "json"},
        )

    # ------------------------------------------------------------------ #
    # Convenience helpers
    # ------------------------------------------------------------------ #

    async def batch_referring_domains(
        self, targets: list[str], limit: int = 100
    ) -> dict[str, dict[str, Any]]:
        """Fetch referring domains for multiple targets concurrently."""
        tasks = {t: self.referring_domains(t, limit=limit) for t in targets}
        results: dict[str, dict[str, Any]] = {}
        async with asyncio.TaskGroup() as tg:
            futures = {t: tg.create_task(coro) for t, coro in tasks.items()}
        for t, fut in futures.items():
            try:
                results[t] = fut.result()
            except Exception as exc:
                logger.error("Failed to fetch referring domains for %s: %s", t, exc)
                results[t] = {"refdomains": []}
        return results

    async def batch_metrics(
        self, targets: list[str]
    ) -> dict[str, dict[str, Any]]:
        """Fetch metrics for multiple domains concurrently."""
        results: dict[str, dict[str, Any]] = {}
        sem = asyncio.Semaphore(5)

        async def _fetch(t: str) -> None:
            async with sem:
                try:
                    results[t] = await self.metrics(t)
                except Exception as exc:
                    logger.error("metrics failed for %s: %s", t, exc)
                    results[t] = {}

        await asyncio.gather(*[_fetch(t) for t in targets])
        return results
