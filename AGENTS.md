# Instructions for coding agents

These are the steps to set up the Web Data Toolkit for a user. Follow them in order.

## Rules you must keep

- **Read-only access.** Use only the access the scripts ask for: Search Console read-only for the API path,
  BigQuery Data Viewer and BigQuery Job User for the BigQuery path. Do not ask for more.
- **No secrets and no data in commits.** Never commit, paste or print the contents of `client_secret.json`,
  `service_account.json`, `credentials.json`, `token.json`, `.env` files, `gsc.db` or any data export. The
  `.gitignore` file excludes them. Do not change it to include them.
- **The user supplies credentials.** Do not create Google credentials, projects or service accounts for the
  user unless they ask you to. Tell them where the file goes and wait for them to put it there.
- **Say where the data goes.** If you run on a hosted model, what you read goes to your provider. Tell the user before you read their
  data for the first time, and offer a local model (`docs/agents.md`) if that is a problem. Or the user can run `ask` and then `pack --redact-queries` without you and
  give you that file. It has no search queries in it, but it does have the page addresses.
- **Keep the data local.** Do not upload `gsc.db`, query results or exports to any service. `pack` writes a file
  for the user to share with an agent that has no data access: the user decides where it goes, never you. Offer
  `--redact-queries`.
- **Ask, do not guess,** for the property, the path and the dates, once the user wants to connect their own data.
- **Do not change the system.** Work in the toolkit's folder. System packages and another Python are the user's choice.

## Step 1: start with sample data

Offer the user this choice first and ask nothing else yet:

- **Try sample data.** It needs no Google account, property, credential or date. This is a complete answer: do step 2, report
  the result and stop.
- **Connect my own data.** Do step 2 as well, so that you both know the install works. Then go on to step 3.

If the user already said which one they want, don't ask again. If they only asked you to install the toolkit, it's the sample data.

## Step 2: install and run the sample

Use a Python 3.10 or later that is already on the computer. Do not change system software, and do not add `--system-packages`
unless the user chose it after you explained it. There is no other question that you can answer for the user with an option.

macOS and Linux:

```
./setup.sh
```

Windows (PowerShell 5.1 or 7):

```
.\setup.ps1
```

If Windows does not allow scripts, use `powershell -ExecutionPolicy Bypass -File .\setup.ps1`. That is for one run only.

The setup shows the Python it found, makes `.venv`, installs and checks the packages in it, and runs the sample. It is safe to run again.
It succeeded only when the exit status is 0 **and** it says `The installation is complete.` If it stops, it gives a code such as
`WDT101` and one step that repairs it. Show the user both. `docs/install.md` has all the codes.

- **`WDT101`**: there is no suitable Python. Explain the options in the message and wait for the user's choice.
- **`WDT102`**: the message names a system package. The user installs it or tells you to.
- For the others follow the repair step. `.venv/bin/python -m toolkit.doctor` checks everything again.

Then tell the user this, and label every figure as sample data:

1. The version in the first line of the output.
2. The diagnosis: clicks fell from 29.3 to 9.0 a day, 10 to 30 November 2026 against the 21 days before. The clearest step is on
   10 November 2026.
3. The SQL report for the same dates: 189 clicks from 3,150 impressions. Without `--set` the file is about September 2026, which
   has 450 clicks from 4,500 impressions. Always give the dates with the figures.
4. Where the SQL files are: `queries/site/` and `queries/url/`.
5. The commands that the setup printed to start, stop and open the dashboard again. Do not open a browser.

The sample data is made up. Never report it as the user's. This demo only has a few queries. To show the user topics, CTR by position,
fading pages, forecasts or page tests on synthetic data, run `python3 site/showcase.py demo/shop`. It prints which config goes with
which guide.

**If the user chose the sample data, stop here.** Say that they can connect their own data later.

The commands from here on use `python3`. Activate the environment first (`source .venv/bin/activate`, Windows
`.\.venv\Scripts\Activate.ps1`, where the command is `python`), because the `python3` that comes with macOS is 3.9.

## Step 3: connect the user's own data

Only when the user chose it. First say what your model provider can see, as in the rules above, and ask whether to go on. Then ask:

1. Which Search Console property? For example `sc-domain:example.com` or `https://www.example.com/`.
2. Which path?
   - **API**: pulls up to about 16 months of history into a local database. It needs no BigQuery.
   - **BigQuery to local**: copies the bulk export into the same local database each day. It needs the Search
     Console bulk export to be set up.
   - **BigQuery only**: runs the reports directly on the export. Nothing is stored locally.
   - Many users do API first (the history), then BigQuery to local each day.
