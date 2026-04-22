"""Shared data models for the Backlink Intelligence System."""

from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class LinkType(str, Enum):
    EDITORIAL = "editorial"
    GUEST_POST = "guest_post"
    RESOURCE_PAGE = "resource_page"
    DIGITAL_PR = "digital_pr"
    BROKEN_LINK = "broken_link"
    INDUSTRY_CITATION = "industry_citation"
    DIRECTORY = "directory"
    UNKNOWN = "unknown"


class Priority(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class AnchorText(BaseModel):
    text: str
    count: int
    percentage: float = 0.0


class ReferringDomain(BaseModel):
    domain: str
    domain_rating: int = 0
    backlinks_count: int = 0
    organic_traffic: int = 0
    first_seen: Optional[str] = None
    last_seen: Optional[str] = None
    is_dofollow: bool = True
    link_type: LinkType = LinkType.UNKNOWN
    top_linking_page: Optional[str] = None


class TopPage(BaseModel):
    url: str
    title: Optional[str] = None
    organic_traffic: int = 0
    referring_domains: int = 0
    backlinks: int = 0


class Competitor(BaseModel):
    domain: str
    organic_traffic: int = 0
    organic_keywords: int = 0
    domain_rating: int = 0
    referring_domains: int = 0
    common_keywords: int = 0
    traffic_share: float = 0.0
    why_they_rank: Optional[str] = None


class BacklinkProfile(BaseModel):
    domain: str
    domain_rating: int = 0
    url_rating: int = 0
    referring_domains: int = 0
    backlinks_total: int = 0
    dofollow_domains: int = 0
    organic_traffic: int = 0
    organic_keywords: int = 0
    top_referring_domains: list[ReferringDomain] = Field(default_factory=list)
    top_pages_by_backlinks: list[TopPage] = Field(default_factory=list)
    top_pages_by_traffic: list[TopPage] = Field(default_factory=list)
    anchor_distribution: list[AnchorText] = Field(default_factory=list)
    # Breakdown by link type (percentage)
    link_type_distribution: dict[str, float] = Field(default_factory=dict)


class LinkGapOpportunity(BaseModel):
    domain: str
    domain_rating: int = 0
    organic_traffic: int = 0
    linking_to_competitors: list[str] = Field(default_factory=list)  # competitor domains
    competitor_count: int = 0  # how many competitors it links to
    priority: Priority = Priority.MEDIUM
    acquisition_difficulty: str = "medium"  # easy | medium | hard
    estimated_traffic_impact: str = "medium"
    notes: Optional[str] = None


class ClassifiedOpportunity(BaseModel):
    domain: str
    domain_rating: int = 0
    organic_traffic: int = 0
    link_type: LinkType = LinkType.UNKNOWN
    priority: Priority = Priority.MEDIUM
    linking_page_url: Optional[str] = None
    linking_page_title: Optional[str] = None
    competitor_linked: str = ""
    competitor_content_url: Optional[str] = None
    outreach_angle: Optional[str] = None
    difficulty_score: int = 5  # 1-10, lower = easier


class OutreachProspect(BaseModel):
    domain: str
    domain_rating: int = 0
    link_type: LinkType = LinkType.UNKNOWN
    contact_page: Optional[str] = None
    subject_line: str = ""
    email_body: str = ""
    value_proposition: str = ""
    follow_up_sequence: list[str] = Field(default_factory=list)
    priority: Priority = Priority.MEDIUM


class ContentRecommendation(BaseModel):
    title: str
    content_type: str  # "data_study" | "tool" | "comparison" | "guide" | "glossary"
    target_keywords: list[str] = Field(default_factory=list)
    estimated_linking_domains: int = 0
    link_magnet_reason: str = ""
    competitor_examples: list[str] = Field(default_factory=list)
    production_effort: str = "medium"  # low | medium | high
    priority: Priority = Priority.MEDIUM


class WeeklyPlan(BaseModel):
    week: int
    focus: str
    tasks: list[str] = Field(default_factory=list)
    link_velocity_target: int = 0
    domains_to_outreach: list[str] = Field(default_factory=list)


class AcquisitionPlan(BaseModel):
    summary: str = ""
    target_domain: str = ""
    current_dr: int = 0
    target_dr: int = 0
    monthly_link_target: int = 0
    weekly_plans: list[WeeklyPlan] = Field(default_factory=list)
    kpi_tracking: dict[str, Any] = Field(default_factory=dict)
    quick_wins: list[str] = Field(default_factory=list)
    long_term_plays: list[str] = Field(default_factory=list)


# ─── Monthly System (Claude + Sheets + Notion + $500) ─────────────── #


class PageType(str, Enum):
    HOMEPAGE = "Homepage"
    SERVICE = "Service"
    BLOG = "Blog"
    MONEY = "Money"


class GSCAction(str, Enum):
    EARN_LINKS = "earn_links"
    INTERNAL_LINKS = "internal_links"
    BUILD_CONTENT = "build_content"
    REFRESH = "refresh"


class GSCOpportunity(BaseModel):
    """A single row in the GSC_OPPORTUNITIES sheet tab."""

    page: str
    query: str
    impressions: int
    position: float
    ctr: float
    clicks: int = 0
    opportunity_score: float = 0.0
    action: GSCAction = GSCAction.EARN_LINKS
    search_volume: Optional[int] = None
    keyword_difficulty: Optional[int] = None
    trend_pct: Optional[float] = None
    is_priority: bool = False


class TargetPage(BaseModel):
    """A row in TARGET_PAGES tab."""

    url: str
    page_type: PageType = PageType.SERVICE
    priority: Priority = Priority.MEDIUM
    current_traffic: int = 0
    notes: Optional[str] = None
    revenue_impact_score: float = 0.0
    receives_external_links: bool = True
    associated_queries: list[str] = Field(default_factory=list)


class BacklinkAngle(BaseModel):
    """One of 3 angles per high-priority page (Claude Task C)."""

    page: str
    angle_type: str  # "guest_post" | "data_study" | "outreach_hook"
    title_or_pitch: str
    why_it_works: str
    estimated_difficulty: str = "medium"


class BudgetCategory(str, Enum):
    GUEST_POST = "Guest Posts"
    NICHE_EDIT = "Niche Edits"
    DIGITAL_PR = "Digital PR"
    TESTING = "Testing"


class BudgetLine(BaseModel):
    """A row in BUDGET_TRACKER tab."""

    category: BudgetCategory
    budget: float
    spent: float = 0.0

    @property
    def remaining(self) -> float:
        return round(self.budget - self.spent, 2)

    @property
    def utilization(self) -> float:
        return round(self.spent / self.budget, 4) if self.budget else 0.0


class PipelineStatus(str, Enum):
    PROSPECTING = "Prospecting"
    CONTACTED = "Contacted"
    NEGOTIATION = "Negotiation"
    PAID = "Paid"
    LIVE = "Live"


class PipelineRow(BaseModel):
    """A row in BACKLINK_PIPELINE tab."""

    date: str
    site: str
    link_type: BudgetCategory
    domain_rating: int = 0
    cost: float = 0.0
    target_page: str = ""
    status: PipelineStatus = PipelineStatus.PROSPECTING
    live_link: Optional[str] = None
    notion_page_id: Optional[str] = None


class NotionOutreachStatus(str, Enum):
    TO_CONTACT = "To Contact"
    CONTACTED = "Contacted"
    REPLIED = "Replied"
    NEGOTIATING = "Negotiating"
    PAID = "Paid"
    PUBLISHED = "Published"


class OutreachCRMRow(BaseModel):
    """A row in the Notion OUTREACH CRM database."""

    prospect: str
    site: str
    email: Optional[str] = None
    status: NotionOutreachStatus = NotionOutreachStatus.TO_CONTACT
    offer: str = ""
    follow_up_date: Optional[str] = None
    outcome: Optional[str] = None
    target_page: Optional[str] = None
    link_type: BudgetCategory = BudgetCategory.GUEST_POST
    expected_cost: float = 0.0


class MonthlyMetricRow(BaseModel):
    """A row in MONTHLY_REPORT tab."""

    metric: str
    this_month: float
    last_month: float

    @property
    def change_pct(self) -> float:
        if not self.last_month:
            return 0.0
        return round((self.this_month - self.last_month) / self.last_month * 100, 2)


class MonthlyReport(BaseModel):
    month: str  # YYYY-MM
    target_domain: str
    metrics: list[MonthlyMetricRow] = Field(default_factory=list)
    narrative: str = ""
    winners: list[str] = Field(default_factory=list)
    losers: list[str] = Field(default_factory=list)
    next_month_focus: list[str] = Field(default_factory=list)
    budget_lines: list[BudgetLine] = Field(default_factory=list)
    links_acquired: int = 0
