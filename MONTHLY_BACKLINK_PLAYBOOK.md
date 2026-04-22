# Lean Monthly SEO Backlink System

> A fully automated monthly decision + execution loop.
> **Claude + Sheets + Notion + $500 budget.**

This playbook is the operator's manual for the automation layer that sits on
top of the existing Backlink Intelligence pipeline. It runs on the 1st of every
month, pulls GSC + Ahrefs data, runs four Claude analyses, writes the output to
a Google Sheet (master control), pushes outreach targets into a Notion CRM, and
sends a monthly report to Slack.

---

## 1. Core Idea

You are not building software.
You are building a **repeatable monthly decision + execution system**:

| Layer | Tool | Role |
|---|---|---|
| Strategist / analyst | **Claude** (`claude-sonnet-4-6`) | GSC analysis, page priority, angles, report |
| Demand signal | **Google Search Console** | Real search queries + positions |
| Competition filter | **Ahrefs API v3** | Volume, KD, trending, competitor links |
| Truth layer | **Google Sheets** (5 tabs) | Master control hub |
| Execution CRM | **Notion** | Outreach + task tracker |
| Fuel | **$500 / month** | Link execution budget |

---

## 2. System Overview — The 5-Step Monthly Loop

```
┌─────────────────────┐
│ 1. Find opportunities│  GSC → rows ranking position 5-20
│    (GSC)             │  with impressions > threshold
└────────┬─────────────┘
         ▼
┌─────────────────────┐
│ 2. Validate          │  Ahrefs: volume, KD, trend, SERP
│    difficulty        │  Drop keywords with KD > target DR
└────────┬─────────────┘
         ▼
┌─────────────────────┐
│ 3. Choose target     │  Homepage / service / money pages
│    pages             │  Claude ranks by revenue impact
└────────┬─────────────┘
         ▼
┌─────────────────────┐
│ 4. Buy / earn links  │  Allocate $500 across
│    ($500 plan)       │  guest / niche / PR / testing
└────────┬─────────────┘
         ▼
┌─────────────────────┐
│ 5. Track + report    │  Sheets updated, Claude writes
│    performance       │  MoM narrative, posted to Slack
└─────────────────────┘
```

Each step writes its output back to the Sheet so that the next step — whether a
human or an automation — reads from a single source of truth.

---

## 3. Google Sheets — Master Control Hub

The Sheet is the **source of truth**. Every tab is written and read by
automation; humans edit the `Status` and `Outcome` columns.

### Tab 1 — `GSC_OPPORTUNITIES`

Populated weekly (week 1) from GSC.

| Page | Query | Impressions | Position | CTR | Opportunity Score | Action |
|------|-------|-------------|----------|-----|-------------------|--------|

**Opportunity Score formula:**

```
score = (impressions / 100) × (20 - position)
```

- Positions **5 – 20** only (LHF band).
- Score ≥ **50** → priority row (bold + green flag).
- Action is set by Claude Task A (`build content`, `earn links`, `internal links`, `refresh`).

### Tab 2 — `TARGET_PAGES`

| Page URL | Type | Priority | Current Traffic | Notes |
|----------|------|----------|-----------------|-------|

- **Type:** `Homepage` / `Service` / `Blog` / `Money`.
- **Priority:** Claude Task B sets `High` / `Medium` / `Low`.
- Only `High` priority pages are eligible for paid external backlinks.
- `Medium` gets internal links + niche edits only.
- `Low` gets nothing this month.

### Tab 3 — `BACKLINK_PIPELINE`

| Date | Site | Type | DR | Cost | Target Page | Status | Live Link |
|------|------|------|----|----|-------------|--------|-----------|

- **Type:** `Guest Post` / `Niche Edit` / `Digital PR` / `Testing`.
- **Status:** `Prospecting` → `Contacted` → `Negotiation` → `Paid` → `Live`.
- Rows flow from the Notion CRM via webhook (status changes sync both ways).

### Tab 4 — `BUDGET_TRACKER` ($500 / month)

| Category | Budget | Spent | Remaining |
|----------|--------|-------|-----------|
| Guest Posts | 200 | … | … |
| Niche Edits | 150 | … | … |
| Digital PR | 100 | … | … |
| Testing | 50 | … | … |

- Updated live from `BACKLINK_PIPELINE` `Cost` column (SUMIF by category).
- Alerts fire to Slack when any category is > 80% spent.

### Tab 5 — `MONTHLY_REPORT`

| Metric | This Month | Last Month | Change |
|--------|------------|------------|--------|
| Referring Domains | … | … | … |
| Organic Traffic | … | … | … |
| Ranking Improvements | … | … | … |
| Links Acquired | … | … | … |

Populated in week 4 by Claude Task D using Ahrefs `refdomains-history`, GSC
page/keyword deltas, and the `BACKLINK_PIPELINE` `Status=Live` rows.

---

## 4. Claude — The Brain

Four prompts, run once each per month. All use prompt caching
(the competitor + company context is cached across the four calls, so only the
final call pays full input-token cost).

### Task A — GSC Analysis (week 1)

> "Analyze this GSC export. Identify keywords ranking positions 5–20 with high
> impressions. Group by page and suggest the top 10 link-building opportunities
> to improve rankings."

**Input:** raw GSC rows (query, page, impressions, clicks, position, CTR).
**Output:** ranked list of `(page, query, score, recommended_action)`.

### Task B — Page Prioritization (week 2)

> "Based on these pages, rank them by revenue impact and backlink priority.
> Explain which ones should receive external backlinks vs internal linking only."

**Input:** Ahrefs top-pages + GSC opportunity scores + page type metadata.
**Output:** ranked `TARGET_PAGES` with priority justification.

