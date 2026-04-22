# The Systems Architect — Backlink Intelligence System

> A production-grade, AI-powered competitor backlink analysis and link acquisition engine for B2B companies targeting high DR growth in 2025–2026.

---

## Two systems in one repo

| System | Entry point | When to use |
|---|---|---|
| **Competitor Backlink Pipeline** (original 7 modules) | `python main.py …` | One-shot competitor + link gap analysis |
| **Lean Monthly Backlink System** (Claude + Sheets + Notion + $500) | `python monthly.py week1\|week2\|week4` | Repeatable monthly decision + execution loop |

The monthly system is fully designed in **[`MONTHLY_BACKLINK_PLAYBOOK.md`](./MONTHLY_BACKLINK_PLAYBOOK.md)**.
It runs unattended via `.github/workflows/monthly-backlink.yml` (cron: 1st / 8th / 28th of every month).

---

## What This System Does

The Backlink Intelligence System runs a 7-module pipeline that turns competitor backlink data into an executable link acquisition plan — automatically.

```
Target Keywords
      │
      ▼
┌─────────────────────┐
│  1. Competitor       │  → Top 5-10 SERP competitors + WHY they rank
│     Discovery        │
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│  2. Backlink         │  → Referring domains, anchor text, top pages,
│     Extraction       │    link type distribution per competitor
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│  3. Link Gap         │  → Domains linking to competitors NOT us
│     Analyzer         │    Scored by DR, traffic, competitor overlap
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│  4. Opportunity      │  → Each domain classified as:
│     Classifier       │    guest post / resource page / editorial /
│                      │    digital PR / broken link / citation
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│  5. Outreach         │  → Personalized subject line + email body +
│     Engine           │    value prop + 2-touch follow-up sequence
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│  6. Content          │  → Specific content assets to build for
│     Recommender      │    maximum link acquisition ROI
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│  7. Acquisition      │  → 30-day weekly execution plan, link
│     Planner          │    velocity targets, KPI framework
└─────────────────────┘
         │
         ▼
  Rich Terminal + JSON + Markdown Export
```

---

## Architecture

```
The-Systems-Architect/
├── main.py                           # CLI orchestrator (Typer)
├── config.py                         # Pydantic config model + .env loading
├── ahrefs_client.py                  # Async Ahrefs API v3 wrapper (httpx + tenacity)
├── claude_client.py                  # Anthropic SDK wrapper with prompt caching
│
├── backlink_intelligence/
│   ├── models.py                     # All shared Pydantic data models
│   ├── competitor_discovery.py       # Module 1
│   ├── backlink_extractor.py         # Module 2
│   ├── link_gap_analyzer.py          # Module 3
│   ├── opportunity_classifier.py     # Module 4
│   ├── outreach_engine.py            # Module 5
│   ├── content_recommender.py        # Module 6
│   ├── acquisition_planner.py        # Module 7
│   └── reporter.py                   # Rich terminal output + JSON/Markdown export
│
├── prompts/                          # Prompt templates (loaded into Claude calls)
│   ├── competitor_analysis.txt
│   ├── opportunity_classification.txt
│   ├── outreach_generation.txt
│   └── content_recommendations.txt
│
├── tests/
│   └── test_models.py                # Unit tests (no API calls)
│
└── outputs/                          # Auto-generated reports saved here
```

---

## Setup

### 1. Prerequisites

- Python 3.11+
- Ahrefs API key (Standard or Advanced plan for full v3 access)
- Anthropic API key

### 2. Install

```bash
git clone <this-repo>
cd The-Systems-Architect
pip install -r requirements.txt
```

### 3. Configure

```bash
cp .env.example .env
# Edit .env with your API keys
```

```env
AHREFS_API_KEY=your_ahrefs_api_key
ANTHROPIC_API_KEY=your_anthropic_api_key
```

---

## Usage

### Full Pipeline

```bash
python main.py \
  --domain yoursite.com \
  --niche "B2B SaaS" \
  --keywords "project management software" \
  --keywords "team collaboration tool" \
  --output both
```

**Options:**

| Flag | Default | Description |
|------|---------|-------------|
| `--domain` | YOUR_DOMAIN.com | Your domain (no protocol) |
| `--niche` | B2B SaaS | Your industry niche |
| `--keywords` | — | Target keywords (repeat flag for multiple) |
| `--country` | us | Target country code |
| `--max-competitors` | 8 | Competitors to analyze |
| `--max-gap-domains` | 100 | Link gap domains to surface |
| `--outreach-count` | 30 | Outreach templates to generate |
| `--output` | both | `rich` / `json` / `markdown` / `both` |
| `--skip-outreach` | False | Skip email generation (faster) |

### Quick Link Gap Only

```bash
python main.py quick-gaps yoursite.com \
  --competitor competitor1.com \
  --competitor competitor2.com \
  --competitor competitor3.com
```

---

## Output Structure

The system outputs **7 sections**:

### Section 1 — Competitor Overview
Table of top competitors with DR, referring domains, organic traffic, keyword overlap, and AI-generated explanation of their ranking factors.

### Section 2 — Backlink Profiles
Per-competitor breakdown: top referring domains, top linked pages, anchor text distribution, link type distribution chart.