3. Which credential method? OAuth (`client_secret.json`) for the API path, or a service account
   (`service_account.json`) for the API or BigQuery paths.
4. For BigQuery: the Google Cloud project ID and the export dataset name (`searchconsole` by default).
5. Which date range for the first pull?

Ask the user to put their credential file in `GSC-setup/`:

- `client_secret.json` for OAuth, or
- `service_account.json` for a service account.

Confirm the file exists. Do not open it. For OAuth, the first run opens a browser for the user to sign in and
writes `token.json`.

## Step 4: get the data (API and BigQuery-to-local paths)

1. In `GSC-setup/basic_gsc_pull.py` (API), set `SITE_URL`, the dates and `AUTH_METHOD` at the top of the file.
   `AUTH_METHOD` is `"oauth"` for `client_secret.json` or `"service_account"` (the default) for `service_account.json`. In
   `GSC-setup/basic_big_query_pull.py` (BigQuery), set `PROJECT`, `DATASET`, `SITE_URL` (the property the
   export belongs to) and the dates.
2. Run the pull, then the check:

   ```
   source .venv/bin/activate
   cd GSC-setup
   python basic_gsc_pull.py
   python basic_check.py
   ```

   On Windows, activate with `.\.venv\Scripts\Activate.ps1`. Use `basic_big_query_pull.py` for BigQuery.
   For questions about AI Overviews or AI Mode, also run `python basic_ai_pull.py`. It uses the same settings and
   credentials. The BigQuery export does not have this data. See `docs/ai-search.md`.
   `python basic_totals.py` gets the full daily totals for `forecast` and `coverage`. `python basic_index_check.py`
   checks the sitemaps and the index status. It opens the sitemaps on the user's own site and uses up to `MAX_PAGES` of
   the 2,000 inspections a day, so say so first.
3. Report the check's summary to the user: the date range, the row counts and the properties in the database.
   If a table is empty, say so. Do not report success without that summary.

## Step 5: run the reports

Each report in `queries/` has placeholders at the top: `site_url`, the date range and, for page-level reports,
a `url` pattern. Copy the report, replace the placeholders with the user's values, then run it.

On the local copy:

```
sqlite3 GSC-setup/gsc.db < queries/site/site_overview.sql
```

In BigQuery: give the table its full name in backticks, for example
`` `your-project.searchconsole.searchdata_site_impression` ``. In the trend reports, change the date function to
`FORMAT_DATE`, or `DATE_TRUNC` for weekly. Each trend report has a comment with the exact change. Keep the
`data_date` filter, because it limits how much data the query reads. With the `bq` tool:

```
grep -v '^ *--' queries/site/site_overview.sql \
  | sed -E 's/(searchdata_[a-z_]+)/`your-project.searchconsole.\1`/' \
  | bq query --use_legacy_sql=false
```

`url_appearance_breakdown` runs in BigQuery only.

## Step 5b: answer analysis questions with the toolkit

Before the first analysis, read `kb/README.md` (a short reading list: glossary, a worked example, mistakes to avoid,
the answer contract). Before interpreting a change, follow the triage checklist in `skills/seo-diagnosis/SKILL.md`.

Use the toolkit for any question about the data: "why did traffic drop", "brand or non-brand", "did the update hit
us", "how are we doing against last year", "are we showing for fewer pages". Do not write your own SQL for these. The
order of preference is:

1. **A playbook** (`python3 -m toolkit.run playbooks`): a fixed sequence of reports with fixed logic. It writes
   numbered findings with their numbers, sources and limits, so the same question gets the same analysis.
2. **A named report** (`python3 -m toolkit.run list`) when the question is narrower than a playbook.
3. **A standard `queries/` report** through `sqlfile` (it fills in the property and translates the dates for BigQuery).
4. **Custom SQL** only when nothing above fits. Say so to the user at that point, save it under `queries/custom/` with
   a header (question, date, parameters). Keep the same rules: per day, one search type, 364-day year over year.

### Set up the config once (ask the user, do not guess)

Copy `toolkit/config.example.json` to `toolkit/config.json` (it is gitignored), then ask:

