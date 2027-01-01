# Runbook: command reference

Open a terminal in the repository, copy a block and change the dates. A block without a label works on both engines: your local database (`GSC-setup/gsc.db`) and
the BigQuery export. The others say **Local** or **BigQuery** above them.

## Once per site: the config

```
cp toolkit/config.example.json toolkit/config.json
```

Then fill these in:

| Field | Set it to |
|---|---|
| `site_url` | the property as it appears in the data, such as `sc-domain:example.com` |
| `host` | for example `www.example.com` |
| `sqlite_db` | `GSC-setup/gsc.db` (the local copy) |
| `query_classes.brand_regex` | your brand name and variants, for example `acme\|acmee\|acme shop` (case is ignored) |
| `segments.patterns` | URL patterns for your page types (the defaults group pages by URL depth) |
| `engine` | `sqlite` (local) or `bigquery`, with `project` and `dataset` |

Check it works by comparing four weeks with the four before:

```
python3 -m toolkit.run run overview \
  --start 2026-11-03 --end 2026-11-30
```

You should get a note that says `cross-check ... - ok`, which means that clicks in the two Search Console tables are no more than 1% apart. Check
that the property and the dates are the ones you want as well. If it doesn't say `ok`, look at [the first step of the
tutorial](docs/tutorial.md#step-1-check-the-data) before you use any numbers.

## Answer a question

Each of these prints its answer and saves it under `runs/`. The `ask` ones start with a short summary.

### An explanation of a change

**Why did clicks drop (or rise)?**
```
python3 -m toolkit.run ask traffic_change \
  --start 2026-11-03 --end 2026-11-30
```
Add `--compare yoy` to compare with the same weeks last year.

**Why are impressions up but clicks down?** It also works when [position or CTR goes one way and clicks go the other](docs/metrics-that-disagree.md).
```
python3 -m toolkit.run ask explain_metrics \
  --start 2026-11-02 --end 2026-11-29
```

**Did a Google update hit us?** Start your dates a few weeks before the update.
```
python3 -m toolkit.run ask update_impact \
  --start 2026-10-01 --end 2026-11-30
```

**Did we recover after a Google update?** Start [before the update](docs/google-update-recovery.md) and end on your latest day.
```
python3 -m toolkit.run run update_recovery \
  --start 2026-05-01 --end 2026-11-29
```

**How are we doing against last year? Is it seasonal?**
```
python3 -m toolkit.run ask yoy_health \
  --start 2026-09-01 --end 2026-11-30
```

**Are we showing for fewer pages or searches?**
```
python3 -m toolkit.run ask visibility \
  --start 2026-11-03 --end 2026-11-30
```

**Why did click rate fall: ranking or presentation?**
```
python3 -m toolkit.run run ctr_drivers \
  --start 2026-11-03 --end 2026-11-30
```

**What happened on one day?**
```
python3 -m toolkit.run run outlier_days \
  --start 2026-11-01 --end 2026-11-30
python3 -m toolkit.run run outlier_drivers \
  --start 2026-11-01 --end 2026-11-30 --day 2026-11-14
```

**Did our migration work?** Start on the first day after the move. The file has the [old and new addresses](docs/site-migration.md).
```
python3 -m toolkit.run ask migration \
  --start 2026-10-05 --end 2026-11-29 --file moves.csv
```

### A list of pages or searches

**Which pages should we work on first?** Use the latest 28 days and [don't add the estimates up](docs/pages-to-work-on.md).
```
python3 -m toolkit.run ask opportunities \
  --start 2026-11-02 --end 2026-11-29
```

**What should we do with each page?** Add a sitemap or a list from your CMS with [`--file`](docs/content-audit.md).
```
python3 -m toolkit.run ask content_audit \
  --start 2026-11-02 --end 2026-11-29 --file pages.csv
```

**Which queries are just off page one?**
```
python3 -m toolkit.run run near_page_one \
  --start 2026-11-02 --end 2026-11-29
```

**Which pages could link to this one?** `--file` with a crawl leaves out [the links you have](docs/internal-links.md).
```
python3 -m toolkit.run run internal_links \
  --start 2026-11-02 --end 2026-11-29 --page https://www.example.com/a/
```

**What should we write about, and when?** The calendar needs [two full years](docs/seasonal-calendar.md).
```
python3 -m toolkit.run run content_gaps \
  --start 2026-11-02 --end 2026-11-29
python3 -m toolkit.run run seasonal_calendar \
  --start 2026-11-02 --end 2026-11-29
```

### A trend or an estimate

**How do our rankings move?** Put the searches you care about in `watchlist` in your config first ([guide](docs/ranking-history.md)).
```
python3 -m toolkit.run run ranking_bands \
  --start 2026-06-01 --end 2026-11-29
python3 -m toolkit.run run query_ranking \
  --start 2026-06-01 --end 2026-11-29 --device MOBILE
```

**What could better rankings bring?** Each scenario has a low and a high figure ([guide](docs/traffic-scenarios.md)).
```
python3 -m toolkit.run run traffic_scenarios \
  --start 2026-11-02 --end 2026-11-29
```

**How much of our traffic is AI Overviews and AI Mode?** **Local**, because the export doesn't have these figures. They start on 18 May 2026 and you have to
[pull them first](docs/ai-search.md#get-the-generative-ai-data-from-the-api).
```
python3 -m toolkit.run run ai_share \
  --start 2026-05-18 --end 2026-11-29
python3 -m toolkit.run run ai_share_movers \
  --start 2026-10-12 --end 2026-11-08
```

**Are searches getting more conversational?** The second command shows the queries it matched.
```
python3 -m toolkit.run run conversational_share \
  --start 2026-05-18 --end 2026-11-29
python3 -m toolkit.run run conversational_queries \
  --start 2026-10-12 --end 2026-11-08
```

### Index status and rich results

**Which of our pages are indexed?** **Local**, because the export doesn't have it. [Run the check](docs/index-status.md) first.
```
python3 -m toolkit.run run index_status \
  --start 2026-11-02 --end 2026-11-29
```

**Did we lose a type of rich result?** **BigQuery**, because the API pull doesn't save it.
```
python3 -m toolkit.run run appearance \
  --start 2026-11-02 --end 2026-11-29
```

### A report to send

**What goes in the monthly report?** You get [a page, the text and a CSV file](docs/monthly-seo-report.md).
```
python3 -m toolkit.run ask monthly_report --month 2026-11
```

### A check of your config

**Is the brand pattern missing variants?**
```
python3 -m toolkit.run run brand_helper \
  --start 2026-11-01 --end 2026-11-30
```

`python3 -m toolkit.run list` shows every report and `python3 -m toolkit.run playbooks` shows every playbook.

## The dashboard

```
python3 -m toolkit.run dashboard --serve
```

Open http://127.0.0.1:8765/ in a browser. You'll see the latest 28 days against the 28 before: the totals, the daily chart, what
drove the change and the pages and queries that went up or down the most.

It reads your local database again when you refresh the page, at most every 30 seconds. On BigQuery it only rebuilds once an hour
because you pay for those queries. The button at the bottom right rebuilds it straight away, although BigQuery makes you wait 5
minutes between goes. If a rebuild fails you'll see why, along with the last version that worked.

Only your own machine can open it. Ctrl+C stops it, or `kill` with the process ID if it's in the background.

Leave out `--serve` and you get a `dashboard.html` file. You can add `--start` and `--end` to pick the dates or point it at a run
you've already done with `python3 -m toolkit.run dashboard runs/<folder>`.

It can show one part of the site, one page or one search too ([guide](docs/dashboard.md)).

## Make a page with charts

```
python3 -m toolkit.run render runs/<the folder printed above>
```

Then open `report.html` from that folder.

## Take the results to a chat app

```
python3 -m toolkit.run pack runs/<the folder printed above> --redact-queries
```

Upload `PACK-redacted.md` from that folder. It has the results and the rules for reporting them, while your database stays where it
is. Leave out `--redact-queries` if you don't mind the queries being in there.

## Catch numbers that change later

Save a period that ended at least a week ago, then check it before you report anything new:
```
python3 -m toolkit.run record \
  --start 2026-10-01 --end 2026-10-31 --label "October"
python3 -m toolkit.run check
```

It exits with code 3 when a period changed. `NOT MEASURED` and code 1 mean that there was no data to compare, so it isn't an all clear.

Keep a note of releases, migrations and template changes:
```
python3 -m toolkit.run event add \
  --date 2026-11-05 --what "new product template"
```

Compare your Google update dates with the Search Status Dashboard, then save them if you're happy:
```
python3 -m toolkit.run events sync
python3 -m toolkit.run events sync --write
```

## A weekly routine with an alert

This runs the standard reports on the latest 28 days and tells you what's changed since last time. With `--alert-drop 20` it also
writes an alert and exits with code 3 if clicks per day on any segment fall by 20% or more:
```
python3 -m toolkit.run refresh \
  --days 28 --alert-drop 20
```

If it couldn't check anything, because there are no clicks in the weeks before or too few days to tell a fall from chance, it says
so in the summary and exits with code 1.

This doesn't get new data and it doesn't tell you when there's an alert. For both, use [the script in the alerts guide](docs/search-console-alerts.md#run-it-every-day-and-get-told).
To run only this every Monday at 08:00, add this line to `crontab -e`:
```
0 8 * * 1 cd /path/to/web-data-toolkit && python3 -m toolkit.run refresh --days 28 --alert-drop 20
```

## Several sites at once

This makes [one page for all of them](docs/monthly-seo-report.md#see-all-your-sites-on-one-page) with a dashboard for each:
```
python3 -m toolkit.run sites --configs configs
```

To run one report for each site, put their configs in one folder, such as `configs/`:
```
python3 -m toolkit.run portfolio overview \
  --configs configs \
  --start 2026-11-03 --end 2026-11-30
```
The first line says how many of the sites were measured, and a `CHECK` note names each config that failed. The folder has the SQL of each
site in its own file, and `sites` in `manifest.json` says which file is whose.

## BigQuery

**BigQuery** only. Set `"engine": "bigquery"`, `project` and `dataset` in the config and sign in once with `gcloud auth login`. After that the commands
are the same. Each query gets a dry run first and won't go over `cost_limit_gb`, which is 20GB by default. To see how much a
playbook would read:
```
python3 -m toolkit.run ask traffic_change \
  --start 2026-11-03 --end 2026-11-30 --estimate
```

## SQL to paste yourself

This prints the SQL for a report with your config filled in, so you can paste it into `sqlite3` or the BigQuery console:
```
python3 -m toolkit.run sql contribution \
  --start 2026-11-03 --end 2026-11-30
```
Add `--engine bigquery` for the console. You'll get totals for each period (`now` and `prev`), while `run` also works out the
per-day values and shares. For the reports in `queries/`, use `sqlfile`, which fills in your property and the BigQuery date functions:
```
python3 -m toolkit.run sqlfile queries/site/site_overview.sql
```
The file has its own dates and search type, so `--start`, `--exclude` and the other report options don't work here. Replace the dates with `--set`:
```
python3 -m toolkit.run sqlfile queries/site/site_overview.sql \
  --set 2026-09-01=2026-11-01 --set 2026-09-30=2026-11-30
```

## History

The API goes back about 16 months and the bulk export starts on the day you set it up. You need three full years to look at
seasonality and there's no way to get the old data back, so it's worth starting to keep it now.

## Watch for changes

`alerts` compares the latest days with the same weekdays in recent weeks, allowing for how those weeks moved last year. It only
bothers you if the fall is at least as big as your threshold and beyond normal variation:
```
python3 -m toolkit.run alerts --end 2026-11-30 --alert-drop 20
```
Add `--also all` for late pulls, pages that dropped out of the index (**Local**) and slow falls. `--notify` [sends you a message](docs/search-console-alerts.md#send-a-message).

`impact` takes each release, test, migration or update on your timeline and compares the days after with the days before:
```
python3 -m toolkit.run impact --start 2026-09-01 --end 2026-11-30
```
`test` compares groups of pages before and after a date, such as the ones you changed against the ones you didn't
([how to set it up](docs/page-tests.md)):
```
python3 -m toolkit.run test <name>
```
`test new` [picks the pages for you](docs/page-tests.md#let-it-pick-the-pages):
```
python3 -m toolkit.run test new --kind titles --start 2026-12-07
```
These use the longest history you have, so start from your first day of data:
```
python3 -m toolkit.run run fading_pages \
  --start 2025-08-04 --end 2026-11-29
python3 -m toolkit.run run forecast \
  --start 2025-08-04 --end 2026-11-29
```
[Content decay](docs/content-decay.md) and [forecasting](docs/traffic-forecast.md) explain the results.

`segment_helper` shows how your URLs are structured and how much of the site your segments cover:
```
python3 -m toolkit.run run segment_helper \
  --start 2026-11-01 --end 2026-11-28
```
