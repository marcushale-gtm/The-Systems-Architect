"""
Reporter: Rich terminal output + JSON/Markdown export.

Renders all system outputs using Rich tables, panels, and trees.
Also supports JSON and Markdown export for sharing with clients.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from rich import box
from rich.columns import Columns
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text
from rich.tree import Tree

from config import OUTPUTS_DIR, get_config
from .models import (
    AcquisitionPlan,
    BacklinkProfile,
    ClassifiedOpportunity,
    Competitor,
    ContentRecommendation,
    LinkGapOpportunity,
    LinkType,
    OutreachProspect,
    Priority,
)

logger = logging.getLogger(__name__)

console = Console()

# Colour scheme
_PRIORITY_COLORS = {
    Priority.HIGH: "bold green",
    Priority.MEDIUM: "yellow",
    Priority.LOW: "dim",
}

_LINK_TYPE_COLORS = {
    LinkType.EDITORIAL: "cyan",
    LinkType.GUEST_POST: "blue",
    LinkType.RESOURCE_PAGE: "magenta",
    LinkType.DIGITAL_PR: "bright_red",
    LinkType.BROKEN_LINK: "orange3",
    LinkType.INDUSTRY_CITATION: "bright_blue",
    LinkType.DIRECTORY: "white",
    LinkType.UNKNOWN: "dim",
}


class Reporter:
    """Renders backlink intelligence results in terminal or exports to file."""

    def __init__(self) -> None:
        self._cfg = get_config()
        self._run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        OUTPUTS_DIR.mkdir(exist_ok=True)

    # ------------------------------------------------------------------ #
    # Section 1 — Competitor Overview
    # ------------------------------------------------------------------ #

    def render_competitors(self, competitors: list[Competitor]) -> None:
        console.print(Rule("[bold]SECTION 1 — COMPETITOR OVERVIEW[/bold]", style="blue"))

        table = Table(
            title=f"Top Competitors for {self._cfg.target.domain}",
            box=box.ROUNDED,
            show_header=True,
            header_style="bold cyan",
        )
        table.add_column("#", style="dim", width=3)
        table.add_column("Domain", style="bold white", min_width=25)
        table.add_column("DR", justify="right", width=6)
        table.add_column("Ref Domains", justify="right", width=12)
        table.add_column("Org Traffic", justify="right", width=12)
        table.add_column("Keyword Overlap", justify="right", width=15)
        table.add_column("Why They Rank", min_width=40)

        for i, comp in enumerate(competitors, 1):
            table.add_row(
                str(i),
                comp.domain,
                str(comp.domain_rating),
                f"{comp.referring_domains:,}",
                f"{comp.organic_traffic:,}",
                f"{comp.common_keywords} kws ({comp.traffic_share}%)",
                comp.why_they_rank or "—",
            )

        console.print(table)
        console.print()

    # ------------------------------------------------------------------ #
    # Section 2 — Backlink Profiles
    # ------------------------------------------------------------------ #

    def render_backlink_profiles(
        self, profiles: dict[str, BacklinkProfile]
    ) -> None:
        console.print(Rule("[bold]SECTION 2 — BACKLINK PROFILES PER COMPETITOR[/bold]", style="blue"))

        for domain, profile in profiles.items():
            panel_content = self._build_profile_content(profile)
            console.print(
                Panel(
                    panel_content,
                    title=f"[bold]{domain}[/bold]",
                    border_style="cyan",
                    expand=False,
                )
            )
            console.print()

    def _build_profile_content(self, profile: BacklinkProfile) -> str:
        lines = [
            f"[bold]DR:[/bold] {profile.domain_rating}  "
            f"[bold]Referring Domains:[/bold] {profile.referring_domains:,}  "
            f"[bold]Backlinks:[/bold] {profile.backlinks_total:,}  "
            f"[bold]Organic Traffic:[/bold] {profile.organic_traffic:,}",
            "",
            "[bold underline]Top Linked Pages:[/bold underline]",
        ]
        for p in profile.top_pages_by_backlinks[:5]:
            lines.append(
                f"  • {p.url[:70]}... — {p.referring_domains:,} RDs, {p.backlinks:,} BLs"
            )

        lines.extend(["", "[bold underline]Top Anchor Texts:[/bold underline]"])
        for a in profile.anchor_distribution[:6]:
            lines.append(f"  • '{a.text}' — {a.count} links ({a.percentage}%)")

        if profile.link_type_distribution:
            lines.extend(["", "[bold underline]Link Type Distribution:[/bold underline]"])
            for lt, pct in sorted(
                profile.link_type_distribution.items(), key=lambda x: x[1], reverse=True
            ):
                if pct > 0:
                    bar = "█" * int(pct / 5)
                    lines.append(f"  {lt:<18} {bar} {pct:.0f}%")

        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Section 3 — Link Gap Opportunities
    # ------------------------------------------------------------------ #

    def render_link_gaps(
        self, grouped: dict[str, list[LinkGapOpportunity]], top_n: int = 30
    ) -> None:
        console.print(Rule("[bold]SECTION 3 — LINK GAP OPPORTUNITIES[/bold]", style="blue"))

        for priority_key in ["high", "medium", "low"]:
            opps = grouped.get(priority_key, [])
            if not opps:
                continue

            color = {"high": "green", "medium": "yellow", "low": "dim"}[priority_key]
            table = Table(
                title=f"[{color}]{priority_key.upper()} Priority Link Gaps[/{color}] — {len(opps)} domains",
                box=box.SIMPLE_HEAD,
                show_header=True,
                header_style="bold",
            )
            table.add_column("Domain", min_width=30)
            table.add_column("DR", justify="right", width=5)
            table.add_column("Traffic", justify="right", width=10)
            table.add_column("Comp Overlap", justify="right", width=12)
            table.add_column("Difficulty", width=10)
            table.add_column("Notes", min_width=35)

            for opp in opps[:top_n]:
                table.add_row(
                    opp.domain,
                    str(opp.domain_rating),
                    f"{opp.organic_traffic:,}",
                    str(opp.competitor_count),
                    opp.acquisition_difficulty,
                    opp.notes or "",
                )
            console.print(table)
            console.print()

    # ------------------------------------------------------------------ #
    # Section 4 — Classified Opportunities
    # ------------------------------------------------------------------ #

    def render_classified_opportunities(
        self, opportunities: list[ClassifiedOpportunity], top_n: int = 40
    ) -> None:
        console.print(
            Rule("[bold]SECTION 4 — HIGH-VALUE DOMAINS & OPPORTUNITY TYPES[/bold]", style="blue")
        )

        table = Table(
            box=box.ROUNDED,
            show_header=True,
            header_style="bold cyan",
            title="Top Classified Link Opportunities",
        )
        table.add_column("Domain", min_width=28)
        table.add_column("DR", justify="right", width=5)
        table.add_column("Type", width=18)
        table.add_column("Priority", width=10)
        table.add_column("Difficulty", justify="right", width=10)
        table.add_column("Competitor They Link To", min_width=25)
        table.add_column("Outreach Angle", min_width=40)

        for opp in opportunities[:top_n]:
            priority_style = _PRIORITY_COLORS.get(opp.priority, "")
            type_style = _LINK_TYPE_COLORS.get(opp.link_type, "")
            table.add_row(
                opp.domain,
                str(opp.domain_rating),
                Text(opp.link_type.value.replace("_", " ").title(), style=type_style),
                Text(opp.priority.value.upper(), style=priority_style),
                f"{opp.difficulty_score}/10",
                opp.competitor_linked or "—",
                (opp.outreach_angle or "")[:60],
            )

        console.print(table)
        console.print()

    # ------------------------------------------------------------------ #
    # Section 5 — Outreach Templates
    # ------------------------------------------------------------------ #

    def render_outreach_templates(
        self, prospects: list[OutreachProspect], top_n: int = 10
    ) -> None:
        console.print(Rule("[bold]SECTION 5 — OUTREACH TEMPLATES[/bold]", style="blue"))
        console.print(
            f"[dim]Showing top {top_n} of {len(prospects)} outreach prospects[/dim]\n"
        )

        for i, prospect in enumerate(prospects[:top_n], 1):
            type_color = _LINK_TYPE_COLORS.get(prospect.link_type, "white")
            priority_color = _PRIORITY_COLORS.get(prospect.priority, "white")

            header = (
                f"[{priority_color}]{prospect.priority.value.upper()}[/{priority_color}]  "
                f"[{type_color}]{prospect.link_type.value.replace('_', ' ').title()}[/{type_color}]  "
                f"DR {prospect.domain_rating}"
            )

            body = (
                f"[bold]Subject:[/bold] {prospect.subject_line}\n\n"
                f"[bold]Email:[/bold]\n{prospect.email_body}\n\n"
                f"[bold dim]Value Prop:[/bold dim] {prospect.value_proposition}\n\n"
                f"[bold dim]Follow-up 1 (Day 7):[/bold dim] {prospect.follow_up_sequence[0] if prospect.follow_up_sequence else ''}\n"
                f"[bold dim]Follow-up 2 (Day 14):[/bold dim] {prospect.follow_up_sequence[1] if len(prospect.follow_up_sequence) > 1 else ''}"
            )

            console.print(
                Panel(
                    body,
                    title=f"[bold]{i}. {prospect.domain}[/bold]  {header}",
                    border_style=type_color,
                    expand=False,
                )
            )
            console.print()

    # ------------------------------------------------------------------ #
    # Section 6 — Content Recommendations
    # ------------------------------------------------------------------ #

    def render_content_recommendations(
        self, recommendations: list[ContentRecommendation]
    ) -> None:
        console.print(
            Rule("[bold]SECTION 6 — CONTENT STRATEGY RECOMMENDATIONS[/bold]", style="blue")
        )

        table = Table(
            box=box.ROUNDED,
            show_header=True,
            header_style="bold magenta",
            title="Link-Worthy Content to Create",
        )
        table.add_column("#", width=3, style="dim")
        table.add_column("Content Title", min_width=40)
        table.add_column("Type", width=16)
        table.add_column("Est. RDs", justify="right", width=10)
        table.add_column("Effort", width=8)
        table.add_column("Priority", width=10)
        table.add_column("Why It Earns Links", min_width=45)

        for i, rec in enumerate(recommendations, 1):
            priority_style = _PRIORITY_COLORS.get(rec.priority, "")
            table.add_row(
                str(i),
                rec.title,
                rec.content_type.replace("_", " ").title(),
                f"~{rec.estimated_linking_domains}",
                rec.production_effort,
                Text(rec.priority.value.upper(), style=priority_style),
                rec.link_magnet_reason[:70],
            )

        console.print(table)
        console.print()

        # Keywords per recommendation
        for i, rec in enumerate(recommendations, 1):
            if rec.target_keywords:
                kws = ", ".join(rec.target_keywords[:5])
                console.print(f"  [dim]{i}. Target keywords: {kws}[/dim]")
        console.print()

    # ------------------------------------------------------------------ #
    # Section 7 — Acquisition Plan
    # ------------------------------------------------------------------ #

    def render_acquisition_plan(self, plan: AcquisitionPlan) -> None:
        console.print(Rule("[bold]SECTION 7 — 30-DAY LINK ACQUISITION PLAN[/bold]", style="blue"))

        # Executive summary
        console.print(
            Panel(
                plan.summary,
                title="[bold]Executive Summary[/bold]",
                border_style="green",
            )
        )
        console.print()

        # DR target banner
        dr_arrow = f"DR {plan.current_dr} → DR {plan.target_dr}"
        console.print(
            Panel(
                f"[bold]{dr_arrow}[/bold]   Target: [bold green]{plan.monthly_link_target} new referring domains/month[/bold green]",
                title="Growth Target",
                border_style="yellow",
                expand=False,
            )
        )
        console.print()

        # Weekly plans
        for week in plan.weekly_plans:
            tree = Tree(
                f"[bold cyan]Week {week.week}:[/bold cyan] {week.focus}  "
                f"[dim](link target: {week.link_velocity_target}/week)[/dim]"
            )
            for task in week.tasks:
                tree.add(f"[dim]□[/dim] {task}")
            if week.domains_to_outreach:
                domain_list = ", ".join(week.domains_to_outreach[:8])
                suffix = f" +{len(week.domains_to_outreach)-8} more" if len(week.domains_to_outreach) > 8 else ""
                tree.add(f"[yellow]▶ Priority domains:[/yellow] {domain_list}{suffix}")
            console.print(tree)
            console.print()

        # Quick wins
        if plan.quick_wins:
            console.print("[bold]⚡ Quick Wins (Week 1):[/bold]")
            for qw in plan.quick_wins[:10]:
                console.print(f"  • {qw}")
            console.print()

        # Long-term plays
        console.print("[bold]🎯 Long-Term Authority Plays:[/bold]")
        for play in plan.long_term_plays:
            console.print(f"  → {play}")
        console.print()

        # KPIs
        console.print("[bold]📊 KPI Tracking Framework:[/bold]")
        for section, items in plan.kpi_tracking.items():
            label = section.replace("_", " ").title()
            console.print(f"\n  [underline]{label}[/underline]")
            for item in items:
                console.print(f"    • {item}")
        console.print()

    # ------------------------------------------------------------------ #
    # Export
    # ------------------------------------------------------------------ #

    def export_json(self, data: dict[str, Any]) -> Path:
        """Export full results as JSON."""
        path = OUTPUTS_DIR / f"backlink_intelligence_{self._run_id}.json"
        with open(path, "w") as f:
            json.dump(data, f, indent=2, default=str)
        console.print(f"\n[green]✓ JSON export:[/green] {path}")
        return path

    def export_markdown(self, data: dict[str, Any]) -> Path:
        """Export results as a Markdown report."""
        path = OUTPUTS_DIR / f"backlink_intelligence_{self._run_id}.md"
        md = _build_markdown_report(data, self._cfg.target.domain, self._run_id)
        path.write_text(md)
        console.print(f"[green]✓ Markdown report:[/green] {path}")
        return path


def _build_markdown_report(
    data: dict[str, Any], domain: str, run_id: str
) -> str:
    """Convert analysis data dict into a Markdown report."""
    lines = [
        f"# Backlink Intelligence Report — {domain}",
        f"_Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}_",
        "",
        "---",
        "",
    ]

    # Competitors
    competitors = data.get("competitors", [])
    if competitors:
        lines += ["## 1. Competitor Overview", ""]
        lines += [
            "| Domain | DR | Ref Domains | Org Traffic | Why They Rank |",
            "|--------|----|-----------:|------------:|---------------|",
        ]
        for c in competitors:
            c_dict = c if isinstance(c, dict) else c.model_dump()
            lines.append(
                f"| {c_dict.get('domain','')} | {c_dict.get('domain_rating',0)} | "
                f"{c_dict.get('referring_domains',0):,} | {c_dict.get('organic_traffic',0):,} | "
                f"{(c_dict.get('why_they_rank') or '')[:60]} |"
            )
        lines.append("")

    # Link gaps summary
    gap_groups = data.get("gap_groups", {})
    if gap_groups:
        lines += ["## 2. Link Gap Opportunities", ""]
        for priority in ["high", "medium", "low"]:
            opps = gap_groups.get(priority, [])
            if not opps:
                continue
            lines.append(f"### {priority.title()} Priority ({len(opps)} domains)")
            lines += [
                "| Domain | DR | Traffic | Competitors |",
                "|--------|----|--------:|------------:|",
            ]
            for opp in opps[:20]:
                o = opp if isinstance(opp, dict) else opp.model_dump()
                lines.append(
                    f"| {o.get('domain','')} | {o.get('domain_rating',0)} | "
                    f"{o.get('organic_traffic',0):,} | {o.get('competitor_count',0)} |"
                )
            lines.append("")

    # Outreach templates
    prospects = data.get("outreach_prospects", [])
    if prospects:
        lines += ["## 3. Outreach Templates", ""]
        for i, p in enumerate(prospects[:10], 1):
            p_dict = p if isinstance(p, dict) else p.model_dump()
            lines += [
                f"### {i}. {p_dict.get('domain','')} (DR {p_dict.get('domain_rating',0)})",
                f"**Type:** {p_dict.get('link_type','').replace('_',' ').title()}  "
                f"**Priority:** {p_dict.get('priority','').upper()}",
                "",
                f"**Subject:** {p_dict.get('subject_line','')}",
                "",
                "**Email:**",
                "```",
                p_dict.get("email_body", ""),
                "```",
                "",
                f"**Value Prop:** {p_dict.get('value_proposition','')}",
                "",
            ]

    # Content recommendations
    recs = data.get("content_recommendations", [])
    if recs:
        lines += ["## 4. Content Strategy", ""]
        lines += [
            "| Title | Type | Est. RDs | Effort | Priority |",
            "|-------|------|--------:|--------|----------|",
        ]
        for r in recs:
            r_dict = r if isinstance(r, dict) else r.model_dump()
            lines.append(
                f"| {r_dict.get('title','')} | {r_dict.get('content_type','')} | "
                f"~{r_dict.get('estimated_linking_domains',0)} | "
                f"{r_dict.get('production_effort','')} | {r_dict.get('priority','').upper()} |"
            )
        lines.append("")

    # Acquisition plan
    plan = data.get("acquisition_plan")
    if plan:
        p_dict = plan if isinstance(plan, dict) else plan.model_dump()
        lines += [
            "## 5. 30-Day Acquisition Plan",
            "",
            p_dict.get("summary", ""),
            "",
        ]
        for week in p_dict.get("weekly_plans", []):
            lines.append(f"### Week {week.get('week','')} — {week.get('focus','')}")
            for task in week.get("tasks", []):
                lines.append(f"- [ ] {task}")
            lines.append("")

    lines += ["---", f"_Run ID: {run_id}_"]
    return "\n".join(lines)