1. **Engine:** the local copy (`"engine": "sqlite"`) or BigQuery directly (`"bigquery"`, with `project` and `dataset`).
2. **Property** (`site_url`) exactly as it appears in the data and the **host**, for example `www.example.com`.
3. **Brand pattern** (`query_classes.brand_regex`): the brand name, its variants and common misspellings as one
   regular expression. Matching ignores case. Without it, brand queries count as non-brand (the playbooks say so).
4. **Page segments:** show the user the default URL-depth patterns and ask which URL patterns match their page types
   (for example `/blog/`, `/product/`, `/category/`). Segments apply in order. The first match wins.
5. **Site events and known breaks:** migrations, redesigns, launches, tracking changes, with dates (`site_events`,
   `known_breaks`). They label trends and appear in the limits.
6. **Search type** (default `WEB`) and the **cost limit** on BigQuery (`cost_limit_gb`, default 20).

Then run `python3 -m toolkit.run run overview --start <28 days ago> --end <latest day>` and check the cross-check note
says `ok`. Record a **closed** known period for later checks, one that ended at least a week ago (the newest days can
still change): `python3 -m toolkit.run record --start ... --end ... --label ...`.

### Route the question to a playbook

The full map from a question to a command is `docs/questions.md`. The rows below are the common questions.

