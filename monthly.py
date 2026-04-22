"""
Monthly Backlink System — CLI.

Run one of the three weekly cron jobs, or all three sequentially:

    python monthly.py week1     # GSC pull + Claude Task A + Sheet Tab 1
    python monthly.py week2     # Tasks B + C, Sheet Tab 2, Notion seed
    python monthly.py week4     # MoM diff + Task D + Sheet Tab 5 + Slack
    python monthly.py init      # Bootstrap empty Sheet tabs

Env vars required (see .env.example):
    AHREFS_API_KEY, ANTHROPIC_API_KEY,
    GSC_SERVICE_ACCOUNT_JSON, GSC_SITE_URL,
    MASTER_SHEET_ID,
    NOTION_TOKEN, NOTION_DATABASE_ID,
    SLACK_WEBHOOK_URL  (optional)
"""

from __future__ import annotations

import asyncio
import logging
from typing import Annotated, Optional

import typer
from rich.console import Console

from config import load_config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)

app = typer.Typer(name="monthly-backlink", help="Lean monthly backlink system", add_completion=False)
console = Console()


def _bootstrap_config(domain: str | None, niche: str | None) -> None:
    load_config(domain=domain, niche=niche)


@app.command()
def init(
    sheet_id: Annotated[Optional[str], typer.Option(help="Override MASTER_SHEET_ID")] = None,
) -> None:
    """Create the 5 sheet tabs and write headers (idempotent)."""
    from sheets_client import SheetsClient

    sheets = SheetsClient(sheet_id=sheet_id)
    sheets.init_tabs()
    console.print("[green]✓[/green] Sheet tabs initialised.")


@app.command()
def week1(
    domain: Annotated[Optional[str], typer.Option("--domain", "-d")] = None,
    niche: Annotated[Optional[str], typer.Option("--niche", "-n")] = None,
    no_sheet: Annotated[bool, typer.Option(help="Skip Sheet write")] = False,
) -> None:
    """Step 1+2 — pull GSC, score, validate with Ahrefs, run Claude Task A."""
    _bootstrap_config(domain, niche)
    from backlink_intelligence.monthly_orchestrator import run_week1

    opps = asyncio.run(run_week1(write_to_sheet=not no_sheet))
    console.print(f"[green]✓[/green] {len(opps)} opportunities scored.")


@app.command()
def week2(
    domain: Annotated[Optional[str], typer.Option("--domain", "-d")] = None,
    niche: Annotated[Optional[str], typer.Option("--niche", "-n")] = None,
    no_sheet: Annotated[bool, typer.Option(help="Skip Sheet/Notion write")] = False,
) -> None:
    """Step 3 — Claude Task B (page priority) + Task C (angles) + Notion seed."""
    _bootstrap_config(domain, niche)
    from backlink_intelligence.monthly_orchestrator import run_week2

    result = asyncio.run(run_week2(write_to_sheet=not no_sheet))
    console.print(
        f"[green]✓[/green] {len(result['pages'])} target pages, "
        f"{len(result['angles'])} angles, {len(result['crm_rows'])} CRM rows."
    )


@app.command()
def week4(
    domain: Annotated[Optional[str], typer.Option("--domain", "-d")] = None,
    niche: Annotated[Optional[str], typer.Option("--niche", "-n")] = None,
    no_sheet: Annotated[bool, typer.Option(help="Skip Sheet/Slack write")] = False,
) -> None:
    """Step 5 — MoM diff, Claude Task D, Sheet Tab 5, Slack."""
    _bootstrap_config(domain, niche)
    from backlink_intelligence.monthly_orchestrator import run_week4

    report = asyncio.run(run_week4(write_to_sheet=not no_sheet))
    console.print(f"[green]✓[/green] Monthly report for {report.month} generated.")


@app.command()
def all_weeks(
    domain: Annotated[Optional[str], typer.Option("--domain", "-d")] = None,
    niche: Annotated[Optional[str], typer.Option("--niche", "-n")] = None,
) -> None:
    """Run weeks 1, 2, and 4 back-to-back (useful for first-time bootstrap)."""
    _bootstrap_config(domain, niche)
    from backlink_intelligence.monthly_orchestrator import run_week1, run_week2, run_week4

    asyncio.run(run_week1())
    asyncio.run(run_week2())
    asyncio.run(run_week4())


if __name__ == "__main__":
    app()
