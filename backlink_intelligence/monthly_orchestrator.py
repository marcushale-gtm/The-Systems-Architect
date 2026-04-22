"""
Monthly orchestrator — the 5-step loop wired end-to-end.

  Week 1 — `run_week1()`: GSC pull → score → Ahrefs validate → Claude Task A
                          → Sheets Tab 1.
  Week 2 — `run_week2()`: Claude Task B + C → Sheets Tab 2 → Notion CRM seed.
  Week 4 — `run_week4()`: MoM diff → Claude Task D → Sheets Tab 5 + Slack.

Designed to be called by the CLI in `monthly.py` or by GitHub Actions
(see .github/workflows/monthly-backlink.yml).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import httpx

from ahrefs_client import AhrefsClient
from claude_client import ClaudeClient
from config import OUTPUTS_DIR, get_config

from backlink_intelligence.budget_allocator import BudgetAllocator
from backlink_intelligence.models import (
    BacklinkAngle,
    BudgetCategory,
    GSCOpportunity,
    MonthlyMetricRow,
    MonthlyReport,
    NotionOutreachStatus,
    OutreachCRMRow,
    PageType,
    Priority,
    TargetPage,
)
from backlink_intelligence.opportunity_scorer import build_opportunities, group_by_page

logger = logging.getLogger(__name__)


def _load_prompt(name: str) -> str:
    return (Path(__file__).parent.parent / "prompts" / f"{name}.txt").read_text()


def _save_artifact(name: str, payload: Any) -> Path:
    OUTPUTS_DIR.mkdir(exist_ok=True)
    out = OUTPUTS_DIR / f"{name}.json"
    out.write_text(json.dumps(payload, indent=2, default=str))
    return out


def _post_slack(text: str) -> None:
    url = os.getenv("SLACK_WEBHOOK_URL")
    if not url:
        logger.info("SLACK_WEBHOOK_URL not set — skipping Slack post")
        return
    try:
        httpx.post(url, json={"text": text}, timeout=10).raise_for_status()
    except httpx.HTTPError as exc:
        logger.error("Slack post failed: %s", exc)


# ────────────────────────────────────────────────────────────────────────────
# Week 1 — Find opportunities (GSC) + validate (Ahrefs)
# ────────────────────────────────────────────────────────────────────────────


async def run_week1(write_to_sheet: bool = True) -> list[GSCOpportunity]:
    """Steps 1 + 2 of the monthly loop."""
    from gsc_client import GSCClient

    cfg = get_config()
    domain = cfg.target.domain

    logger.info("Week 1: pulling last 28 days from GSC for %s", domain)
    gsc = GSCClient()
    rows = gsc.last_28_days()
    logger.info("GSC returned %d page+query rows", len(rows))

    opps = build_opportunities(rows)
    logger.info("Scored %d opportunities (%d priority)",
                len(opps), sum(1 for o in opps if o.is_priority))

    # Step 2 — validate the top 50 with Ahrefs (volume / KD / trend).
    top_for_validation = opps[:50]
    if top_for_validation:
        async with AhrefsClient() as ahrefs:
            keywords = list({o.query for o in top_for_validation})[:50]
            try:
                kw_overview = await ahrefs.keywords_overview(keywords)
                kw_map: dict[str, dict[str, Any]] = {
                    k.get("keyword", ""): k for k in kw_overview.get("keywords", [])
                }
                for o in top_for_validation:
                    kw = kw_map.get(o.query)
                    if not kw:
                        continue
                    o.search_volume = kw.get("volume")
                    o.keyword_difficulty = kw.get("difficulty")
            except Exception as exc:
                logger.warning("Ahrefs keyword validation failed: %s", exc)

    # Step 3 — Claude Task A: surface top-10 link-building opportunities.
    claude = ClaudeClient()
    try:
        task_a_result = claude.analyze_json(
            prompt=_load_prompt("gsc_analysis"),
            context={
                "rows": [o.model_dump() for o in opps[:200]],
                "domain": domain,
                "niche": cfg.target.niche,
            },
        )
        _save_artifact("week1_task_a", task_a_result)
    except Exception as exc:
        logger.error("Claude Task A failed: %s", exc)

    _save_artifact("week1_opportunities", [o.model_dump() for o in opps])

    if write_to_sheet:
        from sheets_client import SheetsClient

        SheetsClient().write_gsc_opportunities(opps)
        _post_slack(
            f":mag: *Week 1 — GSC opportunities updated*\n"
            f"{len(opps)} keywords in LHF band, "
            f"{sum(1 for o in opps if o.is_priority)} priority. "
            f"Top page: `{opps[0].page if opps else '—'}`."
        )

    return opps


# ────────────────────────────────────────────────────────────────────────────
# Week 2 — Page prioritization + backlink angles + Notion seed
# ────────────────────────────────────────────────────────────────────────────


def _infer_page_type(url: str) -> PageType:
    u = url.lower().rstrip("/")
    cfg = get_config()
    domain = cfg.target.domain.lower()
    if u.endswith(domain) or u.endswith(domain + "/"):
        return PageType.HOMEPAGE
    if "/blog/" in u or "/articles/" in u or "/post/" in u:
        return PageType.BLOG
    if any(seg in u for seg in ("/services/", "/solutions/", "/product/")):
        return PageType.SERVICE
    return PageType.MONEY


async def run_week2(opportunities: list[GSCOpportunity] | None = None,
                    write_to_sheet: bool = True) -> dict[str, Any]:
    """Step 3 + Claude Task B & C + seed Notion CRM."""
    cfg = get_config()
    claude = ClaudeClient()

    if opportunities is None:
        path = OUTPUTS_DIR / "week1_opportunities.json"
        if not path.exists():
            raise RuntimeError("Run week1 first — week1_opportunities.json missing")
        opportunities = [GSCOpportunity(**r) for r in json.loads(path.read_text())]

    by_page = group_by_page(opportunities)

    # Build candidate target pages with current GSC traffic = sum of clicks.
    candidates: list[TargetPage] = []
    for page, rows in by_page.items():
        candidates.append(
            TargetPage(
                url=page,
                page_type=_infer_page_type(page),
                priority=Priority.MEDIUM,
                current_traffic=sum(r.clicks for r in rows),
                associated_queries=[r.query for r in rows[:5]],
            )
        )

    # Task B — page prioritization
    task_b = claude.analyze_json(
        prompt=_load_prompt("page_prioritization"),
        context={
            "candidates": [c.model_dump() for c in candidates],
            "domain": cfg.target.domain,
            "niche": cfg.target.niche,
        },
    )

    ranked: list[TargetPage] = []
    for p in task_b.get("pages", []):
        ranked.append(
            TargetPage(
                url=p.get("url", ""),
                page_type=PageType(p.get("page_type", "Service")),
                priority=Priority(p.get("priority", "medium").lower()),
                current_traffic=int(p.get("current_traffic", 0)),
                notes=p.get("notes"),
                revenue_impact_score=float(p.get("revenue_impact_score", 0.0)),
                receives_external_links=bool(p.get("receives_external_links", True)),
                associated_queries=p.get("associated_queries", []),
            )
        )
    high_pages = [p for p in ranked if p.priority == Priority.HIGH][:5]

    # Task C — angles for High pages
    task_c = claude.analyze_json(
        prompt=_load_prompt("backlink_angles"),
        context={
            "high_priority_pages": [p.model_dump() for p in high_pages],
            "domain": cfg.target.domain,
            "niche": cfg.target.niche,
        },
    )

    angles: list[BacklinkAngle] = []
    for page_url, items in (task_c.get("angles_by_page") or {}).items():
        for a in items:
            angles.append(
                BacklinkAngle(
                    page=page_url,
                    angle_type=a.get("angle_type", "outreach_hook"),
                    title_or_pitch=a.get("title_or_pitch", ""),
                    why_it_works=a.get("why_it_works", ""),
                    estimated_difficulty=a.get("estimated_difficulty", "medium"),
                )
            )

    # Seed Notion CRM with one row per angle, allocated against the budget.
    crm_rows = _angles_to_crm_rows(angles)

    _save_artifact("week2_target_pages", [p.model_dump() for p in ranked])
    _save_artifact("week2_angles", [a.model_dump() for a in angles])
    _save_artifact("week2_crm_seed", [c.model_dump() for c in crm_rows])

    if write_to_sheet:
        from sheets_client import SheetsClient

        sheets = SheetsClient()
        sheets.write_target_pages(ranked)
        sheets.write_budget(BudgetAllocator().lines())

        if os.getenv("NOTION_TOKEN") and os.getenv("NOTION_DATABASE_ID"):
            from notion_client import NotionClient

            with NotionClient() as notion:
                ids = notion.bulk_create(crm_rows)
            logger.info("Notion: created %d CRM rows", len(ids))

        _post_slack(
            f":dart: *Week 2 — strategy locked*\n"
            f"{len(high_pages)} High-priority pages, {len(angles)} angles. "
            f"{len(crm_rows)} prospects seeded in Notion CRM."
        )

    return {"pages": ranked, "angles": angles, "crm_rows": crm_rows}


def _angles_to_crm_rows(angles: list[BacklinkAngle]) -> list[OutreachCRMRow]:
    """Map each angle to a Notion CRM seed row + budget category guess."""
    type_to_cat = {
        "guest_post": (BudgetCategory.GUEST_POST, 100.0),
        "data_study": (BudgetCategory.DIGITAL_PR, 50.0),
        "outreach_hook": (BudgetCategory.NICHE_EDIT, 75.0),
    }
    out: list[OutreachCRMRow] = []
    for a in angles:
        cat, est = type_to_cat.get(a.angle_type, (BudgetCategory.TESTING, 25.0))
        out.append(
            OutreachCRMRow(
                prospect=a.title_or_pitch[:80],
                site="",  # populated by SEO manager during outreach
                offer=a.why_it_works,
                target_page=a.page,
                link_type=cat,
                expected_cost=est,
                status=NotionOutreachStatus.TO_CONTACT,
            )
        )
    return out


# ────────────────────────────────────────────────────────────────────────────
# Week 4 — Track + report
# ────────────────────────────────────────────────────────────────────────────


async def run_week4(write_to_sheet: bool = True) -> MonthlyReport:
    """Step 5 — MoM diff + Claude Task D + Slack."""
    cfg = get_config()
    domain = cfg.target.domain
    today = date.today()
    iso_month = today.strftime("%Y-%m")

    # Pull MoM Ahrefs metrics + GSC totals
    async with AhrefsClient() as ahrefs:
        end_this = today
        start_this = today.replace(day=1)
        end_last = start_this - timedelta(days=1)
        start_last = end_last.replace(day=1)

        try:
            rd_history = await ahrefs.refdomains_history(
                domain, start_last.isoformat(), end_this.isoformat()
            )
        except Exception as exc:
            logger.warning("refdomains_history failed: %s", exc)
            rd_history = {"refdomains_history": []}
        try:
            our_metrics = await ahrefs.metrics(domain)
        except Exception as exc:
            logger.warning("metrics failed: %s", exc)
            our_metrics = {}

    rd_now, rd_then = _split_history(rd_history, start_this)
    org_traffic_now = our_metrics.get("metrics", {}).get("org_traffic", 0)

    from gsc_client import GSCClient

    gsc = GSCClient()
    cur = gsc.last_28_days(dimensions=("page",))
    prev = gsc.previous_28_days(dimensions=("page",))
    cur_clicks = sum(r["clicks"] for r in cur)
    prev_clicks = sum(r["clicks"] for r in prev)

    # Read pipeline for links acquired + budget actuals
    from sheets_client import SheetsClient

    sheets = SheetsClient()
    try:
        pipeline_rows = sheets.read_pipeline()
    except Exception as exc:
        logger.warning("Reading pipeline tab failed: %s", exc)
        pipeline_rows = []

    links_live_this_month = sum(
        1
        for r in pipeline_rows
        if r.get("Status") == "Live" and str(r.get("Date", "")).startswith(iso_month)
    )

    # Compute ranking improvements: pages with click delta > 0 by ≥ 20%
    cur_by_page = {r["page"]: r["clicks"] for r in cur}
    prev_by_page = {r["page"]: r["clicks"] for r in prev}
    improvements = sum(
        1
        for p, c in cur_by_page.items()
        if prev_by_page.get(p, 0) > 0 and c >= prev_by_page[p] * 1.2
    )

    metrics = [
        MonthlyMetricRow(metric="Referring Domains", this_month=rd_now, last_month=rd_then),
        MonthlyMetricRow(metric="Organic Traffic (GSC clicks, 28d)",
                         this_month=cur_clicks, last_month=prev_clicks),
        MonthlyMetricRow(metric="Pages with ≥20% click lift",
                         this_month=improvements, last_month=0),
        MonthlyMetricRow(metric="Links Acquired (Live)",
                         this_month=links_live_this_month, last_month=0),
        MonthlyMetricRow(metric="Ahrefs Organic Traffic (est.)",
                         this_month=org_traffic_now, last_month=0),
    ]

    # Claude Task D — narrative
    claude = ClaudeClient()
    task_d = claude.analyze_json(
        prompt=_load_prompt("monthly_report"),
        context={
            "month": iso_month,
            "domain": domain,
            "metrics": [m.model_dump() | {"change_pct": m.change_pct} for m in metrics],
            "pipeline_rows": pipeline_rows,
        },
    )

    report = MonthlyReport(
        month=iso_month,
        target_domain=domain,
        metrics=metrics,
        narrative=task_d.get("narrative_markdown", ""),
        winners=task_d.get("winners", []),
        losers=task_d.get("losers", []),
        next_month_focus=task_d.get("next_month_focus", []),
        budget_lines=BudgetAllocator().lines(),
        links_acquired=links_live_this_month,
    )
    _save_artifact(f"monthly_report_{iso_month}", report.model_dump())

    if write_to_sheet:
        sheets.write_monthly_report(metrics)
        slack_blob = (
            f":bar_chart: *Monthly SEO Report — {iso_month} — {domain}*\n"
            f"_{task_d.get('headline', '')}_\n\n" + report.narrative[:1800]
        )
        _post_slack(slack_blob)

    return report


def _split_history(history_payload: dict[str, Any], cutoff: date) -> tuple[int, int]:
    """Return (latest_in_this_month, latest_before_this_month) refdomain counts."""
    rows = history_payload.get("refdomains_history") or history_payload.get("history") or []
    this_count = 0
    last_count = 0
    for row in rows:
        d = row.get("date", "")
        try:
            row_date = date.fromisoformat(d[:10])
        except ValueError:
            continue
        count = int(row.get("refdomains", row.get("count", 0)))
        if row_date >= cutoff:
            this_count = count
        else:
            last_count = count
    return this_count, last_count
