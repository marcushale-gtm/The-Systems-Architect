"""
Backlink Intelligence System — Main Orchestrator

Runs the full 7-module pipeline end-to-end:
  1. Competitor Discovery
  2. Backlink Extraction
  3. Link Gap Analysis
  4. Opportunity Classification
  5. Outreach Generation
  6. Content Recommendations
  7. Acquisition Planning

Usage:
  python main.py --domain yoursite.com --niche "B2B SaaS" \
      --keywords "project management software" "team collaboration" \
      --output both

Or via the CLI:
  python main.py --help
"""

from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path
from typing import Annotated, Optional

import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, TimeElapsedColumn

from ahrefs_client import AhrefsClient
from claude_client import ClaudeClient
from config import load_config, get_config
from backlink_intelligence.competitor_discovery import CompetitorDiscovery
from backlink_intelligence.backlink_extractor import BacklinkExtractor
from backlink_intelligence.link_gap_analyzer import LinkGapAnalyzer
from backlink_intelligence.opportunity_classifier import OpportunityClassifier
from backlink_intelligence.outreach_engine import OutreachEngine
from backlink_intelligence.content_recommender import ContentRecommender
from backlink_intelligence.acquisition_planner import AcquisitionPlanner
from backlink_intelligence.reporter import Reporter

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

app = typer.Typer(
    name="backlink-intelligence",
    help="Competitor backlink intelligence & link acquisition system",
    add_completion=False,
)
console = Console()


@app.command()
def run(
    domain: Annotated[
        str,
        typer.Option("--domain", "-d", help="Your domain (no protocol, e.g. yoursite.com)"),
    ] = "YOUR_DOMAIN.com",
    niche: Annotated[
        str,
        typer.Option("--niche", "-n", help="Your industry/niche"),
    ] = "B2B SaaS",
    keywords: Annotated[
        Optional[list[str]],
        typer.Option("--keywords", "-k", help="Target keywords (can repeat flag)"),
    ] = None,
    country: Annotated[
        str,
        typer.Option("--country", help="Target country code"),
    ] = "us",
    max_competitors: Annotated[
        int,
        typer.Option("--max-competitors", help="Max competitors to analyze"),
    ] = 8,
    max_gap_domains: Annotated[
        int,
        typer.Option("--max-gap-domains", help="Max link gap domains to surface"),
    ] = 100,
    outreach_count: Annotated[
        int,
        typer.Option("--outreach-count", help="Number of outreach templates to generate"),
    ] = 30,
    output: Annotated[
        str,
        typer.Option("--output", help="Output format: rich | json | markdown | both"),
    ] = "both",
    skip_outreach: Annotated[
        bool,
        typer.Option("--skip-outreach", help="Skip outreach template generation (faster)"),
    ] = False,
) -> None:
    """Run the full backlink intelligence pipeline."""
    if keywords is None:
        keywords = ["project management software", "team collaboration tool"]

    cfg = load_config(domain=domain, niche=niche, keywords=keywords)
    cfg.max_competitors = max_competitors

    console.print(
        f"\n[bold green]Backlink Intelligence System[/bold green]  "
        f"[dim]Target: {domain} | {len(keywords)} keywords | {country.upper()}[/dim]\n"
    )

    asyncio.run(
        _run_pipeline(
            domain=domain,
            country=country,
            max_gap_domains=max_gap_domains,
            outreach_count=outreach_count,
            output=output,
            skip_outreach=skip_outreach,
        )
    )


