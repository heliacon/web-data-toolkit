---
name: gsc-analysis
description: Runs and computes analyses of a site's Google Search Console (GSC) data with the Web Data Toolkit, from a local SQLite copy or the BigQuery bulk export, in a fixed and repeatable way - playbooks first, then named reports, then standard SQL, driven by a config file instead of ad hoc SQL. Use when the user wants numbers pulled or computed from their GSC data - organic traffic, clicks, impressions, CTR, rankings or average position, queries or pages over time, brand vs non-brand, year over year, reach, outlier days - or asks to run an analysis for questions such as impressions dropped, clicks fell, why are we down, did the update hit us. For interpreting the results or reviewing a conclusion, use seo-diagnosis.
---

# Search Console analysis

Goal: the same question gets the same query and the same rules, for any site.

## Read first
- The toolkit is in `toolkit/` of the Web Data Toolkit repository. `python3 -m toolkit.run list` shows the reports.
- A config file holds the property, host, engine, BigQuery project and dataset, segments, brand pattern, known
  breaks and events. Copy `toolkit/config.example.json` to `toolkit/config.json` (gitignored) and fill it for the
  site. Never hard-code its values in a query. Never commit a filled config.
- Use a named report. Do not retype SQL for a question a report already answers.

## Access
- If a BigQuery connection is blocked for the role, do not try to get around it. Use the `bq` command line, signed
  in as the user, read-only. The runner uses `bq` for `"engine": "bigquery"`.
- Only `SELECT`. Never create, change or delete anything in BigQuery.
- If `gcloud` fails, check its Python is 3.11 or newer.

## How to run a question
Prefer, in this order: a **playbook**, then a **named report**, then a standard `queries/` report via `sqlfile`. Use
custom SQL only when nothing fits. Say so and save it under `queries/custom/` with a header.

The question-to-command map is `docs/questions.md` in the repository: ten tasks with a guide for each, then every
question with its command. Use it to pick the playbook or report. All commands are `python3 -m toolkit.run ...`.

- Playbooks write `FINDINGS.md` and `findings.json` (a short summary, numbered findings with sources, then
  limits). Report them in order, with numbers and units as written, limits next to the headline. `--json` gives machine-readable output. Every answer
  follows `kb/answer-contract.md`.
- `render <run folder>` makes `report.html` (charts follow the `search-charts` skill). Offer it.
- Before reporting new numbers for a site reported on before: `check` (known periods must not change).
- On BigQuery every query is dry-run first and stops above `cost_limit_gb`.
- Interpret the results with the `seo-diagnosis` skill (its triage checklist and shape table). Check data facts with the
  `search-console-data` skill.

## Rules that make the numbers comparable (the runner applies them)
- **Search type.** One default from the config, stated on every result. Do not mix web-only and all-type figures.
- **Per day.** Periods are compared as averages per day, so unequal lengths and excluded days are fair.
- **Excluded days.** Remove spike days only when named and justified (`--exclude`). Show the total with and without.
- **Year over year.** `--compare yoy` uses the same dates 364 days back (same weekdays), not calendar dates.
- **Position.** `1 + SUM(sum_position)/SUM(impressions)` (URL table) or `sum_top_position` (site table), over the impressions that have a position.
- **Anonymised queries.** Kept in totals. A separate class in query breakdowns. Dropped only for distinct counts.
- **Segments.** Always the config's order. Report each segment's share of the total change, not only its percentage.
- **Impressions versus click rate.** `contribution` and `query_classes` split each click change into both parts.
- **AI search.** `ai_share` is Google's own count of AI Overviews and AI Mode together. The overall figures include it, so
  never add the two. `conversational_share` is the wording of queries. Never call it AI traffic. Only `follow_up` queries are
  likely to be AI searches and `ai_signal_check` tests that for the site. Questions and long queries mostly are not. All of it is in `docs/ai-search.md`.
- **Page tests.** `test <name>` for pages that were changed against pages that were not. `pages` for one row per page and any
  joined data. Join on `url_key` and never on the raw URL. See `docs/page-tests.md` and `docs/join-page-data.md`.
