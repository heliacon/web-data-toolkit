# Roadmap

## Now, next, later

| When | What |
|---|---|
| Done after the first gate | Python 3.10 minimum with patched dependencies (BUG-1224). `diagnose` gives the change and the pages with and without outlier days. Persona friction fixed (BUG-1225, BUG-1229). Run folders never shared (BUG-1231). The dashboard (S23). Skills and knowledge base (S24). Findings titles give the comparison dates (BUG-1232). Gate fixes BUG-1233, 1234, 1235 |
| v1.2.1 | The rest of the chart pack for `report.html` (ENH-436): sections titled by question, other periods named (last year, the comparison period), a daily line with a strip of every day in place of the box plot, before-and-after arrows for movers, `chart.csv` and `chart.vl.json` beside each chart, CTR in percentage points, a table for one or two rows |
| v1.3.0 | AI search share, conversational queries, page tests, joins by URL, ten reports for common questions and the documentation website (S25 to S30). Gate: docs/gates/GATE-v1.3.0-2026-12-28.md |
| v1.3.1 | Fixes from an outside review of v1.3.0: CTR and position tests that gave too many false alarms (BUG-1256), a home page example that didn't reproduce (BUG-1257), `diagnose` from zero clicks (BUG-1258) and `impact` with a few days (BUG-1259). Gate: the addendum in docs/gates/GATE-v1.3.0-2026-12-28.md |
| v1.4 | Find what to work on, and use it without installing anything (S31 to S62, below). Gate: docs/gates/GATE-v1.4-2026-12-29.md |
| v1.4.1 | Fixes from an outside review of v1.4.0. In the browser tools: impressions taken from the wrong days when one file holds two periods, and a period length that was ignored (BUG-1303), the previous answer left standing after a refused file (BUG-1304), an earlier period that wasn't checked (BUG-1305) and days without data counted as zero clicks (BUG-1306). From a deeper review: imported figures that changed meaning (BUG-1307), a recovery that skipped a week (BUG-1308), positions that depended on the order of the rows (BUG-1309), and five report mistakes in indexing, sitemaps, wanted pages, orphan pages and the report finder (BUG-1310). Every file tool has an example and the search knows more phrases (ENH-452). An interval without width says so, a merge no longer cancels the deploy (BUG-1302), and the home page links to the file analyser and works out one estimate |
| v1.4.2 | The website and the guides after a page-by-page editorial audit (ENH-454). Every page starts with your own data and the made-up shop comes after it. The commands for a content audit and a migration name the file they need (BUG-1311). The alerts guide gives the rule that's used and the content ROI guide gives its sums. No report changed |
| v1.4.3 | Fixes from an outside review of v1.4.2. A page that isn't in the GA4 file is no longer a page with 0 sessions (BUG-1312), the monthly report starts with the days it covers when some are missing (BUG-1313), the report finder understands a question and offers the browser tools (BUG-1314), and the first steps, the guides and the old section links (ENH-457) |
| v1.4.5 | Wording and metadata after an outside audit of v1.4.3. A test that finds nothing no longer reads as proof that nothing changed (BUG-1318), the text on your data says what leaves your computer and when (BUG-1319), and the author, the software, the report counts and the citation file say the same everywhere (ENH-460). The page tests guide describes a limit of the paired design. The monthly report no longer calls a difference in weekdays a fall, and says so when a known fault affects clicks (BUG-1321). There is no v1.4.4 |
| v1.4.6 | Fixes from an outside review of v1.4.5. The guide to conversational queries no longer says that a follow-up query proves AI Mode, and its table has dates and counts (BUG-1324). A GA4 import refuses money in the sessions column and gives the pages in both files a row of their own (BUG-1325). The CSV analyser points to searches with no clicks when its shortlist is empty (BUG-1326). Home page labels, two finder questions, the search field and the BigQuery steps (BUG-1327) |
| v1.4.7 | `test new` saves which pages it paired and `test` compares each page with its pair, so it finds more of the real effects (BUG-1320). When uneven weekdays change the size of a figure on the dashboard, it says so and gives the change with the same weekdays compared. It no longer lists the pages that lost most when that change is a rise (BUG-1322) |
| v1.4.8 | A page test gives the same verdict for the same data. A day that's missing in one period is left out of both, a planned test has no verdict before its weeks are over, and orders count for every page in the lists. Its 95% range comes from the same swaps as the p-value, so it's no longer too narrow with few pages (BUG-1328). A small group of jumpy pages against a big steady one gives far fewer false alarms (BUG-1359). `test close` gives the pages back (BUG-1329 to BUG-1339). Missing page data is never shown as 0 clicks, `--exclude` works for alerts, and a site fell only when the same weekdays fell (BUG-1340 to BUG-1351). The browser tools read the period in each heading, name the files in use and refuse numbers that can't be right (BUG-1347, BUG-1352 to BUG-1356, BUG-1358), and a missing first or last day no longer sets Mondays against Tuesdays (BUG-1306). Tools are in the menu and the report finder, each one can be reached from the first screen on a phone, and results say more about the data behind them (ENH-464 to ENH-467, ENH-470). The page test guide has one route from the first look to the result, and a script makes its simulated figures (ENH-468, ENH-469, ENH-471). The Bing pull records what each import covered (ENH-472). The BigQuery report on search appearances only reads your own property (BUG-1248) |
| v1.5.0 | Fixes from an outside review of v1.4.8, and tools for browser agents. A refresh only compares with earlier refreshes of the same property (BUG-1363), an orders file with rows that can't be read gives no verdict on sales (BUG-1364), and a SQL comparison gives no ranking when a period has no data (BUG-1365). An average position, and an estimate made from it, only counts the impressions with a known position (BUG-1366). The other fixes are BUG-1367 to BUG-1384 and BUG-1386 to BUG-1393. An option that does nothing is refused, and `check` has its own exit code for a changed period. WebMCP lets a browser agent use the calculators and search the site (ENH-475, guide: [webmcp.md](webmcp.md)). WebMCP is still a draft, so the name of its browser object may change |
| v1.5.1 | A safer installer. It never changes system software without its own option (BUG-1411), finds `python3.15` to `python3.10` when `python3` is too old (BUG-1412) and completes a damaged environment (BUG-1416). Every package is checked before it says that it's complete (BUG-1415), and it works in Windows PowerShell 5.1 and 7 (BUG-1417). Agents start with sample data and ask nothing first (BUG-1413), and the demo's next command works in a folder with a space (BUG-1414). New: `doctor`, `repair` and `update`, with [error codes](install.md#error-codes) (ENH-476). Pushes to `main` no longer publish the website |
| Now | Nothing in progress |
| Next | Run `appearance` and the v1.3 and v1.4 reports on a real BigQuery export: needs the owner's export. Try the GA4 join with a real export file |
| Later | More from server logs than visits from AI assistants, and a direct GA4 connection (its CSV export works in v1.4). A frontier model through `agent_check` for comparison |

The scope of each version is below as it was written at the time, with its evidence: [v1.2](#v12-scope-statement), [v1.3](#v13-scope-statement) and
[v1.4](#v14-scope-statement). The [gate reports](gates/README.md) have the release checks.

## v1.2 scope statement

Written on 17 December 2026, after the work, from three sources set down before or while it was built:

1. **Pete's companion article** ("A bunch of SQL"): its "What's in there" and "What can you do with this?" lists.
2. **The gap list from a ChatGPT session** on v1.1: 10 numbered gaps and 2 more for a multi-brand setup.
3. **Pete's requests on 17 December 2026**: tests for diagnose, charts, guides, the search-stats skill, `pack`, a local
   MCP server, one independent review, a quick start, tutorial and wiki, an install prompt, a prompt library, desktop
   agents, local models, credentials, BigQuery through MCP, the CLI or connectors. Also the rename.

Each item has an acceptance criterion and the evidence that meets it. Tests are in `tests/`.

| ID | Item | Source | Acceptance criterion | Evidence |
|---|---|---|---|---|
| S1 | Is a change real, where and when | Article; Pete | `ask diagnose` tests each level, goes deeper only on a real change, weekday-matched, segments Holm-adjusted, dates the step | `test_diagnose_*` (3), `DiagnoseReviewFixes` (3), `WeekdayMix` (2), change point tests |
| S2 | Query and page drivers inside an update window, with a control | Gap 1 | Movers inside each window and whether they moved before it | `test_update_drivers_show_the_mover_did_not_move_before`, `test_update_impact_*` |
| S3 | Click-rate drivers and click rate at the same position | Gaps 2, 3 | The CTR change splits exactly into position mix, same-position click rate and anonymised | `test_ctr_*` (3) |
| S4 | Several brands in one table | Gap 4 | One report across configs | `test_portfolio_puts_two_sites_in_one_table` |
| S5 | Page lifecycle by segment | Gap 5 | New, lost, growing, shrinking pages per segment with their clicks | `test_page_lifecycle_finds_the_lost_page`, `test_a_page_with_no_impressions_in_either_period_is_not_new` |
| S6 | An event log you can write to | Gap 6 | `event add` writes a sorted timeline | `test_event_add_writes_a_sorted_timeline` |
| S7 | Alerts at the user's threshold | Gap 7 | Alert only at the user's threshold and a test; days without data are not zero | `test_refresh_alert_uses_your_threshold_and_exit_code`, `MonitorMissingDays` (3) |
| S8 | A cost estimate before a playbook | Gap 8 | `ask --estimate` gives the total size; free on SQLite | `test_estimate_on_the_local_copy_costs_nothing`; BigQuery dry run not run here |
| S9 | Checkable Google update dates | Gap 10 | `events sync` reads the Search Status Dashboard and writes only with `--write` | `test_events_sync_reports_differences_and_writes` |
| S10 | Known numbers per brand | Extra gap | `record` and `check` flag a changed period | `test_check_passes_then_catches_a_change` |
| S11 | A brand-pattern helper | Extra gap | Flags likely variants and misspellings for review | `test_brand_helper_flags_a_close_misspelling_only` |
| S12 | Device, country and search appearance | Gap list preamble | Change by device and country; appearance read from the export's `is_*` columns, refused locally | `test_device_*`, `test_countries_*`, `test_appearance_*` (3); appearance not run on a real export |
| S13 | Charts and tables, minimum commentary | Article; Pete | Every chart type renders from real runs, signed labels, no external requests | `test_render.py` (4); B4 sign-off |
| S14 | Results for an agent without data access | Pete | `pack` writes one file; `--redact-queries` removes query text and keeps page URLs whole | `test_pack.py` (3); independent PASS on BUG-1220 |
| S15 | A local MCP server | Pete; article | Read-only tools over the CLI, survives bad input, works in a real client | `test_mcp_server.py` (7); Claude Code client run |
| S16 | Works with local models | Article; Pete | `agent_check` measures any OpenAI-compatible model; results published | `test_agent_check.py` (4); `docs/ways-to-run.md` table |
| S17 | Install with an agent | Article; Pete | Install prompt at the top of the README; AGENTS.md checks the install on demo data | `README.md`; AGENTS.md step 2 |
| S18 | Quick start, tutorial, wiki, prompt library | Pete | Docs quote real output; every command runs | `test_docs.py` (2); docs review |
| S19 | Credentials, ways to run | Pete | OAuth, service account, bulk export, `gcloud`; local, CLI, BigQuery MCP, own MCP, local models | `docs/credentials.md`, `docs/ways-to-run.md`; docs review |
| S20 | Statistics for search data | Pete | Day is the unit, weekdays matched, CTR by day, Holm, rank change point | `test_stats.py`; `skills/search-stats` |
| S21 | The article's questions | Article | Each question in "What can you do with this?" has a report or playbook | `docs/questions.md`; `test_every_named_playbook_report_and_file_exists` |
| S23 | A dashboard of the latest numbers, out of the box | Pete | `dashboard --serve` on 127.0.0.1 from the local database or BigQuery, latest 28 days by default, rebuilt when opened (limited on BigQuery); works on the demo with no credentials; refuses other hosts and cross-site refreshes; the chart skill's worked example | `test_render.py` (Dashboard, DashboardServer, DashboardEdges); `test_mcp_server.py`; fresh-clone run; independent security re-check |
| S24 | Skills and knowledge base upgrade | Pete | Four core errors with checked examples, answer contract, triage method, sourced Search Console facts, trap cases | Independent review PASS (ENH-437, BUG-1235); `test_agent_check.py` |
| S22 | Name: Web Data Toolkit | Pete | Repository `heliacon/web-data-toolkit`; README, CITATION and docs use it | Repository renamed 17 Dec 2026 |

## Scope drift

| Change | Why |
|---|---|
| Added: `toolkit.agent_check` | Measures whether a local model can drive the toolkit, so the article's local-model claim has numbers |
| Added: `docs/questions.md` | The tester asked for the article check to live in the repo |
| Added: `docs/decisions.md` and accessibility fixes to `report.html` | Milestone gate |
| Added: the dashboard (S23) and the skills and knowledge base upgrade (S24) | Pete's requests on 17 and 18 December 2026, after the first gate run |
| Dropped | Nothing from the three sources |

## Won't have in v1.2

- Commentary or chart choices written by an agent. The toolkit writes fixed findings, tables and charts.
- A hosted service or a copy of the data anywhere but the user's machine or their own BigQuery.
- Connectors to conversions, revenue or crawler logs. `page_data` joins any CSV file that has a URL column.
- History older than the API's 16 months or the export's start (gap 9): that needs an older export, not code.
- Hourly data.

## v1.3 scope statement

Written on 28 December 2026, after the work, from Pete's requests on 27 December 2026: AI Overviews and AI Mode by themselves,
a way to spot conversational queries, tests of URL groups, a URL join for all data and the common Search Console questions the
toolkit didn't answer. The documentation website has been live since 24 December and is part of this version.

| ID | What | Acceptance criterion | Evidence |
|---|---|---|---|
| S25 | AI search share | Google's own AI clicks and impressions as a share of all of them, by week, page, country and device. Weeks Google got wrong are left out | `test_ai_search.py`; live run on one property |
| S26 | Conversational queries | Four signals with their own columns and a check of each against Google's AI figures | `test_ai_search.py`; live run |
| S27 | Page tests | Two or more groups of URLs before and after a date against a control, with a p-value, an interval and a check of the time before | `test_pages.py`, on data with a known 25% effect |
| S28 | Join any data by URL | A CSV file with a URL column joins to every page. Unclear matches are refused | `test_pages.py` |
| S29 | Reports for the common questions | CTR by position, fading pages, page swaps, new pages, a forecast, topics, query types, hidden queries and index status, each with a guide | `test_insights.py`, on data with known answers; `test_index_check.py`; live run |
| S30 | Documentation website | A page for every guide, playbook and SQL report, built from the repository | `site/build.py` in GitHub Actions; `test_docs.py` |

Scope drift: the ten reports in S29 were added when Pete asked which common questions were missing. A direct GA4 connection was
left out, because a CSV export does the job through S28. Nothing in "Won't have" was built.

## v1.4 scope statement

Written on 28 December 2026, before the work. Pete: "put everything else from the feedbacks and improvements file into v1.4".
The source is an outside review of v1.3.0. Its correctness faults were fixed in v1.3.1 and the rest is here. The stages are
in the order they get built. Every feature comes with its guide, tests on data with a known answer and its limits.

All seven stages were released together as v1.4.0 on 29 December 2026. The evidence for each item is under the stages.

### Stage 1: website and first use

| ID | What | Done when |
|---|---|---|
| S31 | A home page that leads with the demo | The first button opens the live dashboard and the picture does too. No sidebar on the home page. About 40% shorter. Both buttons on the first screen at 375 x 740. Agent prompt folded away with its privacy note |
| S32 | Copy with the padding cut | Every row of the review's copy table is changed or has a reason. One place each for AI agents, data ownership and installing. Agents that were tested are named. "Same answer" says it needs the same data, config and version |
| S33 | Search on the website | Finds any guide, report or playbook by words in its title or text, by keyboard and with no outside service |
| S34 | A report finder | Reports filter by question, data source, inputs needed and kind of output. Each report page shows the sources it runs on |
| S35 | Guides that show the result | Practical guides have the command, what you should see, what it means, limits and what to do when it fails. Guides on subjects that change show when they were last checked. Tutorials, guides, methods and reference are separate |

### Stage 2: code that later stages build on

| ID | What | Done when |
|---|---|---|
| S36 | Findings as data | Playbooks return figures by name. The command line, dashboard, reports, website and MCP server read those, and the website build takes no number out of a sentence |
| S37 | No unclosed files | The tests run with ResourceWarning as an error, in GitHub Actions too |
| S38 | Smaller modules | Fetching, calculating and drawing are separate for the parts v1.4 touches, with the same output before and after |
| S39 | Tests on more Python versions | GitHub Actions runs the oldest supported version and the newest |
| S40 | Source that is easy to review | One definition for each example's dates, readable CSS and JavaScript, clear errors in the website build in place of assert |
| S41 | Small website faults | Copy says when it fails and lets you copy by hand. The example dashboard resizes when its content changes |

### Stage 3: what to work on

| ID | What | Done when |
|---|---|---|
| S42 | Opportunity finder, `ask opportunities` | One list by page: what was found, the queries, extra clicks a month from the site's own curve, evidence, limits and the next check. Clicks aren't counted twice. No made-up score |
| S43 | Metrics that disagree, `ask explain_metrics` | The review's six patterns are each tested against rival explanations, on the queries seen in both periods and the new and lost ones. Evidence for and against is listed |
| S44 | Ranking history | Position bands 1, 2-3, 4-10, 11-20, 21-50 and 51+ over time, queries that entered or left the top 3 and 10, best position, volatility and a watchlist, by device and country. It says these are Search Console averages and that a missing query has no known rank |
| S45 | Traffic scenarios | Positions 11-15 to 8, back to the old position, half the CTR gap closed. Low and high figures, impressions held still and said so. Scenarios are never added up |

### Stage 4: dashboard

| ID | What | Done when |
|---|---|---|
| S46 | A summary first | The largest changes, the pages behind them and data warnings come before the numbers |
| S47 | Dates and filters | Dates, comparison, brand, country, device and page group on the served dashboard, where the data has them |
| S48 | Page explorer | One address: history, queries gained and lost, brand, devices, countries, expected CTR, competing pages, index status and updates |
| S49 | Query explorer | One query: position history, its pages, switches, CTR, countries, devices and related queries. Filters stay when you move between views and no query goes in an address that could be shared |
| S50 | Clearer tiles and tables | Position says improved or worsened. Verdicts are explained in place. Yellow has one meaning and shapes and words carry the rest. Whole numbers where decimals say nothing, daily averages labelled, a theme button that says what it does, tidy phone tiles, a CSV button on each table, notes on the chart and a full size link |

### Stage 5: in the browser, nothing to install

| ID | What | Done when |
|---|---|---|
| S51 | CSV analyser | A Search Console export opened on the website gives a CTR curve, queries with no clicks, striking distance and a shortlist to download. Then two periods. A test shows that no file content leaves the page. It says what each export can't answer |
| S52 | Calculators | CTR curve, traffic scenarios, brand share, regex helper, query grouping, significance |
| S53 | Tools for richer files | Traffic drop, competing pages, content decay, update overlay, seasonal trend and migration, each refusing a file that can't answer it |

### Stage 6: content and technical SEO

| ID | What | Done when |
|---|---|---|
| S54 | Content audit, `ask content_audit` | Pages from a sitemap or CMS list are sorted into protect, refresh, improve, consolidate, check indexing, seasonal, too early and review. No data and no traffic are kept apart. It never says delete |
| S55 | Content gaps | Growing topics with weak positions and no clear page. It says Search Console only knows searches the site appeared for |
| S56 | Internal links | Pages that could link to a page, from shared queries. With a crawl export it leaves out links that exist and lists orphan pages. Without one it calls them candidates |
| S57 | Migration monitor, `ask migration` | From a file of old and new addresses: clicks and queries kept, time to recover, wrong destinations, by page group, with several old pages to one new one. Redirects and canonicals only when a crawl or inspection shows them |
| S58 | Index history and sitemaps | Each check is kept, so pages that drop out, the time to index and indexed pages with no clicks can be reported, and the sitemap is compared with the pages in search |
| S59 | Seasonal calendar | When each topic starts to rise, its peak and when to prepare. It needs enough full years and says so |

### Stage 7: use it again

| ID | What | Done when |
|---|---|---|
| S60 | Monthly report and many sites | A short report in HTML, Markdown and CSV with links to the evidence. A page for several sites with fresh data, odd days and a way in to each |
| S61 | Tests, notes and alerts | Ready-made page tests for titles, links, refreshes, schema and templates. Releases and updates on one timeline, added from the dashboard. Alerts for page groups, index changes, lasting falls and failed pulls. Nothing is sent anywhere unless you turn it on |
| S62 | More questions answered | Every row of the review's list of searches has a report and a guide, or a reason why not. That includes updates and recovery, one country or device, GSC against GA4, wrong page, question and comparison searches, rising topics, conversions and ROI from a CSV file, AI Overviews and clicks, and visits from ChatGPT or Perplexity from a GA4 or log export |

### Evidence for v1.4

| ID | Evidence |
|---|---|
| S31, S32 | `test_site.py` (the home page stays short). Live since 28 December. The home page led with the demo until [D32](decisions.md) changed that |
| S33, S34 | `test_site.py` (search knows every page and heading, the finder has every report and says where it runs) |
| S35 | `test_docs.py` (every row a guide quotes is in the result, every message in "If it doesn't work" is in the code), `site/checked.json` |
| S36 to S38 | `test_summary.py`, `test_site.py` (the findings are word for word), `test_files.py` (no unclosed files, no module that fetches where it shouldn't) |
| S39 | 3.9, 3.12 and 3.14 by hand. The new GitHub job runs on the first push |
| S40, S41 | `test_site.py` (the build never relies on assert, a build error says what to fix) |
| S42 | `test_opportunities.py` |
| S43 | `test_explain.py` |
| S44 | `test_rankings.py` |
| S45 | `test_scenarios.py` |
| S46 to S50 | `test_dashboard.py`, `test_render.py`, a headless browser |
| S51 to S53 | `test_browser_tools.py`: the sums match the Python reports, and nothing in the tools can send or keep a file |
| S54 to S57, S59 | `test_content.py`, on sites with known answers |
| S58 | `test_index_check.py`, `test_content.py` |
| S60 | `test_reporting.py` (every number is the one in the report it names) |
| S61 | `test_reporting.py`, `test_dashboard.py` (the form), `test_pages.py` |
| S62 | `test_trends.py`, `test_reporting.py` (conversions), and a row in [questions](questions.md) for each search on the review's list |

### Won't have in v1.4

- An SEO score, keyword difficulty, competitor traffic, a backlink index, a crawler, an article writer or a chat window.
- Promised gains, or AI exposure given as the reason for lost clicks.
- Many near-identical pages for different wordings of one search.
- Direct connections to revenue or analytics services. Those come in as files.