### Task C — Backlink Strategy Ideas (week 2)

> "For these target pages, suggest 3 backlink angles each (guest post topics,
> data ideas, outreach hooks) that would realistically earn links."

**Input:** target pages + competitor backlink profiles + niche.
**Output:** 3 `BacklinkAngle`s per high-priority page.

### Task D — Monthly Report (week 4)

> "Turn this sheet data into a monthly SEO performance summary with insights,
> not just metrics."

**Input:** all 5 tabs + Ahrefs MoM deltas + Notion outreach stats.
**Output:** narrative markdown report → posted to Slack + written to Tab 5.

---

## 5. The $500 Budget Model

Fixed allocation, enforced by `budget_allocator.py`. The allocator will
**refuse** to mark a pipeline row `Paid` if it would push a category over
budget; the SEO manager has to re-prioritize.

| Category | Budget | Goal | DR Sweet Spot | Avg Cost |
|---|---|---|---|---|
| **Guest Posts** | $200 | Authority + relevance | DR 40–70 | $80–$120 |
| **Niche Edits** | $150 | Quick ranking boosts | DR 30–60 | $50–$90 |
| **Digital PR / Data** | $100 | High-authority trust | DR 60+ | $0–$100 |
| **Testing** | $50 | Directories, experiments | any | $5–$25 |

**Rules the allocator enforces:**

1. Max 1 link per referring domain per 90 days.
2. Min 40% of guest posts must be niche-relevant (Claude validates).
3. Digital PR rows require a citable asset (stat, study, tool).
4. Testing budget rolls over only 1 month; unused → PR the month after.

---

## 6. Notion — Outreach CRM

One database, one view per status. The Notion MCP (if configured) updates rows
directly; otherwise `notion_client.py` uses the REST API.

| Prospect | Site | Email | Status | Offer | Follow-up Date | Outcome |
|----------|------|-------|--------|-------|----------------|---------|

**Statuses:** `To Contact` → `Contacted` → `Replied` → `Negotiating` → `Paid` → `Published`.

**Automation:**

- New rows created from Claude's outreach engine output (existing `outreach_engine.py`).
- `Follow-up Date` triggers a Slack DM at 07:00 that day.
- Status → `Published` pushes a row into `BACKLINK_PIPELINE` Sheet tab with `Status=Live`.

---

## 7. The 4-Week Operating Loop

| Week | Owner | Trigger | Action |
|---|---|---|---|
| **1 — Data** | cron (1st of month) | GitHub Actions | Pull GSC + Ahrefs, run Task A, populate Tab 1 |
| **2 — Strategy** | cron (8th) | GitHub Actions | Run Tasks B + C, populate Tabs 2 + angles, seed Notion CRM |
| **3 — Execution** | human + Slack | Notion status changes | Outreach, buy posts, secure niche edits, update Tab 3 |
| **4 — Report** | cron (28th) | GitHub Actions | Pull MoM Ahrefs + GSC, run Task D, post Slack report, update Tab 5 |

### What actually runs automatically

- GSC fetch + opportunity scoring
- Ahrefs volume/KD/trend validation
- Claude Tasks A / B / C / D
- Sheet writes (all 5 tabs)
- Notion row creation + status-change webhook → Sheet sync
- Budget guardrails + Slack alerts
- Monthly report → Slack + Tab 5

### What stays human

- Editorial judgment on outreach replies
- Negotiation + payment (legal + card-on-file, not automated)
- Content production for guest posts + data studies
- Approving pages flagged `High` before money moves

This keeps the system **white-hat** and auditable: every automated action is
reversible, every money move requires a human click.

---

## 8. File Map

| File | Purpose |
|---|---|
| `monthly.py` | CLI — runs week 1 / 2 / 4 pipelines |
| `gsc_client.py` | Google Search Console API wrapper |
| `sheets_client.py` | Google Sheets writer (5 tabs) |
| `notion_client.py` | Notion CRM writer / reader |
| `backlink_intelligence/opportunity_scorer.py` | GSC score formula + banding |
| `backlink_intelligence/budget_allocator.py` | $500 enforcement |
| `backlink_intelligence/monthly_orchestrator.py` | 5-step loop |
| `backlink_intelligence/monthly_reporter.py` | MoM diff + narrative |
| `prompts/gsc_analysis.txt` | Task A |
| `prompts/page_prioritization.txt` | Task B |
| `prompts/backlink_angles.txt` | Task C |
| `prompts/monthly_report.txt` | Task D |
| `.github/workflows/monthly-backlink.yml` | Cron schedule |

---

## 9. Ethics Guardrails

Inherited from the parent system, enforced in `budget_allocator.py`:

- No PBNs. Every guest post target is validated against a blocklist.
- No paid editorial links without disclosure — `sponsored` or `nofollow` required
  where the site's policy demands it.
- No link exchanges disguised as editorial.
- Anchor text distribution monitored in Tab 3; over-optimized anchors
  (exact match > 20% of new links) trigger a Slack warning.
- Data studies cited in Digital PR must link to the raw data source.

---

## 10. First-Month Setup Checklist

1. `cp .env.example .env`, fill in all creds (GSC OAuth, Sheets, Notion, Slack, Ahrefs, Anthropic).
2. Create the Google Sheet and share it with the service account email.
3. Create the Notion database; copy its ID into `.env`.
4. `python monthly.py init --sheet-id=… --notion-db=…` — bootstraps all 5 tabs + Notion schema.
5. `python monthly.py week1` — run the first data pull manually to verify.
6. Enable the GitHub Actions workflow (`.github/workflows/monthly-backlink.yml`).
7. Done. System runs itself from the 1st of the next month.
