"""
Module 7: Link Acquisition Strategy Planner

Outputs a structured 30-day execution plan including:
  - Weekly sprints with clear daily tasks
  - Link velocity target strategy
  - Priority outreach sequencing (quick wins first, then high-value)
  - KPI tracking framework
  - Long-term authority-building plays

Link velocity model:
  - Week 1: Setup + quick wins (directories, citations, broken links)
  - Week 2: Resource page outreach at scale
  - Week 3: Guest post pitching
  - Week 4: Digital PR + data asset launch
  - Ongoing: Monitor, follow up, repitch
"""

from __future__ import annotations

import logging
from typing import Any

from claude_client import ClaudeClient
from config import get_config
from .models import (
    AcquisitionPlan,
    ClassifiedOpportunity,
    ContentRecommendation,
    LinkGapOpportunity,
    LinkType,
    OutreachProspect,
    Priority,
    WeeklyPlan,
)

logger = logging.getLogger(__name__)

_KPI_FRAMEWORK = {
    "weekly_metrics": [
        "New referring domains added (target: {weekly_target}/week)",
        "Outreach emails sent (target: 30-50/week)",
        "Reply rate (benchmark: 15-25%)",
        "Positive responses (target: 5-10/week)",
        "Links placed (target: {weekly_link_target}/week)",
    ],
    "monthly_metrics": [
        "Domain Rating delta (ahrefs.com/site-explorer)",
        "Total referring domains growth",
        "Organic traffic change (attributed to new links)",
        "Link type distribution (editorial % increasing = good)",
        "Average DR of new links acquired",
    ],
    "90_day_targets": [
        "Referring domains: +{monthly_rd} total",
        "DR increase: +{dr_increase} points",
        "Organic traffic: +{traffic_increase}% lift",
        "High-value links (DR 50+): {high_value_target} new",
    ],
    "tools": [
        "Ahrefs — weekly DR and referring domain tracking",
        "Google Search Console — impressions/clicks uplift tracking",
        "Notion/Airtable — outreach CRM and link tracking sheet",
        "Hunter.io or Apollo — contact email finding",
        "Lemlist or Instantly — outreach email sequencing",
    ],
}


