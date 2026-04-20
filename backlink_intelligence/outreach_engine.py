"""
Module 5: Outreach Engine

Generates personalized, high-conversion outreach assets for each opportunity:
  - Subject line (A/B tested variants)
  - Email body (short, value-first, sub-200 words)
  - Value proposition
  - 2-touch follow-up sequence

Uses Claude with prompt caching on the base system context to minimize cost
when generating templates at scale.

Email philosophy (applied consistently):
  - Lead with VALUE to THEM, not ask for a link
  - Reference their specific content/page
  - Social proof without being braggy
  - Clear, single CTA
  - Under 180 words for cold outreach
"""

from __future__ import annotations

import logging
from typing import Any

from claude_client import ClaudeClient
from config import get_config
from .models import ClassifiedOpportunity, LinkType, OutreachProspect, Priority

logger = logging.getLogger(__name__)

# Cached context with our company info — injected once per session
_COMPANY_CONTEXT_TEMPLATE = """
## Our Company Context
- Domain: {domain}
- Niche: {niche}
- Target DR: {target_dr}
- What we offer: High-quality {niche} content and tools for B2B teams
- Social proof signals: (to be filled with actual company data)
"""

# Email templates by link type — used as few-shot examples for Claude
_EMAIL_EXAMPLES: dict[LinkType, str] = {
    LinkType.RESOURCE_PAGE: """Subject: Quick addition for your {topic} resource list?

Hi {first_name},

I noticed your "{page_title}" page — great curation, bookmarked it immediately.

We recently published {our_asset_title} that covers {unique_angle}. It's already helped
{social_proof} and I think it'd be a solid addition alongside {competitor_they_linked}.

Worth a look? Happy to share more context if helpful.

Best,
{sender_name}""",

    LinkType.BROKEN_LINK: """Subject: Broken link on {page_title}

Hi {first_name},

Quick heads-up — the link to "{dead_link_anchor}" on your {page_title} page
appears to be broken (returns 404).

We have a resource on {topic} that covers the same ground and is actively maintained:
{our_url}

Feel free to use it as a replacement if it's a fit. Either way, hope the heads-up helps!

Best,
{sender_name}""",

    LinkType.GUEST_POST: """Subject: Guest article idea: {article_title}

Hi {first_name},

Love what {publication} covers — especially your recent piece on {recent_article}.

I'm {sender_name} from {company}. I'd love to contribute an original article:

"{proposed_title}"

Key angle: {unique_angle}. Backed by {data_source} — original research your readers
won't find elsewhere.

No affiliate links, no sales pitch. Happy to send a full outline first.

Interested?

{sender_name}""",
}


