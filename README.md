# Web Data Toolkit

Collect, store and analyse your Google Search Console data with Python, SQLite, BigQuery and SQL reports.

- **Only have an export?** [Analyse it in your browser](https://heliacon.github.io/web-data-toolkit/tools/search-console-csv-analyser/), with nothing to install.
- **Want your own database?** Go through the [quick start](docs/quick-start.md).
- **Looking for something?** The [documentation website](https://heliacon.github.io/web-data-toolkit/) has every guide and a page for each SQL report.

To see what it does on demo data, you need Python 3.10 or later:

```
git clone --branch v1.5.1 https://github.com/heliacon/web-data-toolkit.git
cd web-data-toolkit
python3 -m toolkit.demo
python3 -m toolkit.run dashboard --serve --config demo/config.json
```

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="site/img/dashboard-dark.webp">
  <img src="site/img/dashboard-light.webp" alt="The dashboard: clicks, impressions, CTR and average position against the period before, a daily chart and the top queries">
</picture>

The dashboard on sample data. [Open the example](https://heliacon.github.io/web-data-toolkit/example-dashboard/).

## Requirements

- A Google Search Console property you can read. The sample data doesn't need one.
- For the BigQuery path: the Search Console [bulk data export](https://support.google.com/webmasters/answer/12919192) set up for that property.
- Python 3.10 or later. The one that comes with macOS is 3.9. If you have a newer one as well then `./setup.sh` finds it, and `source .venv/bin/activate` makes it the one you use here.

## Install

macOS and Linux:

```
./setup.sh
```

Windows (PowerShell):

```
.\setup.ps1
```

This finds a Python you already have, makes a local environment in `.venv`, installs the packages there and shows you a result on sample data. It changes
no system software. You can run it again to repair it. [Install, check, update and remove](docs/install.md) has the details, the steps without Git and the error codes.

## Install with your coding agent

Use one that runs on your own computer, such as [Claude Code](https://code.claude.com/docs/en/overview) in
the terminal or the [Claude desktop app](https://claude.com/download), [Codex](https://github.com/openai/codex) or
[Cursor](https://cursor.com/download). The files with your data and credentials stay on your machine that way and the Google sign-in
needs your browser anyway. If the agent uses a hosted model then whatever it reads from your data goes to that provider, and a
[local model](docs/agents.md#4-local-agents) keeps it with you. The [agent guide](docs/agents.md) has more on this.

Open the agent in the folder you want the toolkit in and paste this:

```
Install Web Data Toolkit v1.5.1 in a new folder and start with sample data only:
git clone --branch v1.5.1 https://github.com/heliacon/web-data-toolkit.git
Read AGENTS.md and follow steps 1 and 2. I choose the sample data, so ask me
nothing about my Google account, property or credentials.
Use a Python 3.10 or later that is already on this computer. Do not change
system software. If there is no suitable Python, explain the options and wait
for my choice.
When the setup ends, tell me the version, the sample result for 10 to 30
November 2026, the clicks and impressions of queries/site/site_overview.sql
for the same dates, where the SQL files are and how to start, stop and reopen
the sample dashboard. Label every figure as sample data. Do not open a browser.
Stop there. Before you connect real data, explain what your model provider can
see and ask me whether to continue. Never ask me to paste a secret or upload
an export.
```

The agent follows [AGENTS.md](AGENTS.md) and stops when the sample works. The [prompt to connect your own data](docs/prompts.md#set-up) comes after that. The [prompt library](docs/prompts.md) has plenty to ask it afterwards.

## Docs

- [Quick start](docs/quick-start.md): connect your own property or try the demo data.
- [Install, check, update and remove](docs/install.md): the setup, `doctor`, `repair`, `update` and the error codes.
- [Tutorial](docs/tutorial.md): diagnose a drop step by step.
- [Prompt library](docs/prompts.md): prompts to paste into your agent.
- [Use it with an AI agent](docs/agents.md): any coding agent, agent skills, the MCP server or a local agent.
- [Credentials](docs/credentials.md): Google access for each path, step by step.
- [Questions it answers](docs/questions.md): look up a question and get the command.
- [Ways to run it](docs/ways-to-run.md): local database, BigQuery with the CLI or through MCP, the toolkit's own MCP
  server and local models.
- [All docs](docs/README.md).

## What you get

- A local SQLite database with the same table and column names as Google's BigQuery export.
- Python scripts to pull your data from the Search Console API or the BigQuery bulk export.
- SQL reports for the whole site and for individual pages, which run on SQLite and BigQuery.
- A [dashboard](docs/dashboard.md) that runs on your own machine, for the whole site, one page or one search.
- [Tools on the website](https://heliacon.github.io/web-data-toolkit/tools/search-console-csv-analyser/) that read a Search Console export in your browser, with nothing to install and nothing uploaded.
- Instructions for AI coding agents in [AGENTS.md](AGENTS.md).
- Installation scripts for macOS, Linux and Windows.
- Source code under the MIT licence.

## How it works

```mermaid
sequenceDiagram
    autonumber
    participant You as You or an agent
    participant TK as Toolkit
    participant Pull as Pull scripts
    participant DB as SQLite database
    participant API as Search Console API
    participant BQ as BigQuery bulk export
    You->>Pull: Pull the data
    Pull->>API: Request daily rows (up to 16 months)
    API-->>Pull: Clicks, impressions, CTR, position
    Pull->>BQ: Read the export tables
    BQ-->>Pull: Daily rows
    Pull->>DB: Store them under the export's table names
    You->>TK: Ask a question, by command or MCP server
    loop Each report in the playbook
        alt engine sqlite
            TK->>DB: Run the SQL
            DB-->>TK: Rows
        else engine bigquery
            TK->>BQ: Run the same SQL on the export
            BQ-->>TK: Rows
        end
    end
    TK-->>You: Findings with sources and limits, report.html with charts
    You->>TK: dashboard --serve
    TK->>DB: Rebuild the latest 28 days when opened (or BigQuery)
    TK-->>You: Dashboard on 127.0.0.1
```

The pull scripts write the same table and column names as the BigQuery
bulk export (`searchdata_site_impression` and `searchdata_url_impression`).
That means the reports in `queries/` work on both, with two changes for BigQuery:

- The table name gets the project and dataset prefix, for example
  `project.dataset.searchdata_url_impression`.
- The date functions change in the trend reports: `strftime` becomes `FORMAT_DATE`
  and the weekly reports use `DATE_TRUNC`. Each of those reports
  has a comment with the exact change.

Use the API script to backfill up to 16 months of history.
If you've got the bulk export set up then run the BigQuery script regularly as well.

Both scripts write to the same tables. If a day comes from both then the BigQuery data is the one that's kept, because the bulk export is usually more complete than the API.
A small `import_log` table records which source wrote each day.
`basic_check.py` shows the mix and any days with no data.

## Credentials

Put your Google credentials in the `GSC-setup` folder:

- `service_account.json` for the service account method, or
- `client_secret.json` for the OAuth method.

Git ignores these, along with `token.json` and any `*.db` files, so they shouldn't end up in your commits.

## Your data

The pull scripts write to `GSC-setup/gsc.db` on your own machine and the dashboard runs there too. The bulk export stays in your own
BigQuery project, and the results of your reports are saved on your computer in `runs/`.

For everything in this README the toolkit calls Google for your data, for BigQuery reports and for the dates of its updates. The index check also reads the sitemaps on your own
site and sends the addresses of the pages it checks to Google, and `agent_check` sends made-up sample data to the model you name. Each script in `GSC-setup/`
says at the top which service it calls.

If you give an agent with a hosted model access to your data then what it reads goes to the company that runs the model. Use a
[local model](docs/agents.md#4-local-agents) if it has to stay on your machine. A file from `pack` only leaves when you share it, and
[alert messages](docs/search-console-alerts.md#send-a-message) are off until you add a webhook. They only have counts in them.

Git ignores the database, the credential files (`client_secret.json`, `service_account.json`, `credentials.json`, `token.json`),
`.env` files and data exports (`*.csv`, `*.tsv`, `*.xlsx`, `*.parquet`).

The scripts only need to read:

- For the API, the sign-in asks for `webmasters.readonly` and your Google account has to be a user of the property.
- For BigQuery, give the service account **BigQuery Data Viewer** on the export dataset and **BigQuery Job User** on the project.

## Get the data

1. Open `GSC-setup/basic_gsc_pull.py` (API) or `GSC-setup/basic_big_query_pull.py`
   (BigQuery). Set the dates and `SITE_URL`, the property, at the top. For OAuth, also set
   `AUTH_METHOD = "oauth"`. The default is `"service_account"`. For BigQuery,
   also set `PROJECT` and `DATASET`. The BigQuery script stops with an error if the export
   holds a different property.
2. Run a pull, then check the result:

   ```
   source .venv/bin/activate      # Windows: .\.venv\Scripts\Activate.ps1
   cd GSC-setup
   python basic_gsc_pull.py       # the API backfill
   python basic_check.py          # a summary of the database
   ```

3. If you want your [AI Overviews and AI Mode share](docs/ai-search.md), run `python basic_ai_pull.py` as well.

## Run the reports

Each report in `queries/` has placeholders at the top, so change those to your own before you run it:

- `site_url` the property, for example `sc-domain:example.com`.
- The date range.
- For page-level reports, the `url` pattern, for example
  `https://example.com/blog/%`.

### On the local copy

Run a report against the local database with the `sqlite3` tool:

```
sqlite3 GSC-setup/gsc.db < queries/site/site_overview.sql
```

### Directly in BigQuery

If you have the bulk export you don't need a local copy at all.

1. Open the BigQuery console in the project that holds the export. The export dataset is `searchconsole`
   unless you named it differently.
2. Paste the report and make two changes:
   - Give the table its full name in backticks:
     `` `your-project.searchconsole.searchdata_site_impression` ``
     (or `searchdata_url_impression` for page-level reports).
   - In the trend reports only, change the date function to `FORMAT_DATE`, or `DATE_TRUNC` for weekly. Each
     trend report has a comment with the exact change.
3. Keep the `data_date` filter, because BigQuery charges for what a query reads. It shows you how much before you run it.

To run a report from the command line with the `bq` tool:

```
grep -v '^ *--' queries/site/site_overview.sql \
  | sed -E 's/(searchdata_[a-z_]+)/`your-project.searchconsole.\1`/' \
  | bq query --use_legacy_sql=false
```

The `grep` takes out the comments because `bq` can mistake a line that starts with `--` for a flag.

`url_appearance_breakdown` runs in BigQuery only, because the local copy does not keep the search-appearance
columns.

## The reports

Site-level reports read `searchdata_site_impression`. Page-level reports read
`searchdata_url_impression`.

### Site-level (`queries/site/`)

| Report | What it shows |
|---|---|
| `site_overview` | The headline totals for a date range. |
| `site_top_queries` | The top queries by clicks. |
| `site_query_movers` | The queries with the largest rise or fall in clicks between two periods. |
| `site_ctr_opportunities` | The page-one queries with many impressions and a low CTR. |
| `site_striking_distance` | The queries at an average position of more than 10, up to 20, with many impressions. |
| `site_position_buckets` | The count of queries in each ranking band, with a band of its own for the ones without a known position. |
| `site_search_type_breakdown` | The totals for each search type. |
| `site_device_breakdown` | The totals for each device. |
| `site_country_breakdown` | The totals for each country. |
| `trends/site_trend_daily` | The daily totals with a 7-day moving average. |
| `trends/site_trend_weekly` | The weekly totals, for weeks that start on Monday. |
| `trends/site_trend_monthly` | The monthly totals. |
| `trends/site_trend_yearly` | The yearly totals. |
| `comparisons/site_compare_wow` | Week over week totals. |
| `comparisons/site_compare_mom` | Month over month totals. |
| `comparisons/site_compare_yoy` | Year over year totals, for equal-length periods. |
| `comparisons/site_new_lost_queries` | The queries that went from no clicks to clicks (new), or from clicks to no clicks (lost), between two periods. |

### Page-level (`queries/url/`)

| Report | What it shows |
|---|---|
| `url_top_pages` | The top pages by clicks. |
| `url_queries_for_url` | The queries that bring traffic to a page or a folder. |
| `url_page_query_pairs` | The top page and query pairs by clicks. |
| `url_page_movers` | The pages with the largest rise or fall in clicks between two periods. |
| `url_striking_distance` | The page and query pairs at an average position of more than 10, up to 20, with many impressions. |
| `url_shared_queries` | The queries for which Google showed more than one of your pages. Look at the pages before you call it cannibalisation. |
| `url_discover_pages` | The Discover and Google News data for each page. |
| `url_device_breakdown` | The totals for each device for a page or a folder. |
| `url_country_breakdown` | The totals for each country for a page or a folder. |
| `url_appearance_breakdown` | The clicks and impressions for each search appearance. BigQuery only, see below. |
| `trends/url_trend_daily` | The daily totals for a page or a folder with a 7-day moving average. |
| `trends/url_trend_weekly` | The weekly totals for a page or a folder, for weeks that start on Monday. |
| `trends/url_trend_monthly` | The monthly totals for a page or a folder. |
| `trends/url_trend_yearly` | The yearly totals for a page or a folder. |
| `trends/url_footprint_trend` | The number of different queries and pages for each month, with complete clicks and impressions. |
| `comparisons/url_compare_wow` | Week over week totals for a page or a folder. |
| `comparisons/url_compare_mom` | Month over month totals for a page or a folder. |
| `comparisons/url_compare_yoy` | Year over year totals for a page or a folder, for equal-length periods. |
| `comparisons/url_new_lost_pages` | The pages that went from no clicks to clicks (new), or from clicks to no clicks (lost), between two periods. |

Each `avg_position` is for the impressions with a known position, and `position_known_pct` says how many of them that is. In web search data that's normally 100.
The reports that compare two periods have `days_now` and `days_prev`, the days with data in each one. A period without any gives no ranking, and `note` says which one it is.

## Things to know about the data

- You won't get everything from the API because it leaves out anonymised queries and only returns the top rows.
- The bulk export is much more complete, although Google still filters it for privacy.
- If you fill in the history from the API and then move to BigQuery, the numbers will step up on the day you switch.
- The site and page tables count differently, so don't swap one for the other when you work out impressions, CTR or position.

## Layout

```
AGENTS.md       step-by-step instructions for a coding agent
RUNBOOK.md      copy-paste commands for running the analyses yourself
docs/           quick start, tutorial on the demo data, prompt library
toolkit/        playbooks, named reports, the runner, the page renderer and the demo data (SQLite or BigQuery)
skills/         portable skills: search-console-data, gsc-analysis, seo-diagnosis, search-stats, search-charts
kb/             knowledge base for agents: glossary, worked example, mistakes
GSC-setup/      the pull scripts, the import log and the check script
tests/          regression tests on synthetic data
site/           builds the documentation website from the files above
queries/site/   site-level reports (trends/ and comparisons/ inside)
queries/url/    page-level reports (trends/ and comparisons/ inside)
setup.sh        installer for macOS and Linux
setup.ps1       installer for Windows
requirements.txt the Python packages
```

## The analysis toolkit

The SQL reports only give you the numbers, so `toolkit/` has **playbooks** to help work out what happened. Each one runs several reports in the same order every time and gives you a list of findings with their sources and limits.

```
cp toolkit/config.example.json toolkit/config.json      # fill in once per site (gitignored)
python3 -m toolkit.run playbooks                         # the questions each playbook answers
python3 -m toolkit.run ask traffic_change --start 2026-11-03 --end 2026-11-30
python3 -m toolkit.run render runs/<folder>              # report.html with charts, tables and chart data
python3 -m toolkit.run dashboard --serve                 # the latest numbers at http://127.0.0.1:8765/
```

To try these on the demo data first, run `python3 -m toolkit.demo` and add `--config demo/config.json` to each one.

| Playbook | Answers |
|---|---|
| `diagnose` | Is the change real, where is it and when did it start? |
| `traffic_change` | Why did clicks go up or down? Splits it by brand, segment, impressions and click rate, then looks at reach, odd days, Google updates and last year |
| `update_impact` | Did anything change during a Google update that wasn't already changing before it? |
| `yoy_health` | How are we doing against the same weekdays last year? Is it seasonal? |
| `visibility` | Are we showing up for fewer pages and searches? |
| `explain_metrics` | [Why are impressions up but clicks down?](docs/metrics-that-disagree.md) The evidence for and against each explanation when the numbers disagree |
| `content_audit` | [What should we do with each page?](docs/content-audit.md) Sorts every page by what the data says, with the reason |
| `migration` | [Did the move to new addresses work?](docs/site-migration.md) Clicks and searches kept, weeks to recover and where Google went from the old addresses |
| `monthly_report` | [What goes in this month's report?](docs/monthly-seo-report.md) Clicks against the days before and last year, winners, losers and what to look at next |
| `opportunities` | [Which pages should we work on first?](docs/pages-to-work-on.md) One list with the extra clicks a month, the queries and what to check next |

The named reports behind them (`python3 -m toolkit.run list`) run on their own too: `overview` (cross-checks both
tables), `contribution`, `query_classes`, `ctr_drivers` (click-rate change split into position mix and click rate at
the same position), `reach`, `page_lifecycle`, `outlier_days`, `outlier_drivers`, `weekly`, `update_windows`,
`update_drivers` (movers inside each update window, with a control period before it), `yoy_monthly`, `seasonality`,
`brand_helper`, `devices`, `countries` and `appearance` (change by search appearance). `appearance` runs on BigQuery
only and its rows overlap. It reads the export's `is_*` columns as they are on the day, so new appearance types are
included without a code change.

These are for [AI Overviews and AI Mode](docs/ai-search.md). Google's AI figures aren't in the bulk export, so run
`GSC-setup/basic_ai_pull.py` to get them from the API:

| Report | Answers |
|---|---|
| `ai_share` | How much of your traffic is AI each week? |
| `ai_share_movers` | Which pages, countries and devices did the AI share move on? |
| `ai_groups` | Which kinds of page do best in AI search? |
| `ai_and_clicks` | Did click rate fall where AI's share grew? |
| `conversational_share` | How many of your queries are worded like a conversation? |
| `conversational_queries` | Which queries matched? |
| `ai_signal_check` | Which kinds of query really are AI searches on your site? |

`sites` puts [all your sites on one page](docs/monthly-seo-report.md#see-all-your-sites-on-one-page) and `alerts` [tells you when something falls](docs/search-console-alerts.md).

To [test a change on some of your pages](docs/page-tests.md), let `test new` pick them or put them into groups yourself, and run `test`. `pages` gives you one row for
each page with [any other data you have joined to it by URL](docs/join-page-data.md).

Some questions need more than two periods next to each other:

| Report | Answers |
|---|---|
| `ctr_curve` and `ctr_gap` | [What click rate does each position get here and which pages fall short of it?](docs/ctr-by-position.md) |
| `query_cohorts` | [Did the searches you had change, or did others come and go?](docs/metrics-that-disagree.md#see-what-each-group-did) |
| `same_on_devices` | [Did phone and desktop move differently on the same searches?](docs/metrics-that-disagree.md#when-only-one-device-falls) |
| `near_page_one` | [Which queries are just off page one and what would they bring around position 8?](docs/ctr-by-position.md#find-queries-just-off-page-one) |
| `page_queries` | Which queries bring each page its clicks? |
| `fading_pages` | [Which pages have been losing clicks for months?](docs/content-decay.md) |
| `traffic_scenarios` | [How many more clicks could better positions or click rates bring?](docs/traffic-scenarios.md) |
| `ranking_bands` and `ranking_changes` | [How many searches are in the top 3 and 10, and which came in or dropped out?](docs/ranking-history.md) |
| `page_expected`, `page_competing` and `page_index` | [How is this page doing, and which of your others compete with it?](docs/dashboard.md#open-one-page) |
| `query_related` | [Which other searches show the same pages?](docs/dashboard.md#open-one-search) |
| `page_list` | [What does the data say about every page you have?](docs/content-audit.md#see-everything-about-every-page) |
| `content_gaps` | [Which growing topics have no clear page?](docs/content-gaps.md) |
| `internal_links` and `orphan_pages` | [Which pages could link to this one, and which have no links at all?](docs/internal-links.md) |
| `moved_pages` and `moved_weeks` | [What did each page keep after a migration, and when did it come back?](docs/site-migration.md) |
| `moved_index` | [Where did Google go from each old address?](docs/site-migration.md#check-the-redirects) |
| `update_recovery` | [How much came back after each Google update?](docs/google-update-recovery.md) |
| `where_it_changed` | [Did one country or device change on the same searches?](docs/metrics-that-disagree.md#when-only-one-country-falls) |
| `wrong_page` | [Does Google show the page you want for each search?](docs/wrong-page-ranking.md) |
| `analytics_compare` | [Which pages don't match GA4, and why?](docs/search-console-vs-ga4.md) |
| `page_value` | [What did each page cost and bring in?](docs/content-roi.md) |
| `ai_visits` | [How many visits come from ChatGPT, Perplexity and the others?](docs/chatgpt-traffic.md) |
| `seasonal_calendar` | [When does each topic start to rise?](docs/seasonal-calendar.md) |
| `query_ranking` | [Where do the searches on your watchlist rank each week?](docs/ranking-history.md#watch-the-searches-that-matter) |
| `page_switching` | [Which queries keep swapping between two pages?](docs/keyword-cannibalisation.md) |
| `new_pages` | [How long do new pages take to get traffic?](docs/new-content.md) |
| `forecast` | [What should we expect next month?](docs/traffic-forecast.md) |
| `topics` and `query_types` | [What do people search for and what's growing?](docs/query-topics-and-types.md) |
| `rising_topics` and `query_type_searches` | [Which topics keep growing, and which searches are behind each type?](docs/query-topics-and-types.md#find-topics-that-are-taking-off) |
| `index_status` | [Which pages aren't indexed?](docs/index-status.md) Run `GSC-setup/basic_index_check.py` first |
| `index_changes` and `sitemap_gaps` | [Which pages dropped out of the index, and which in your sitemap have no impressions?](docs/index-status.md#see-what-changed-between-checks) Run it every week |
| `coverage` | [How much do the query reports leave out?](docs/anonymised-queries.md) Run `GSC-setup/basic_totals.py` first |

Other commands:

- `sqlfile` runs a standard `queries/` report with the property filled in and the SQLite date functions translated
  for BigQuery.
- `record` and `check` keep known periods and flag changed totals.
- `pack` puts a run's results and the reporting rules in one Markdown file to upload to a chat app.
- `toolkit/mcp_server.py` gives an MCP client the read-only commands as tools. See
  [ways to run it](docs/ways-to-run.md).
- `refresh` runs the standard set on the latest data and lists the changes since the last refresh. With
  `--alert-drop`, it alerts at your threshold.
- `portfolio` runs one report across several sites' configs.
- `event add` keeps the site timeline.
- `python3 -m toolkit.doctor` checks the installation, `toolkit.repair` repairs it and `toolkit.update` brings it up to date. See
  [the install guide](docs/install.md#check-it).
- `events sync` checks Google update dates against the Search Status Dashboard.
- `ask --estimate` gives a playbook's BigQuery size before it runs.

`RUNBOOK.md` has a block to copy and paste for each of these if you're not using an agent.

It always works the same way:

- One search type at a time, which is `WEB` unless you change it.
- Per-day values over the days with data.
- Year over year 364 days back, so weekdays match.
- Outlier days stay in unless you name them.
- Anonymised queries stay in the totals on BigQuery. A local copy from the API doesn't have them, and `run coverage` says how many clicks that is.
- Google updates are reported as timing and never as the cause.

On BigQuery it dry-runs every query, stops above `cost_limit_gb` (default 20GB) and sets BigQuery's own byte cap. Each run is saved in `runs/` (gitignored).

### Skills and knowledge base for agents

These teach an agent how to work with the data and you can use them without the rest of the toolkit:

| Skill | Holds |
|---|---|
| `search-console-data` | What the numbers count and why totals differ |
| `gsc-analysis` | Which playbook or report to run |
| `seo-diagnosis` | What can cause a change and how to check |
| `search-stats` | How to tell a real change from the usual ups and downs |
| `search-charts` | Which chart to use |

To use them in Claude Code, link or copy each folder into `~/.claude/skills/`. Codex, Cursor, OpenCode, Goose and Gemini CLI read `~/.agents/skills/`. `kb/` has
a glossary, a worked example with a good and a bad answer and the mistakes to avoid.

## Tests

The tests check that the numbers are what they're meant to be as well as that the SQL runs. They use synthetic data and only need
Python:

```
python3 -m unittest discover tests
```

## Why this exists

You probably don't need another MCP server or SEO tool to give an AI agent your Search Console data. If it's in a normal database with the SQL already written, the agent can run that and doesn't have to work out how to calculate average position every time you ask.

You also get to keep your history for longer than Google does, change the reports however you like and swap agents without starting again. If you decide to stop using agents tomorrow then it's all still useful.

You don't need to use all of it, so if you only want the SQL then just take that.

## Author

Created and maintained by [**Pete Dainty**](https://heliacon.com/pete-dainty/), software developer, search engine architect and independent technical SEO researcher.

Former Senior Director, Search Architect at eBay and Global Head of SEO at eBay and Hotels.com (Expedia Group). Named co-inventor on two US patents covering network address management and URL standardisation technology.

[![ORCID](https://img.shields.io/badge/ORCID-0009--0009--1796--5064-A6CE39?logo=orcid&logoColor=white)](https://orcid.org/0009-0009-1796-5064)

### Further reading

- [Web Data Toolkit on Heliacon](https://heliacon.com/work/web-data-toolkit/): the project page, with the rest of my work.
- [Welcome to my free all-you-can-eat SQL buffet for Google Search Console](https://medium.com/@petedainty/welcome-to-my-free-all-you-can-eat-sql-buffet-for-google-search-console-4e4ee981d1d5): the article that goes with this toolkit.
- [Three Ways to Connect AI Agents to Google Search Console Data](https://medium.com/@petedainty/three-ways-to-give-your-ai-agent-google-search-console-data-5b25c04136e7): the trade-offs between MCP servers, BigQuery and a local database.
- [Medium: research and articles](https://medium.com/@petedainty/about)
- [LinkedIn: professional background](https://www.linkedin.com/in/petedainty/)
- [GitHub: software and research projects](https://github.com/heliacon)

## Citation

If you use the Web Data Toolkit in research, articles, presentations or software, please cite it.
[CITATION.cff](CITATION.cff) has the citation metadata.

The first version was called Search Console Stack. Its v1.0.0 is archived at [10.5281/zenodo.25272716](https://doi.org/10.5281/zenodo.25272716), and that DOI is
for that version only.

## Licence

MIT. See [LICENSE](LICENSE).