class AcquisitionPlanner:
    """Builds the full 30-day link acquisition execution plan."""

    def __init__(self, claude: ClaudeClient) -> None:
        self._claude = claude
        self._cfg = get_config()

    async def build_plan(
        self,
        opportunities: list[ClassifiedOpportunity],
        outreach_prospects: list[OutreachProspect],
        content_recommendations: list[ContentRecommendation],
        current_dr: int,
        gap_summary: dict[str, list[LinkGapOpportunity]],
    ) -> AcquisitionPlan:
        """Build the complete 30-day acquisition plan."""
        cfg = self._cfg.target
        monthly_target = cfg.monthly_link_budget
        weekly_target = max(1, monthly_target // 4)

        # Segment opportunities by type for sprint assignment
        quick_wins = _filter_quick_wins(opportunities)
        resource_opps = _filter_by_type(opportunities, LinkType.RESOURCE_PAGE)
        guest_post_opps = _filter_by_type(opportunities, LinkType.GUEST_POST)
        pr_opps = _filter_by_type(opportunities, LinkType.DIGITAL_PR)
        high_dr_editorial = _filter_high_dr_editorial(opportunities)

        # Build weekly plans
        weekly_plans = [
            _build_week_1(quick_wins, weekly_target),
            _build_week_2(resource_opps, weekly_target),
            _build_week_3(guest_post_opps, weekly_target),
            _build_week_4(pr_opps, content_recommendations, weekly_target),
        ]

        # Build KPI framework with actual targets
        dr_delta = cfg.target_dr - current_dr
        monthly_rd_target = monthly_target
        kpis = _build_kpis(
            weekly_target=weekly_target,
            monthly_rd=monthly_rd_target,
            dr_increase=max(1, dr_delta // 3),
            traffic_increase=15,
            high_value_target=max(3, monthly_target // 4),
        )

        # Quick wins list
        quick_win_list = [f"{opp.domain} ({opp.link_type.value})" for opp in quick_wins[:10]]

        # Long-term plays
        long_term = _build_long_term_plays(
            content_recommendations, high_dr_editorial
        )

        # Generate AI executive summary
        summary = await self._generate_summary(
            current_dr=current_dr,
            target_dr=cfg.target_dr,
            total_opportunities=len(opportunities),
            high_priority=len(gap_summary.get("high", [])),
            monthly_target=monthly_target,
            quick_win_count=len(quick_wins),
        )

        return AcquisitionPlan(
            summary=summary,
            target_domain=cfg.domain,
            current_dr=current_dr,
            target_dr=cfg.target_dr,
            monthly_link_target=monthly_target,
            weekly_plans=weekly_plans,
            kpi_tracking=kpis,
            quick_wins=quick_win_list,
            long_term_plays=long_term,
        )

    async def _generate_summary(self, **kwargs: Any) -> str:
        """AI-generated executive summary for the plan."""
        prompt = """Write a 3-4 paragraph executive summary for a B2B link building plan.
Be specific about the opportunity, the strategy, and expected outcomes.
Focus on: current state → what we'll do → expected results → why this works.
Tone: confident, strategic, no hype. Plain prose, no bullet points."""

        try:
            return self._claude.analyze(prompt, context=kwargs)
        except Exception as exc:
            logger.warning("Summary generation failed: %s", exc)
            return (
                f"Starting from DR {kwargs['current_dr']}, this plan targets "
                f"{kwargs['monthly_target']} new referring domains per month to reach "
                f"DR {kwargs['target_dr']}. With {kwargs['total_opportunities']} identified "
                f"opportunities ({kwargs['high_priority']} high-priority), the 30-day plan "
                f"focuses on quick wins first, then systematic outreach across resource pages, "
                f"guest posts, and digital PR placements."
            )


def _filter_quick_wins(opps: list[ClassifiedOpportunity]) -> list[ClassifiedOpportunity]:
    """Quick win types: directories, broken links, citations — low effort, fast to land."""
    quick_types = {LinkType.DIRECTORY, LinkType.BROKEN_LINK, LinkType.INDUSTRY_CITATION}
    return [o for o in opps if o.link_type in quick_types and o.difficulty_score <= 4]


def _filter_by_type(
    opps: list[ClassifiedOpportunity], link_type: LinkType
) -> list[ClassifiedOpportunity]:
    return [o for o in opps if o.link_type == link_type]


def _filter_high_dr_editorial(
    opps: list[ClassifiedOpportunity],
) -> list[ClassifiedOpportunity]:
    return [
        o for o in opps
        if o.link_type == LinkType.EDITORIAL and o.domain_rating >= 60
    ]


def _build_week_1(
    quick_wins: list[ClassifiedOpportunity], weekly_target: int
) -> WeeklyPlan:
    targets = [o.domain for o in quick_wins[:15]]
    return WeeklyPlan(
        week=1,
        focus="Foundation Setup + Quick Win Outreach",
        tasks=[
            "Set up outreach CRM (Notion/Airtable) with all opportunity data",
            "Find verified contact emails for quick-win domains (Hunter.io)",
            "Submit listings to software directories (Capterra, G2, Product Hunt, etc.)",
            "Run broken link check on top 20 gap domains using Ahrefs broken links report",
            "Send 20-30 broken link replacement emails",
            "Claim and complete industry citation/association profiles",
            "Set up weekly Ahrefs rank tracker for target keywords",
            "Baseline: screenshot current DR, referring domains, and keyword rankings",
        ],
        link_velocity_target=max(3, weekly_target // 2),
        domains_to_outreach=targets,
    )


def _build_week_2(
    resource_opps: list[ClassifiedOpportunity], weekly_target: int
) -> WeeklyPlan:
    targets = [o.domain for o in resource_opps[:20]]
    return WeeklyPlan(
        week=2,
        focus="Resource Page Outreach at Scale",
        tasks=[
            "Audit each resource page opportunity — confirm our content is a strong fit",
            "Find editor/webmaster contact for each resource page domain",
            "Personalize each outreach email (reference their specific list/page)",
            "Send 30-40 resource page inclusion requests",
            "Follow up on Week 1 broken link emails (no reply after 5-7 days)",
            "Create or polish the content asset being pitched to resource pages",
            "Track opens/replies in CRM; segment responders for hot/warm/cold follow-up",
        ],
        link_velocity_target=weekly_target,
        domains_to_outreach=targets,
    )


def _build_week_3(
    guest_post_opps: list[ClassifiedOpportunity], weekly_target: int
) -> WeeklyPlan:
    targets = [o.domain for o in guest_post_opps[:15]]
    return WeeklyPlan(
        week=3,
        focus="Guest Post Pitching + Content Creation",
        tasks=[
            "Research editorial guidelines for top 15 guest post targets",
            "Develop 3-5 unique article pitches tailored to each publication's audience",
            "Send personalized guest post pitches (not generic, reference their recent content)",
            "Follow up on Week 2 resource page outreach (5-7 days)",
            "Begin writing accepted guest post articles (keep a pipeline of 2-3 in progress)",
            "Build internal link strategy: identify pages on our site to link FROM guest posts",
            "Start outreach to digital PR contacts for data asset (teaser/preview approach)",
        ],
        link_velocity_target=weekly_target,
        domains_to_outreach=targets,
    )


def _build_week_4(
    pr_opps: list[ClassifiedOpportunity],
    content_recs: list[ContentRecommendation],
    weekly_target: int,
) -> WeeklyPlan:
    targets = [o.domain for o in pr_opps[:10]]
    top_content = content_recs[0].title if content_recs else "data study / tool"
    return WeeklyPlan(
        week=4,
        focus="Digital PR Launch + Month Review",
        tasks=[
            f"Launch high-priority content asset: {top_content}",
            "Distribute to top 10 digital PR / journalist contacts with embargo strategy",
            "Submit to HARO/Qwoted/Featured for expert quote placements",
            "Follow up on Week 3 guest post pitches",
            "Compile month-end report: DR change, new RDs, organic traffic delta",
            "Identify top 10 responders for deepened relationship building",
            "Plan Month 2: double down on what worked, drop tactics with <5% reply rate",
            "Add highest-DR wins to 'reference portfolio' for future outreach credibility",
        ],
        link_velocity_target=weekly_target,
        domains_to_outreach=targets,
    )


def _build_kpis(
    weekly_target: int,
    monthly_rd: int,
    dr_increase: int,
    traffic_increase: int,
    high_value_target: int,
) -> dict[str, Any]:
    kpis = {}
    weekly_link_target = max(1, weekly_target // 4)
    for section, items in _KPI_FRAMEWORK.items():
        formatted = []
        for item in items:
            formatted.append(
                item.format(
                    weekly_target=weekly_target * 8,  # emails/week
                    weekly_link_target=weekly_link_target,
                    monthly_rd=monthly_rd,
                    dr_increase=dr_increase,
                    traffic_increase=traffic_increase,
                    high_value_target=high_value_target,
                )
            )
        kpis[section] = formatted
    return kpis


def _build_long_term_plays(
    content_recs: list[ContentRecommendation],
    high_dr_editorial: list[ClassifiedOpportunity],
) -> list[str]:
    plays = []

    if content_recs:
        top = content_recs[0]
        plays.append(
            f"Launch '{top.title}' ({top.content_type}) — targeting ~{top.estimated_linking_domains} "
            f"referring domains over 6-12 months through organic discovery and promotion"
        )

    plays.extend([
        "Build a 'digital PR calendar': map linkable content launches to industry events and news cycles",
        "Develop a link reclamation workflow: monitor brand mentions (Google Alerts, Ahrefs alerts) "
        "and convert unlinked mentions to links",
        "Create a relationship list of 50 editors/journalists in your niche — nurture before you pitch",
        "Set up a 'skyscraper' pipeline: quarterly review of top competitor content, then build better versions",
        f"Target {len(high_dr_editorial)} identified high-DR editorial domains "
        f"(DR 60+) over 90 days with bespoke, high-value content pitches",
        "Launch a podcast, newsletter, or community to build owned media and earn natural editorial links",
        "Contribute data to industry reports (Gartner, G2, SaaStr) to earn high-authority citations",
    ])

    return plays