async def _run_pipeline(
    domain: str,
    country: str,
    max_gap_domains: int,
    outreach_count: int,
    output: str,
    skip_outreach: bool,
) -> None:
    cfg = get_config()
    reporter = Reporter()

    async with AhrefsClient() as ahrefs:
        claude = ClaudeClient()

        # Initialise all modules
        discovery = CompetitorDiscovery(ahrefs, claude)
        extractor = BacklinkExtractor(ahrefs)
        gap_analyzer = LinkGapAnalyzer(ahrefs)
        classifier = OpportunityClassifier(ahrefs, claude)
        outreach_engine = OutreachEngine(claude)
        content_recommender = ContentRecommender(claude)
        planner = AcquisitionPlanner(claude)

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            TimeElapsedColumn(),
            console=console,
        ) as progress:

            # ── Step 1: Competitor Discovery ────────────────────────────
            task = progress.add_task("Discovering competitors...", total=None)
            competitors = await discovery.discover(
                keywords=cfg.target.target_keywords, country=country
            )
            progress.update(task, completed=True, description=f"✓ Found {len(competitors)} competitors")

            # ── Step 2: Backlink Extraction ─────────────────────────────
            task = progress.add_task("Extracting backlink profiles...", total=None)
            profiles = await extractor.extract_all(competitors, limit=cfg.ahrefs_limit)
            progress.update(task, completed=True, description=f"✓ Extracted {len(profiles)} profiles")

            # ── Step 3: Link Gap Analysis ────────────────────────────────
            task = progress.add_task("Analyzing link gaps...", total=None)
            gap_opportunities = await gap_analyzer.analyze(
                competitor_profiles=profiles,
                limit=max_gap_domains,
            )
            gap_groups = gap_analyzer.group_by_priority(gap_opportunities)
            high_count = len(gap_groups.get("high", []))
            progress.update(
                task,
                completed=True,
                description=f"✓ Found {len(gap_opportunities)} link gaps ({high_count} high-priority)",
            )

            # ── Step 4: Opportunity Classification ──────────────────────
            task = progress.add_task("Classifying opportunities...", total=None)
            classified = await classifier.classify(gap_opportunities, profiles)
            progress.update(
                task,
                completed=True,
                description=f"✓ Classified {len(classified)} opportunities",
            )

            # ── Step 5: Outreach Generation ──────────────────────────────
            prospects = []
            if not skip_outreach:
                task = progress.add_task(
                    f"Generating {outreach_count} outreach templates...", total=None
                )
                prospects = await outreach_engine.generate(classified, top_n=outreach_count)
                progress.update(
                    task,
                    completed=True,
                    description=f"✓ Generated {len(prospects)} outreach templates",
                )

            # ── Step 6: Content Recommendations ─────────────────────────
            task = progress.add_task("Building content recommendations...", total=None)
            content_recs = await content_recommender.recommend(profiles, competitors)
            progress.update(
                task,
                completed=True,
                description=f"✓ Generated {len(content_recs)} content recommendations",
            )

            # ── Step 7: Acquisition Planning ─────────────────────────────
            task = progress.add_task("Building 30-day acquisition plan...", total=None)
            # Get our current DR
            our_dr = 0
            try:
                our_metrics = await ahrefs.metrics(domain)
                our_dr = our_metrics.get("metrics", {}).get("domain_rating", 0)
            except Exception:
                pass

            plan = await planner.build_plan(
                opportunities=classified,
                outreach_prospects=prospects,
                content_recommendations=content_recs,
                current_dr=our_dr,
                gap_summary=gap_groups,
            )
            progress.update(task, completed=True, description="✓ 30-day plan built")

    # ── Render Output ────────────────────────────────────────────────────
    console.print("\n")

    if output in ("rich", "both"):
        reporter.render_competitors(competitors)
        reporter.render_backlink_profiles(profiles)
        reporter.render_link_gaps(gap_groups)
        reporter.render_classified_opportunities(classified)
        if not skip_outreach:
            reporter.render_outreach_templates(prospects)
        reporter.render_content_recommendations(content_recs)
        reporter.render_acquisition_plan(plan)

    # Build export data dict
    export_data = {
        "target_domain": domain,
        "country": country,
        "target_keywords": cfg.target.target_keywords,
        "competitors": [c.model_dump() for c in competitors],
        "backlink_profiles": {d: p.model_dump() for d, p in profiles.items()},
        "gap_groups": {k: [o.model_dump() for o in v] for k, v in gap_groups.items()},
        "classified_opportunities": [o.model_dump() for o in classified],
        "outreach_prospects": [p.model_dump() for p in prospects],
        "content_recommendations": [r.model_dump() for r in content_recs],
        "acquisition_plan": plan.model_dump(),
        "claude_cache_stats": claude.cache_stats(),
    }

    if output in ("json", "both"):
        reporter.export_json(export_data)

    if output in ("markdown", "both"):
        reporter.export_markdown(export_data)

    # Final summary
    console.print(
        f"\n[bold green]✓ Analysis complete![/bold green]  "
        f"[dim]{len(gap_opportunities)} link gaps | "
        f"{len(classified)} classified | "
        f"{len(prospects)} outreach templates | "
        f"Claude cache hits: {claude.cache_stats()['cache_hits']}/{claude.cache_stats()['total_calls']}[/dim]\n"
    )


@app.command()
def quick_gaps(
    domain: Annotated[str, typer.Argument(help="Your domain")],
    competitor: Annotated[
        list[str],
        typer.Option("--competitor", "-c", help="Competitor domain (repeat for multiple)"),
    ],
    limit: int = 50,
) -> None:
    """Quick mode: just run link gap analysis for manually specified competitors."""
    from backlink_intelligence.models import Competitor

    async def _run() -> None:
        cfg = load_config(domain=domain)

        async with AhrefsClient() as ahrefs:
            extractor = BacklinkExtractor(ahrefs)
            gap_analyzer = LinkGapAnalyzer(ahrefs)
            reporter = Reporter()

            comps = [Competitor(domain=c) for c in competitor]

            console.print(f"Extracting profiles for {len(comps)} competitors...")
            profiles = await extractor.extract_all(comps, limit=cfg.ahrefs_limit)

            console.print("Analyzing link gaps...")
            gaps = await gap_analyzer.analyze(profiles, limit=limit)
            groups = gap_analyzer.group_by_priority(gaps)

            reporter.render_link_gaps(groups)

    asyncio.run(_run())


if __name__ == "__main__":
    app()