| The user asks | Run |
|---|---|
| Is this change real? When did it start? Where exactly did we lose? | `ask diagnose --start --end` (tests each level; goes deeper only where the change is real) |
| Why did clicks drop or rise? What drove the change? What happened last month? | `ask traffic_change --start --end` (add `--compare yoy` for against last year) |
| Why are impressions up but clicks down? Why did position or CTR improve while clicks fell? Why is mobile down and desktop not? | `ask explain_metrics --start --end` (add `--compare yoy` for against last year). Give the evidence against each explanation too ([guide](docs/metrics-that-disagree.md)) |
| Which pages should we work on first? Where are the quick wins? | `ask opportunities --start --end` with the latest 28 days. It reads further back by itself. Never add up the estimates ([guide](docs/pages-to-work-on.md)) |
| Which queries are just off page one? | `run near_page_one --start --end` ([guide](docs/ctr-by-position.md#find-queries-just-off-page-one)) |
| Which pages get fewer clicks than their position should bring? What's our own CTR curve? | `run ctr_gap` and `run ctr_curve` ([guide](docs/ctr-by-position.md)) |
| Which pages are slowly fading? | `run fading_pages` with all your data ([guide](docs/content-decay.md)) |
| How many more clicks could we get if this ranked higher? What is the potential? | `run traffic_scenarios`. Give the low and the high figure, say that impressions are held still and never add the scenarios up ([guide](docs/traffic-scenarios.md)) |
| How do our rankings move over time? Which queries entered or left the top 10? Where does this query rank? | `run ranking_bands`, `run ranking_changes` or `run query_ranking`, with `--device` and `--country` if asked. These are Search Console averages, and a query with no impressions has no known rank ([guide](docs/ranking-history.md)) |
| Are two pages competing for the same query? | `run page_switching` ([guide](docs/keyword-cannibalisation.md)) |
| How long do new pages take to get traffic? | `run new_pages` ([guide](docs/new-content.md)) |
| What traffic should we expect next month? | `run forecast` with all your data ([guide](docs/traffic-forecast.md)) |
| Which topics are growing? What kinds of query do we get? | `run topics` and `run query_types` ([guide](docs/query-topics-and-types.md)) |
| What should we do with each page? Which pages should we update or merge? | `ask content_audit --start --end` with the latest 28 days, and `--file` with a sitemap or CMS list. Give the reason with each page and never say that a page should be deleted ([guide](docs/content-audit.md)) |
| Did our migration work? How much traffic did we keep? | `ask migration --start <first day after the move> --end --file <old and new addresses>` ([guide](docs/site-migration.md)) |
| What goes in the monthly report? | `ask monthly_report --month YYYY-MM`. It's per day, so don't turn it into totals ([guide](docs/monthly-seo-report.md)) |
| How are all our sites doing? | `sites --configs <folder or a,b>` ([guide](docs/monthly-seo-report.md#see-all-your-sites-on-one-page)) |
| Did we recover after a Google update? | `run update_recovery` from before the update to the latest day. Look at `change_before_it_pct` and `last_year_pct` before you name the update ([guide](docs/google-update-recovery.md)) |
| Did it fall in one country or on mobile? | `run where_it_changed` ([guide](docs/metrics-that-disagree.md#when-only-one-country-falls)) |
| Why doesn't Search Console match GA4? | `run analytics_compare --file <GA4 landing page export>` ([guide](docs/search-console-vs-ga4.md)) |
| Why is Google ranking the wrong page? | `run wrong_page --file <searches and the page wanted>` ([guide](docs/wrong-page-ranking.md)) |
| What's the ROI of our content? | `run page_value --file <cost and revenue by page>`. Without a margin it's revenue and not profit ([guide](docs/content-roi.md)) |
| How much traffic comes from ChatGPT or Perplexity? | `run ai_visits --file <GA4 export or server log>`. Say that some visits may be missing, because an app or a browser didn't say where they came from ([guide](docs/chatgpt-traffic.md)) |
| Are AI Overviews taking our clicks? Which content does best in AI search? | `run ai_and_clicks` and `run ai_groups`. Never say that AI caused a fall, because Search Console can't show it ([guide](docs/ai-search.md)) |
| Which topics are taking off? Which questions do people ask? | `run rising_topics` and `run query_type_searches` ([guide](docs/query-topics-and-types.md)) |
| Which pages should we test a change on? | `test new --kind titles --start <day it goes live>`. Show the pages first and only add `--write` when the user agrees ([guide](docs/page-tests.md#let-it-pick-the-pages)) |
| Tell me when something falls | `alerts --alert-drop N --also all`. Never add `--notify` or a webhook unless the user asks for it ([guide](docs/search-console-alerts.md)) |
| What should we write about next? | `run content_gaps`. Say that Search Console only knows searches the site already appeared for ([guide](docs/content-gaps.md)) |
| Which pages should link to this one? Which pages have no links? | `run internal_links --page` and `run orphan_pages`, with `--file` for a crawl. Without one call them candidates ([guide](docs/internal-links.md)) |
| When should we prepare our seasonal content? | `run seasonal_calendar`. It needs two full years ([guide](docs/seasonal-calendar.md)) |
| Which pages dropped out of the index? What's missing from the sitemap? | `run index_changes` and `run sitemap_gaps` after more than one `GSC-setup/basic_index_check.py` ([guide](docs/index-status.md)) |
| Which pages aren't indexed? | `run index_status` after `GSC-setup/basic_index_check.py` ([guide](docs/index-status.md)) |
| Are the sitemaps working? | `GSC-setup/basic_index_check.py` prints the errors and the pages it found in each one |
| How many clicks are missing from the query reports? | `run coverage` after `GSC-setup/basic_totals.py` ([guide](docs/anonymised-queries.md)) |
| Which pages bring sales? | `pages` with a [GA4 export joined by URL](docs/join-page-data.md#join-ga4-sessions-and-key-events) |
| Did the pages we changed do better than the ones we did not? | `test <name>`. The groups are in the config: `docs/page-tests.md`. Give the CHECK note first if there is one, and say `status`: `beyond_chance` is empty when it isn't `ready` or `no plan`, and then there's no verdict to give |
| How do pages compare by something Search Console does not have? | `pages --by <column>` with `page_data` in the config |
| Did a Google update hit us? What changed during the update? | `ask update_impact --start --end` (a range that includes the update and a few weeks before it) |
| How are we doing against last year? Is it seasonal? | `ask yoy_health --start --end` |
| Are we showing for fewer pages or searches? | `ask visibility --start --end` |
| What happened on one day? | `run outlier_drivers --day YYYY-MM-DD --start --end` (the range is the days to compare it with); to find odd days first, `run outlier_days --start --end` |
| Why did click rate fall: ranking or presentation? | `run ctr_drivers --start --end` |
| Did click rate fall because of a device shift or a rich-result change? | `run devices`; `run appearance` (BigQuery only; rows overlap, never add them up) |
| Is the brand pattern right? | `run brand_helper --start --end`; show the user the flagged queries, never change the pattern yourself |
| Are the latest days unusual for this time of year? | `alerts --end <latest day> --alert-drop N` (N is the user's threshold; never pick it yourself) |
| Which URL patterns should the segments use? | `run segment_helper --start --end`; propose patterns, change the config only when the user agrees |

All commands are `python3 -m toolkit.run ...` from the repository root. They read `toolkit/config.json`; add
`--config <file>` for another config. Add `--json` to read results as JSON.
`ask` takes a playbook (`playbooks` lists them). `run` takes a report (`list` lists them). Use the dates the user
gives exactly for the period they ask about. When they name months, start on the first day of the first month.
`update_impact` is the exception: give it the user's period plus a few weeks before the update, and say so.
When a question matches several rows, run `diagnose` or `traffic_change` first, then `update_impact` if a Google
update is part of the question.

### Read and report the results

- `ask` writes `runs/<time>_ask-<playbook>/FINDINGS.md` and `findings.json`: a short summary (`In short`), then
  numbered findings, each with its source report, then the limits. Lead with the summary, then the findings in that
  order. The summary rounds, so take a precise number from the finding. Keep the numbers and units exactly as written.
- If a program needs a number, `findings.json` has each finding's `name` and `figures`. Never take it out of the
  sentence. If a figure is not there, it is in the `result.csv` of the report the finding names.
- Do not compute new percentages, shares or differences from the findings. If the user needs a number the findings do
  not give, run the report that gives it. When a finding gives a figure with and without outlier days, give both.
- Every answer meets the answer contract (`kb/answer-contract.md`): the headline per day with both periods' dates, the
  comparison, the search type and the report or table it came from. The limits sit beside the headline. Figures with
  and without outlier days when the findings give both. Updates as timing, not cause. Numbers only from the findings.
  Checks this data cannot make (page indexing, crawl stats, security issues, manual actions, Google Trends) are listed
  as not checked.
- Give the limits next to the headline, not at the end. Every number carries its dates, search type and source.
- `python3 -m toolkit.run render runs/<folder>` makes `report.html` (charts with tables). Offer it to the user.
- For the latest numbers at a glance, offer `python3 -m toolkit.run dashboard --serve` (a page at http://127.0.0.1:8765/
  that reads the data again when opened; Ctrl+C stops it, and a server you started in the background stops when you
  end its process). Do not open a browser for the user. `dashboard` without
  `--serve` writes `dashboard.html` once. `--page` and `--query` show everything about one page or search.
- `--device`, `--country`, `--brand`, `--group`, `--page` and `--query` work on `dashboard` and on every report that reads the page and
  search tables. Use them instead of your own SQL when somebody asks about one part of the site. The dashboard shows numbers, not findings: answer questions with a playbook.
- `python3 -m toolkit.run pack runs/<folder>` makes `PACK.md`: the results and the reporting rules in one file, for
  the user to upload to a chat app or cloud agent. `--redact-queries` writes `PACK-redacted.md` instead: query text
  replaced by labels and no SQL.
- Before reporting new numbers for a site you have reported on before, run `python3 -m toolkit.run check`. If a known
  period changed (exit code 3), stop and find out why (a re-import, a revised export, a broken pull). `NOT MEASURED`
  (exit code 1) means there was nothing to compare: say so and do not call the data checked.
- For a regular routine, `python3 -m toolkit.run refresh` runs the standard set on the latest data and lists the
  changes since the last refresh. `--alert-drop N` alerts at the user's threshold N. Never pick N yourself.
- Before relying on Google update dates, run `events sync` (read-only) and tell the user about differences. Write
  them with `--write` only when the user agrees. Record site changes the user mentions with `event add`.
- On BigQuery, run `ask <playbook> ... --estimate` first and tell the user the size before running it.
- The user can run everything without you: point them to `RUNBOOK.md`.

### Rules that stop wrong conclusions

- **A test that finds nothing is not proof of no change.** Say that the test cannot tell the change apart from normal day-to-day variation, and
  give the size and the interval.
- A Google update inside the window is **timing, not cause**. Say a cause only after `update_impact` shows which pages
  and queries moved inside the rollout window. Say where the update dates came from.
- **Seasonality needs three comparable years.** With fewer, say it cannot be settled.
- **Outlier days** are excluded only when the user names the cause. Show the figures with and without them (the
  `traffic_change` playbook does this).
- **Impressions versus click rate:** say which part of a click change comes from each (the playbooks split it).
- **Reach:** before saying visibility is unchanged, check `reach`. Flat impressions can hide a shrinking footprint.
- **Known breaks:** Google misreported impressions from 13 May 2025 to 27 April 2026, so impressions, CTR and position in
  those dates are not comparable. Clicks are fine. A second break, in mid-September 2025, is reported by industry and not
  confirmed by Google: say so when you cite it. Reports list the breaks in their dates as CHECK notes. Pass them on.
- If new data contradicts something you said earlier, say what changed and correct it.

## Step 6: hand back

Tell the user:

- where the database is (`GSC-setup/gsc.db`) and the date range it holds
- which reports you ran and where their output is
- the command to refresh the data next time

The list of reports and what each one answers is in the README, under "The reports".
