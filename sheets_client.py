"""
Google Sheets writer — populates and reads the 5-tab master control hub.

Tabs:
  1. GSC_OPPORTUNITIES
  2. TARGET_PAGES
  3. BACKLINK_PIPELINE
  4. BUDGET_TRACKER
  5. MONTHLY_REPORT

Auth: same service account as GSC. Sheet must be shared with the SA email
as Editor.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Iterable

from backlink_intelligence.models import (
    BudgetLine,
    GSCOpportunity,
    MonthlyMetricRow,
    PipelineRow,
    TargetPage,
)

logger = logging.getLogger(__name__)


SHEET_TABS = {
    "gsc": "GSC_OPPORTUNITIES",
    "pages": "TARGET_PAGES",
    "pipeline": "BACKLINK_PIPELINE",
    "budget": "BUDGET_TRACKER",
    "report": "MONTHLY_REPORT",
}

HEADERS: dict[str, list[str]] = {
    "gsc": ["Page", "Query", "Impressions", "Position", "CTR", "Opportunity Score", "Action"],
    "pages": ["Page URL", "Type", "Priority", "Current Traffic", "Notes"],
    "pipeline": ["Date", "Site", "Type", "DR", "Cost", "Target Page", "Status", "Live Link"],
    "budget": ["Category", "Budget", "Spent", "Remaining"],
    "report": ["Metric", "This Month", "Last Month", "Change %"],
}


def _service():
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    creds_path = os.getenv("GSC_SERVICE_ACCOUNT_JSON")  # same SA
    if not creds_path:
        raise RuntimeError("GSC_SERVICE_ACCOUNT_JSON env var not set")
    creds = service_account.Credentials.from_service_account_file(
        creds_path, scopes=["https://www.googleapis.com/auth/spreadsheets"]
    )
    return build("sheets", "v4", credentials=creds, cache_discovery=False)


class SheetsClient:
    def __init__(self, sheet_id: str | None = None) -> None:
        self.sheet_id = sheet_id or os.getenv("MASTER_SHEET_ID", "")
        if not self.sheet_id:
            raise RuntimeError("MASTER_SHEET_ID env var not set")
        self._svc = None

    @property
    def svc(self):
        if self._svc is None:
            self._svc = _service()
        return self._svc

    # ------------------------------ writes ------------------------------ #

    def _write(self, tab: str, rows: list[list[Any]]) -> None:
        sheet = self.svc.spreadsheets()
        sheet.values().clear(spreadsheetId=self.sheet_id, range=f"{tab}!A:Z").execute()
        sheet.values().update(
            spreadsheetId=self.sheet_id,
            range=f"{tab}!A1",
            valueInputOption="USER_ENTERED",
            body={"values": rows},
        ).execute()
        logger.info("Sheets: wrote %d rows to %s", len(rows) - 1, tab)

    def write_gsc_opportunities(self, opps: Iterable[GSCOpportunity]) -> None:
        rows: list[list[Any]] = [HEADERS["gsc"]]
        for o in opps:
            rows.append(
                [
                    o.page,
                    o.query,
                    o.impressions,
                    round(o.position, 2),
                    round(o.ctr, 4),
                    round(o.opportunity_score, 2),
                    o.action.value,
                ]
            )
        self._write(SHEET_TABS["gsc"], rows)

    def write_target_pages(self, pages: Iterable[TargetPage]) -> None:
        rows: list[list[Any]] = [HEADERS["pages"]]
        for p in pages:
            rows.append(
                [
                    p.url,
                    p.page_type.value,
                    p.priority.value,
                    p.current_traffic,
                    p.notes or "",
                ]
            )
        self._write(SHEET_TABS["pages"], rows)

    def write_pipeline(self, items: Iterable[PipelineRow]) -> None:
        rows: list[list[Any]] = [HEADERS["pipeline"]]
        for r in items:
            rows.append(
                [
                    r.date,
                    r.site,
                    r.link_type.value,
                    r.domain_rating,
                    r.cost,
                    r.target_page,
                    r.status.value,
                    r.live_link or "",
                ]
            )
        self._write(SHEET_TABS["pipeline"], rows)

    def write_budget(self, lines: Iterable[BudgetLine]) -> None:
        rows: list[list[Any]] = [HEADERS["budget"]]
        for b in lines:
            rows.append([b.category.value, b.budget, b.spent, b.remaining])
        self._write(SHEET_TABS["budget"], rows)

    def write_monthly_report(self, metrics: Iterable[MonthlyMetricRow]) -> None:
        rows: list[list[Any]] = [HEADERS["report"]]
        for m in metrics:
            rows.append([m.metric, m.this_month, m.last_month, m.change_pct])
        self._write(SHEET_TABS["report"], rows)

    # ------------------------------ reads ------------------------------- #

    def read_pipeline(self) -> list[dict[str, Any]]:
        sheet = self.svc.spreadsheets()
        resp = (
            sheet.values()
            .get(spreadsheetId=self.sheet_id, range=f"{SHEET_TABS['pipeline']}!A:H")
            .execute()
        )
        values = resp.get("values", [])
        if not values:
            return []
        headers = values[0]
        return [dict(zip(headers, row + [""] * (len(headers) - len(row)))) for row in values[1:]]

    # ------------------------------ bootstrap --------------------------- #

    def init_tabs(self) -> None:
        """Create any missing tabs and write headers — idempotent."""
        meta = self.svc.spreadsheets().get(spreadsheetId=self.sheet_id).execute()
        existing = {s["properties"]["title"] for s in meta.get("sheets", [])}
        requests = []
        for tab in SHEET_TABS.values():
            if tab not in existing:
                requests.append({"addSheet": {"properties": {"title": tab}}})
        if requests:
            self.svc.spreadsheets().batchUpdate(
                spreadsheetId=self.sheet_id, body={"requests": requests}
            ).execute()
        for key, tab in SHEET_TABS.items():
            self.svc.spreadsheets().values().update(
                spreadsheetId=self.sheet_id,
                range=f"{tab}!A1",
                valueInputOption="USER_ENTERED",
                body={"values": [HEADERS[key]]},
            ).execute()
