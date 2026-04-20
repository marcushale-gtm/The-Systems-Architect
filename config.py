"""Central configuration for the Backlink Intelligence System."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()

ROOT_DIR = Path(__file__).parent
OUTPUTS_DIR = ROOT_DIR / "outputs"
PROMPTS_DIR = ROOT_DIR / "prompts"


class AhrefsConfig(BaseModel):
    api_key: str = Field(default_factory=lambda: os.getenv("AHREFS_API_KEY", ""))
    base_url: str = "https://api.ahrefs.com/v3"
    timeout: int = 30
    # Default target and country for all API calls
    country: str = "us"


class ClaudeConfig(BaseModel):
    api_key: str = Field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", ""))
    model: str = "claude-sonnet-4-6"
    max_tokens: int = 8192
    # Cache system prompt across calls
    enable_prompt_caching: bool = True


class TargetConfig(BaseModel):
    domain: str = Field(default="YOUR_DOMAIN.com", description="Your domain (no protocol)")
    niche: str = Field(default="B2B SaaS", description="Your industry/niche")
    target_keywords: list[str] = Field(
        default_factory=lambda: ["project management software", "team collaboration tool"],
        description="Primary keywords to compete on",
    )
    target_dr: int = Field(default=60, description="Target Domain Rating to achieve")
    monthly_link_budget: int = Field(
        default=20, description="Target new referring domains per month"
    )


class SystemConfig(BaseModel):
    ahrefs: AhrefsConfig = Field(default_factory=AhrefsConfig)
    claude: ClaudeConfig = Field(default_factory=ClaudeConfig)
    target: TargetConfig = Field(default_factory=TargetConfig)
    # Top N competitors to analyze per keyword
    max_competitors: int = 8
    # Minimum DR for a linking domain to be considered high-value
    min_dr_high_value: int = 50
    min_dr_medium_value: int = 30
    # Maximum results per Ahrefs API call
    ahrefs_limit: int = 100
    output_format: str = "rich"  # "rich" | "json" | "markdown"


# Singleton config — override by setting env vars or calling load_config()
_config: Optional[SystemConfig] = None


def get_config() -> SystemConfig:
    global _config
    if _config is None:
        _config = SystemConfig()
    return _config


def load_config(
    domain: str | None = None,
    niche: str | None = None,
    keywords: list[str] | None = None,
) -> SystemConfig:
    """Load/update config with runtime overrides."""
    global _config
    cfg = SystemConfig()
    if domain:
        cfg.target.domain = domain
    if niche:
        cfg.target.niche = niche
    if keywords:
        cfg.target.target_keywords = keywords
    _config = cfg
    return _config