class OutreachEngine:
    """Generates personalized outreach templates for each classified opportunity."""

    def __init__(self, claude: ClaudeClient) -> None:
        self._claude = claude
        self._cfg = get_config()

    async def generate(
        self,
        opportunities: list[ClassifiedOpportunity],
        top_n: int = 50,
    ) -> list[OutreachProspect]:
        """
        Generate outreach prospects for top N classified opportunities.

        Uses Claude with a cached company context block for efficiency.
        """
        target = self._cfg.target
        company_context = _COMPANY_CONTEXT_TEMPLATE.format(
            domain=target.domain,
            niche=target.niche,
            target_dr=target.target_dr,
        )

        prospects: list[OutreachProspect] = []
        priority_opps = sorted(
            opportunities,
            key=lambda o: (
                0 if o.priority == Priority.HIGH else 1 if o.priority == Priority.MEDIUM else 2,
                -o.domain_rating,
            ),
        )[:top_n]

        # Batch opportunities by link type for more coherent AI generation
        batches: dict[LinkType, list[ClassifiedOpportunity]] = {}
        for opp in priority_opps:
            batches.setdefault(opp.link_type, []).append(opp)

        for link_type, batch in batches.items():
            logger.info(
                "Generating %d outreach templates for %s", len(batch), link_type.value
            )
            batch_prospects = await self._generate_batch(
                batch, link_type, company_context
            )
            prospects.extend(batch_prospects)

        # Restore priority sort after batching
        prospects.sort(
            key=lambda p: (
                0 if p.priority == Priority.HIGH else 1 if p.priority == Priority.MEDIUM else 2,
                -p.domain_rating,
            )
        )
        return prospects

    async def _generate_batch(
        self,
        opportunities: list[ClassifiedOpportunity],
        link_type: LinkType,
        company_context: str,
    ) -> list[OutreachProspect]:
        """Generate outreach for a batch of same-type opportunities."""
        opp_data = [
            {
                "domain": o.domain,
                "domain_rating": o.domain_rating,
                "link_type": o.link_type.value,
                "priority": o.priority.value,
                "competitor_linked": o.competitor_linked,
                "competitor_content_url": o.competitor_content_url,
                "outreach_angle": o.outreach_angle,
                "difficulty_score": o.difficulty_score,
            }
            for o in opportunities
        ]

        example = _EMAIL_EXAMPLES.get(link_type, _EMAIL_EXAMPLES[LinkType.GUEST_POST])

        prompt = f"""Generate personalized outreach templates for these {link_type.value} link opportunities.

For each domain, create:
1. subject_line: Compelling, specific, under 60 chars. A/B variant with [] notation for variables.
2. email_body: Short (150-200 words max), value-first, personalized cold email.
   Reference their actual content, our angle, one clear CTA.
3. value_proposition: 1 sentence explaining WHY linking to us helps THEM.
4. follow_up_1: 5-7 day follow-up (50 words max, different angle).
5. follow_up_2: 12-14 day final follow-up (30 words max, close the loop gracefully).

Email style guidance:
- No "I hope this email finds you well" openers
- Lead with observation about THEIR content
- Mention the competitor they linked to naturally
- Keep it conversational, not templated-sounding
- One ask only, near the end

Example email style:
{example}

Return JSON array:
[{{
  "domain": "...",
  "subject_line": "...",
  "email_body": "...",
  "value_proposition": "...",
  "follow_up_1": "...",
  "follow_up_2": "..."
}}]"""

        prospects: list[OutreachProspect] = []

        try:
            results = self._claude.analyze_json(
                prompt,
                context={"opportunities": opp_data},
                cached_context=company_context,  # cached across calls this session
            )

            result_map = {r["domain"]: r for r in results}

            for opp in opportunities:
                r = result_map.get(opp.domain, {})
                prospects.append(
                    OutreachProspect(
                        domain=opp.domain,
                        domain_rating=opp.domain_rating,
                        link_type=opp.link_type,
                        priority=opp.priority,
                        subject_line=r.get("subject_line", _fallback_subject(opp)),
                        email_body=r.get("email_body", _fallback_email(opp)),
                        value_proposition=r.get("value_proposition", ""),
                        follow_up_sequence=[
                            r.get("follow_up_1", ""),
                            r.get("follow_up_2", ""),
                        ],
                    )
                )
        except Exception as exc:
            logger.warning("Outreach generation batch failed: %s", exc)
            for opp in opportunities:
                prospects.append(
                    OutreachProspect(
                        domain=opp.domain,
                        domain_rating=opp.domain_rating,
                        link_type=opp.link_type,
                        priority=opp.priority,
                        subject_line=_fallback_subject(opp),
                        email_body=_fallback_email(opp),
                        value_proposition=opp.outreach_angle or "",
                    )
                )

        return prospects


def _fallback_subject(opp: ClassifiedOpportunity) -> str:
    templates = {
        LinkType.RESOURCE_PAGE: f"Quick addition idea for your {opp.domain} readers?",
        LinkType.BROKEN_LINK: f"Broken link spotted on {opp.domain}",
        LinkType.GUEST_POST: f"Article pitch for {opp.domain}",
        LinkType.DIGITAL_PR: f"Data point / expert comment for {opp.domain}",
        LinkType.INDUSTRY_CITATION: f"Resource worth including in your next {opp.domain} report",
        LinkType.EDITORIAL: f"Resource your {opp.domain} readers might love",
        LinkType.DIRECTORY: f"Adding {opp.domain} listing",
        LinkType.UNKNOWN: f"Quick note re {opp.domain}",
    }
    return templates.get(opp.link_type, f"Resource idea for {opp.domain}")


def _fallback_email(opp: ClassifiedOpportunity) -> str:
    return (
        f"Hi,\n\n"
        f"I came across {opp.domain} while researching resources in our space. "
        f"We recently published a resource that's been getting strong engagement — "
        f"I think it would resonate with your audience.\n\n"
        f"The piece covers [TOPIC] from a unique angle: [UNIQUE VALUE].\n\n"
        f"Would it make sense to include it alongside {opp.competitor_linked or 'the other resources you link to'}?\n\n"
        f"Happy to share the link if helpful.\n\nBest,"
    )
