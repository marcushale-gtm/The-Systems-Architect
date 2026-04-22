"""
Google Search Console client.

Pulls page + query performance from the Search Analytics API. Used by the
monthly system to surface low-hanging-fruit keywords (positions 5-20) and to
compute month-over-month deltas for the report.

Auth: service account JSON whose email has been added as a Restricted user
to the GSC property. Path is read from `GSC_SERVICE_ACCOUNT_JSON`.
"""

from __future__ import annotations

import logging
import os
from datetime import date, timedelta
from typing import Any, Iterable

logger = logging.getLogger(__name__)


def _service():
    """Lazy import so test/CI environments without google libs don't crash."""
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    creds_path = os.getenv("GSC_SERVICE_ACCOUNT_JSON")
    if not creds_path:
        raise RuntimeError("GSC_SERVICE_ACCOUNT_JSON env var not set")
    creds = service_account.Credentials.from_service_account_file(
        creds_path,
        scopes=["https://www.googleapis.com/auth/webmasters.readonly"],
    )
    return build("searchconsole", "v1", credentials=creds, cache_discovery=False)


class GSCClient:
    def __init__(self, site_url: str | None = None) -> None:
        self.site_url = site_url or os.getenv("GSC_SITE_URL", "")
        if not self.site_url:
            raise RuntimeError("GSC_SITE_URL not set")
        self._svc = None

    @property
    def svc(self):
        if self._svc is None:
            self._svc = _service()
        return self._svc

    def query(
        self,
        start: date,
        end: date,
        dimensions: Iterable[str] = ("page", "query"),
        row_limit: int = 25000,
    ) -> list[dict[str, Any]]:
        """Run a Search Analytics query and return flattened rows."""
        body = {
            "startDate": start.isoformat(),
            "endDate": end.isoformat(),
            "dimensions": list(dimensions),
            "rowLimit": row_limit,
            "dataState": "final",
        }
        resp = self.svc.searchanalytics().query(siteUrl=self.site_url, body=body).execute()
        rows = resp.get("rows", [])
        out: list[dict[str, Any]] = []
        for r in rows:
            keys = r.get("keys", [])
            row = {dim: keys[i] for i, dim in enumerate(dimensions)}
            row["clicks"] = int(r.get("clicks", 0))
            row["impressions"] = int(r.get("impressions", 0))
            row["ctr"] = float(r.get("ctr", 0.0))
            row["position"] = float(r.get("position", 0.0))
            out.append(row)
        return out

    # ---------- Convenience windows used by monthly orchestrator ---------- #

    def last_28_days(self, dimensions: Iterable[str] = ("page", "query")) -> list[dict[str, Any]]:
        end = date.today() - timedelta(days=3)  # GSC has ~3-day latency
        start = end - timedelta(days=27)
        return self.query(start, end, dimensions=dimensions)

    def previous_28_days(self, dimensions: Iterable[str] = ("page", "query")) -> list[dict[str, Any]]:
        end = date.today() - timedelta(days=31)
        start = end - timedelta(days=27)
        return self.query(start, end, dimensions=dimensions)

    def page_totals(self, start: date, end: date) -> dict[str, dict[str, float]]:
        rows = self.query(start, end, dimensions=("page",))
        return {r["page"]: {"clicks": r["clicks"], "impressions": r["impressions"]} for r in rows}
