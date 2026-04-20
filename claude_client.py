"""
Claude API client with prompt caching for cost-efficient repeated analysis.

Uses claude-sonnet-4-6 (claude-sonnet-4-6) for all AI-powered analysis.
Prompt caching is applied to system prompts and large static context blocks
to reduce token costs on repeated runs.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import anthropic

from config import ClaudeConfig, PROMPTS_DIR, get_config

logger = logging.getLogger(__name__)

# Load prompt templates at module level so they can be cached
_PROMPT_CACHE: dict[str, str] = {}


def _load_prompt(name: str) -> str:
    if name not in _PROMPT_CACHE:
        path = PROMPTS_DIR / f"{name}.txt"
        _PROMPT_CACHE[name] = path.read_text() if path.exists() else ""
    return _PROMPT_CACHE[name]


SYSTEM_PROMPT = """You are a senior SEO strategist and link building specialist with 10+ years of experience
in B2B content marketing, digital PR, and high-authority link acquisition. You have deep expertise in:

- Competitor backlink analysis and link gap identification
- Classifying link opportunities (editorial, guest post, resource page, PR, broken link)
- Writing high-conversion outreach emails (15-25% reply rate)
- Content strategy for link acquisition (data studies, tools, comparison pages)
- Google's E-E-A-T framework and quality link signals
- White-hat link building at scale for long-term authority building

You respond with structured, actionable analysis. Always prioritize quality over quantity.
When given data, extract strategic insights and provide specific, executable recommendations.
Format responses as JSON when asked, and be precise with domain names and URLs."""


class ClaudeClient:
    """Thin wrapper around Anthropic SDK with prompt caching enabled."""

    def __init__(self, config: ClaudeConfig | None = None) -> None:
        self._cfg = config or get_config().claude
        self._client = anthropic.Anthropic(api_key=self._cfg.api_key)
        self._cache_hits = 0
        self._total_calls = 0

    def _make_system_block(self) -> list[dict[str, Any]]:
        """Build system prompt with cache_control for prompt caching."""
        if self._cfg.enable_prompt_caching:
            return [
                {
                    "type": "text",
                    "text": SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"},
                }
            ]
        return [{"type": "text", "text": SYSTEM_PROMPT}]

    def analyze(
        self,
        prompt: str,
        context: dict[str, Any] | None = None,
        json_output: bool = False,
        cached_context: str | None = None,
    ) -> str:
        """
        Run a single-turn analysis with optional prompt caching.

        Args:
            prompt: The user-facing instruction/question.
            context: Dict of data to inject into the prompt as JSON.
            json_output: If True, ask Claude to return valid JSON only.
            cached_context: Large static text block to cache (e.g., competitor data).
        """
        self._total_calls += 1

        user_content: list[dict[str, Any]] = []

        # Large static context block (cached between calls in same session)
        if cached_context and self._cfg.enable_prompt_caching:
            user_content.append(
                {
                    "type": "text",
                    "text": cached_context,
                    "cache_control": {"type": "ephemeral"},
                }
            )

        # Dynamic per-call data
        full_prompt = prompt
        if context:
            full_prompt += f"\n\n## Data\n```json\n{json.dumps(context, indent=2)}\n```"
        if json_output:
            full_prompt += "\n\nReturn ONLY valid JSON. No markdown fences, no explanation."

        user_content.append({"type": "text", "text": full_prompt})

        response = self._client.messages.create(
            model=self._cfg.model,
            max_tokens=self._cfg.max_tokens,
            system=self._make_system_block(),
            messages=[{"role": "user", "content": user_content}],
        )

        # Track cache hits for cost reporting
        usage = response.usage
        if hasattr(usage, "cache_read_input_tokens") and usage.cache_read_input_tokens > 0:
            self._cache_hits += 1

        result = response.content[0].text
        logger.debug(
            "Claude call #%d | input=%d cache_read=%d cache_create=%d output=%d",
            self._total_calls,
            usage.input_tokens,
            getattr(usage, "cache_read_input_tokens", 0),
            getattr(usage, "cache_creation_input_tokens", 0),
            usage.output_tokens,
        )
        return result

    def analyze_json(
        self,
        prompt: str,
        context: dict[str, Any] | None = None,
        cached_context: str | None = None,
    ) -> Any:
        """Run analysis and parse the result as JSON."""
        raw = self.analyze(
            prompt,
            context=context,
            json_output=True,
            cached_context=cached_context,
        )
        # Strip any accidental markdown fences
        raw = raw.strip()
        if raw.startswith("```"):
            raw = "\n".join(raw.split("\n")[1:])
            if raw.endswith("```"):
                raw = raw[: raw.rfind("```")]
        return json.loads(raw.strip())

    def cache_stats(self) -> dict[str, int]:
        return {
            "total_calls": self._total_calls,
            "cache_hits": self._cache_hits,
            "cache_miss": self._total_calls - self._cache_hits,
        }