- **Long views.** `fading_pages` and `forecast` need all the data there is. Never call a page fading when `kind` is seasonal or
  the CHECK note says there is no last year. Give a forecast with its range and its error and never as one number.
- **Numbers that disagree.** `ask explain_metrics` for impressions up and clicks down, or a position or CTR that improves while clicks
  fall. Give the evidence against each explanation as well as the evidence for it. The parts of an average aren't tested one by one. See
  `docs/metrics-that-disagree.md`.
- **What it could bring.** `traffic_scenarios` has a low and a high figure for each what-if. Give both, name the queries behind them, say that
  impressions are held still and never add two scenarios up. It isn't a forecast. See `docs/traffic-scenarios.md`.
- **Rankings.** `ranking_bands`, `ranking_changes` and `query_ranking`, with `--device` and `--country`. Call them average positions and never
  ranks. A search with no impressions has no known position, so don't call it a fall. For a trend use the `same` columns, because new
  searches usually come in low. See `docs/ranking-history.md`.
- **What to work on.** `ask opportunities` puts the click-rate, near page one, fading and swapping reports in one list by page. Its
  estimates can be for the same clicks, so never add them up. Give the next check with each page. See
  `docs/pages-to-work-on.md`.
- **Every page.** `ask content_audit` sorts pages into groups with a reason. Give the reason and never say that a page should be deleted. No data
  (no row in the search data) and no traffic (impressions, no clicks) are different. See `docs/content-audit.md`.
- **A migration.** `ask migration` with `--file` (old and new addresses) and `--start` on the first day after the move. Compare it with the pages that
  didn't move. Redirects are only known for inspected addresses. See `docs/site-migration.md`.
- **After an update.** `update_recovery` gives the fall, the lowest week and what came back for each page group. Check `change_before_it_pct` and
  `last_year_pct` before you name the update, and call it timing. See `docs/google-update-recovery.md`.
- **The user's own files.** `analytics_compare` (GA4), `wrong_page` (the page wanted for a search), `page_value` (cost and revenue) and `ai_visits` (visits
  from AI assistants) need `--file`. Say which file and dates the numbers came from.
- **A monthly report.** `ask monthly_report --month YYYY-MM`. `sites` has several sites on one page.
- **AI and clicks.** `ai_and_clicks` shows whether two things went together. Never say that AI Overviews caused a fall.
- **Gaps, links and seasons.** `content_gaps` only knows searches the site appeared for. `internal_links` gives candidates unless there's a crawl.
  `seasonal_calendar` needs two full years, and three to be sure.
- **Click rate.** Judge a CTR with `ctr_gap` and never against a published curve. It shows a gap and not the reason.
- **Named queries.** `topics`, `query_types`, `ctr_gap` and `page_switching` only have the queries Google names. `coverage` says how
  much that is.
- **Index status.** `index_status` covers the pages that were checked. Say how many that is and when. `index_changes` compares checks, and a change happened at
  some point between two of them.
- **Reach.** Before saying visibility is unchanged, run `reach`. Flat impressions can hide a shrinking footprint.

## Rules that stop wrong conclusions
- **Seasonality needs three years.** With fewer than three comparable years, say seasonality cannot be settled.
- **Breaks in the series.** Read `known_breaks`. Do not compare position or impressions across a break silently.
- **Google updates are timing, not cause.** Show the dates next to the trend. Claim a cause only after checking which
  queries and pages moved inside the rollout window. Say where the dates came from.
- **Spread versus concentration.** If the top movers explain a small share of the change, say the loss is spread.
- **Do not state something as true that was not checked.** Say which table, filter and report each number came from.
- **Say when you leave the named reports** and write your own SQL.
- **Correct earlier statements openly** when new data contradicts them.

## Known traps
- Impressions and average position before mid-September 2025 are not comparable with later dates: industry analyses link
  the shift to Google ending the 100-results option. Google has not confirmed it, so say it is industry-reported.
- Site changes that alter status codes or remove pages shift page and query counts: record them in `site_events`.
- Distinct counts over long ranges scan a lot of data. Narrow the dates. The dry run shows the cost.
- `bq` can read a leading `--` line as a flag. The runner strips comment lines. Do the same by hand.
