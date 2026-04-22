"""
Notion CRM client — manages the OUTREACH database.

Schema (must match these property names in the Notion DB):
  Prospect       — title
  Site           — url
  Email          — email
  Status         — select (To Contact / Contacted / Replied / Negotiating / Paid / Published)
  Offer          — rich_text
  Follow-up Date — date
  Outcome        — rich_text
  Target Page    — url
  Link Type      — select (Guest Posts / Niche Edits / Digital PR / Testing)
  Expected Cost  — number

Auth: integration token in NOTION_TOKEN, database id in NOTION_DATABASE_ID.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Iterable

import httpx

from backlink_intelligence.models import OutreachCRMRow, NotionOutreachStatus

logger = logging.getLogger(__name__)

NOTION_API = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"


class NotionClient:
    def __init__(
        self,
        token: str | None = None,
        database_id: str | None = None,
    ) -> None:
        self.token = token or os.getenv("NOTION_TOKEN", "")
        self.database_id = database_id or os.getenv("NOTION_DATABASE_ID", "")
        if not self.token or not self.database_id:
            raise RuntimeError("NOTION_TOKEN and NOTION_DATABASE_ID required")
        self._http = httpx.Client(
            base_url=NOTION_API,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Notion-Version": NOTION_VERSION,
                "Content-Type": "application/json",
            },
            timeout=30,
        )

    def __enter__(self) -> "NotionClient":
        return self

    def __exit__(self, *_: Any) -> None:
        self._http.close()

    # --------------------------- create / upsert ------------------------ #

    def create_outreach(self, row: OutreachCRMRow) -> str:
        """Create a new prospect row. Returns the new page id."""
        properties: dict[str, Any] = {
            "Prospect": {"title": [{"text": {"content": row.prospect}}]},
            "Site": {"url": _full_url(row.site)},
            "Status": {"select": {"name": row.status.value}},
            "Offer": {"rich_text": [{"text": {"content": row.offer or ""}}]},
            "Link Type": {"select": {"name": row.link_type.value}},
            "Expected Cost": {"number": row.expected_cost},
        }
        if row.email:
            properties["Email"] = {"email": row.email}
        if row.follow_up_date:
            properties["Follow-up Date"] = {"date": {"start": row.follow_up_date}}
        if row.outcome:
            properties["Outcome"] = {"rich_text": [{"text": {"content": row.outcome}}]}
        if row.target_page:
            properties["Target Page"] = {"url": _full_url(row.target_page)}

        resp = self._http.post(
            "/pages",
            json={"parent": {"database_id": self.database_id}, "properties": properties},
        )
        resp.raise_for_status()
        return resp.json()["id"]

    def bulk_create(self, rows: Iterable[OutreachCRMRow]) -> list[str]:
        ids: list[str] = []
        for r in rows:
            try:
                ids.append(self.create_outreach(r))
            except httpx.HTTPError as exc:
                logger.error("Notion create failed for %s: %s", r.site, exc)
        return ids

    # --------------------------- queries -------------------------------- #

    def query_by_status(self, status: NotionOutreachStatus) -> list[dict[str, Any]]:
        resp = self._http.post(
            f"/databases/{self.database_id}/query",
            json={"filter": {"property": "Status", "select": {"equals": status.value}}},
        )
        resp.raise_for_status()
        return resp.json().get("results", [])

    def published_this_month(self, iso_month: str) -> list[dict[str, Any]]:
        """Pages whose Status was set to Published this month (best-effort by last_edited_time)."""
        all_pub = self.query_by_status(NotionOutreachStatus.PUBLISHED)
        return [p for p in all_pub if str(p.get("last_edited_time", "")).startswith(iso_month)]


def _full_url(maybe_url: str) -> str:
    if not maybe_url:
        return ""
    if maybe_url.startswith(("http://", "https://")):
        return maybe_url
    return f"https://{maybe_url}"