### Section 3 — Link Gap Opportunities
Domains linking to competitors but NOT you, grouped into **High / Medium / Low** priority buckets. Scored by:
- Competitor overlap (how many competitors link there)
- Domain Rating
- Organic traffic

### Section 4 — Classified Opportunities
Each gap domain labeled by link type with outreach angle and difficulty score (1-10).

| Type | Strategy | Avg Difficulty |
|------|----------|----------------|
| Broken Link | Find dead links, offer replacement | 2/10 |
| Directory | Submit/claim listing | 3/10 |
| Resource Page | Pitch inclusion in curated list | 3/10 |
| Industry Citation | Contribute data/quotes to reports | 4/10 |
| Guest Post | Pitch original article | 5/10 |
| Digital PR | Expert comment / data for journalists | 7/10 |
| Editorial | Link-worthy content + direct pitch | 8/10 |

### Section 5 — Outreach Templates
For each top prospect:
- **Subject line** (A/B testable)
- **Email body** (<200 words, personalized)
- **Value proposition**
- **Day 7 follow-up**
- **Day 14 final touch**

### Section 6 — Content Recommendations
8-10 specific content pieces to build, ranked by:
- Estimated referring domains they'll attract
- Production effort required
- Whether competitors have a weaker version you can beat

### Section 7 — 30-Day Acquisition Plan
Week-by-week execution plan with:
- Specific daily tasks
- Link velocity targets per week
- KPI tracking framework (weekly + monthly + 90-day)
- Quick wins list
- Long-term authority-building plays

---

## Link Scoring Model

### Gap Opportunity Score

```
gap_score = (competitor_count × 3) + (dr_bucket × 2) + traffic_score

where:
  dr_bucket    = 3 if DR ≥ 70, 2 if DR ≥ 50, 1 if DR ≥ 30, else 0
  traffic_score = 2 if traffic ≥ 10k, 1 if traffic ≥ 1k, else 0

Priority:
  HIGH   → score ≥ 9
  MEDIUM → score ≥ 5
  LOW    → score < 5
```

### Acquisition Difficulty

```
base_difficulty by type:
  broken_link      = 2
  resource_page    = 3
  directory        = 3
  industry_citation = 4
  guest_post       = 5
  digital_pr       = 7
  editorial        = 8

+ DR penalty:
  DR < 50  → +0
  DR 50-69 → +1
  DR ≥ 70  → +2
```

---

## AI-Powered Features

All AI calls use **Claude Sonnet 4.6** (`claude-sonnet-4-6`) with **prompt caching** enabled to reduce costs on repeated runs.

| Module | AI Task | Caching |
|--------|---------|---------|
| Competitor Discovery | Explain WHY each competitor ranks | System prompt cached |
| Opportunity Classifier | Classify ambiguous domains by type | Batch processing |
| Outreach Engine | Generate personalized email + follow-ups | Company context cached |
| Content Recommender | Recommend specific content pieces | Competitor data cached |
| Acquisition Planner | Write executive summary | — |

### Cost Optimization

Prompt caching is applied at two levels:
1. **System prompt** — cached across all calls in a session (~2,500 tokens, saved every call)
2. **Company/competitor context** — cached when passed as `cached_context` to the client

Typical cost for a full 8-competitor run with 30 outreach templates: ~$0.15-0.40 USD.

---

## Extending the System

### Add a new module

```python
# backlink_intelligence/my_module.py
class MyModule:
    def __init__(self, ahrefs: AhrefsClient, claude: ClaudeClient) -> None:
        self._ahrefs = ahrefs
        self._claude = claude

    async def analyze(self, ...) -> ...:
        # Fetch Ahrefs data
        data = await self._ahrefs.referring_domains(target)
        # Enrich with Claude
        insights = self._claude.analyze_json(prompt, context=data)
        return insights
```

Then wire it into `main.py`'s `_run_pipeline()` function.

### Custom outreach templates

Edit `prompts/outreach_generation.txt` to change email style guidance without touching Python code.

### Custom scoring

Edit the `_score_opportunity()` and `_score_to_priority()` functions in `link_gap_analyzer.py` to tune the priority thresholds.

---

## Running Tests

```bash
pytest tests/ -v
```

Tests cover all scoring and classification logic without requiring API keys.

---

## Link Building Philosophy

This system is built around **2026-era SEO realities**:

1. **Link quality > link quantity** — A single DR 70 editorial link beats 50 DR 20 directories
2. **Relevance is the new authority** — Topical relevance scores matter more than raw DR
3. **Content is the entry ticket** — You cannot earn editorial links without something worth linking to
4. **Relationship compound** — The outreach sequences are designed to build relationships, not just get links
5. **Data beats opinions** — Original research is the highest-ROI content format for link acquisition
6. **Velocity signals** — Consistent, moderate link acquisition beats burst-and-stall patterns

---

## Ethical Guidelines

This system implements **white-hat link building only**:
- No PBN (private blog network) placements
- No paid link schemes
- No link exchanges disguised as editorial
- No over-optimized anchor text ratios
- No automated mass outreach spam
- No cloaking or link manipulation

All outreach is personalized, transparent, and value-first.

---

## License

MIT License — see LICENSE file.
