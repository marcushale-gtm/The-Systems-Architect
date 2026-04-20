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
