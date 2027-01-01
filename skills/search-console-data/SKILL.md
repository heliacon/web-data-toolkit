---
name: search-console-data
description: Facts about Google Search Console (GSC) data needed to compute anything correctly from it. Covers organic traffic numbers - clicks, impressions, CTR and average position - in the Search Console UI, the Search Analytics API and the BigQuery bulk export. Tables and columns, aggregation by property vs by page, why chart and table totals differ, average position maths, anonymised queries and filters, search types, Discover and Google News, canonical URLs, preliminary data, row limits and known breaks in the series. Use whenever reading, querying, loading, comparing or explaining Search Console numbers, whatever the tool.
---

# Search Console data: what the numbers are

Choose the site table for property totals and the URL table for page breakdowns. They count impressions differently, so two reports can give
you different totals for the same week.

## Two tables, two aggregations

| | `searchdata_site_impression` | `searchdata_url_impression` |
|---|---|---|
| Counted by | property | page |
| Position column | `sum_top_position` | `sum_position` |
| One result with links to 3 of your pages (7042828) | 1 impression | 3 impressions, one for each page |
| Matches in Search Console (7576553) | the chart, Queries, Countries, Devices and Dates | Pages and Search appearance |

The two impression totals will differ, so say which table a number came from and don't use both in one calculation. Clicks should
be close, so the toolkit warns you when they're more than 1% apart. The 1% is the toolkit's own, because Google doesn't give one.

## Average position

- It's the **topmost** position your link had, averaged over impressions (7042828). A lower number is higher on the page.
- The export stores a sum of positions that start at zero. So the average is `SUM(sum_top_position) / SUM(impressions) + 1` on the
  site table and `SUM(sum_position) / SUM(impressions) + 1` on the URL table (12917991, 12917174).
- Discover and Google News rows have no position, and a row in a local copy can be without one too. Only divide by the impressions that have one,
  or the average comes out too close to 1. The SQL files give `position_known_pct` and the reports a CHECK note when it isn't all of them.
- For example, 10 impressions at position 1 and 30 at position 5 are stored as sums of 0 and 120. That's 120 / 40 + 1 = 4.0, while the plain average of 1 and 5 is 3.
- Don't average a column of averages. The same goes for CTR, which is `SUM(clicks) / SUM(impressions)`.
- Discover and Google News have no position. The API doesn't return one for `discover` or `googleNews` (API reference) and Google
  News doesn't record it (7042828).

## Anonymised queries

Google hides a query when no more than a few dozen people searched for it over two to three months. You still get the clicks in the
chart total (2022 deep dive).

| Fact | Source |
|---|---|
| The query text is a zero-length string | 12917174. 12917991 says zero-length in the `query` field and null in the `is_anonymized_query` description, so handle both: `query IS NULL OR query = ''` |
| Any query filter drops them, so "contains" plus "does not contain" comes to less than the total | 17011259. The 2022 deep dive has an example: 175 + 275 = 450 clicks against a chart total of 550 |
| The UI table and the API have no row for them | 2022 deep dive |
| The chart totals include them unless you filter by query | 17011259 |
| A local database filled from the API doesn't have them, so its totals are lower than the chart | The pull asks for queries |

Keep them in your totals for clicks, impressions and pages, and only drop them when you're counting or listing queries. When you
split by query, give them their own group because they can be a big part of a change.

## API versus bulk export

| | Search Analytics API | Bulk export |
|---|---|---|
| Rows | Top rows only, up to 50,000 a day for each site and search type. You get 25,000 a request and page through with `startRow` | Everything, subject to privacy filtering |
| Anonymised queries | No row when you ask for queries | Rows with `is_anonymized_query` true |
| Search appearance | As a dimension | As `is_*` columns that overlap, so don't add them up |

The 50,000 is from the 2022 deep dive while 25,000 and `startRow` are from the API reference. If you have a day from both, use the
export.

Google can revise a past day in the export. ExportLog has an `epoch_version` that starts at 0 and goes up by 1 each time (12917991),
so import those days again.

The API reference also has a few things you only get from the API:

- `dataState=hourly_all` with the `hour` dimension, for partial data by the hour
- `type=webMultimodal` for Google Lens, Circle to Search and image uploads
- `scope=generativeAi` for AI Overviews and AI Mode as one figure, from 18 May 2026 and without queries or a position. The overall
  figures include it (16984139). [docs/ai-search.md](../../docs/ai-search.md) has the pull and the reports.
  Discover can't be split by device. Days with no data can come back as rows of zeros, so a 0% share may only mean there's no data
  (both seen on a live property, 27 Dec 2026)
- the URL Inspection API for the index status of a page, 2,000 a day for each property. It is what the index holds and not a live
  test. It can fail with a passing 500, so try again (seen on a live property, 27 Dec 2026)
- full daily totals, if you ask for `date` and leave `query` out. With `query`, clicks on anonymised queries are missing, which
  can be most of them ([how to measure it](../../docs/anonymised-queries.md))
- the `brandedClassification` filter (BRANDED or NON_BRANDED), from 21 February 2026. It only takes `equals`, you can't combine it
  with a `query` filter and it needs a top-level property with enough volume

## Search types and surfaces

`search_type` is one of WEB, IMAGE, VIDEO, NEWS, DISCOVER and GOOGLE_NEWS. **Pick one for each figure and say which it is.**

WEB is the All tab. NEWS is the News tab in Google Search, while GOOGLE_NEWS is news.google.com and the Google News apps
(API reference). Google's own pages disagree about how Discover and Google News are counted and
[reference/discover-news.md](reference/discover-news.md) goes into that.

## Counting rules that change totals

| Rule | Source |
|---|---|
| A carousel item only counts as an impression when it's scrolled into view | 7042828 |
| Links inside an FAQ or People Also Ask item only count when someone opens it | 7042828 |
| With infinite scroll, such as mobile image search or Discover, it usually has to be scrolled into view | 7042828 |
| Data usually goes to the canonical URL that Google picked, but it can go to the actual URL | 7042828 |
| Every link in an AI Overview gets the same position | 7042828 |
| A follow-up question in AI Mode counts as a new query | 7042828 |
| Several links to the same page in one element count once for that page | 7042828 |

## Time

- Dates are in Pacific time (`data_date`, 12917991).
- The newest data can change over the next few hours and the chart shows it as a dotted line (7576553). For Discover the last 2 days
  can still change. Data normally turns up in 2-3 days (9216516).
- Compare **per day** using the days that have data.
- For year over year, go back **364 days** so the weekdays match.
- The toolkit starts its weeks on Monday and Search Console starts them on Sunday (17011259), so the weekly totals won't match.

## Known breaks

[reference/anomalies.md](reference/anomalies.md) has Google's own list, the September 2025 position break that Google hasn't
confirmed and what to do about changes to your own site.

## SQLite and BigQuery

- SQLite has `data_date` as text and booleans as 0 and 1. BigQuery has DATE and BOOL.
- Two date functions change. `strftime('%Y-%m', d)` becomes `FORMAT_DATE('%Y-%m', d)` and `DATE(d, '-6 days', 'weekday 1')` becomes
  `DATE_TRUNC(d, WEEK(MONDAY))`.
- BigQuery doesn't accept a bare `UNION`, so use `UNION ALL`.
- `bq` can take a line that starts with `--` for a flag, so strip the comments before you pipe SQL to it.
- Always filter on `data_date` in BigQuery. The tables are partitioned by date and you pay for what the query reads.

## Where to look

| Page | Use it for |
|---|---|
| [reference/ui-vs-export.md](reference/ui-vs-export.md) | When the UI, the API and the export disagree |
| [reference/discover-news.md](reference/discover-news.md) | Anything from Discover or Google News |
| [reference/anomalies.md](reference/anomalies.md) | Dates when Google's own data was wrong. Look here before you compare periods |
| [kb/mistakes.md](../../kb/mistakes.md) | What to check before you give a conclusion |

## Sources (read 18 Dec 2026)

- 7042828: https://support.google.com/webmasters/answer/7042828 (how impressions and position are counted)
- 7576553: https://support.google.com/webmasters/answer/7576553 (Performance report)
- 9216516: https://support.google.com/webmasters/answer/9216516 (Discover report)
- 17011259: https://support.google.com/webmasters/answer/17011259 (how the report groups and filters, read on 27 Dec 2026)
- 16984139: https://support.google.com/webmasters/answer/16984139 (generative AI report, read on 27 Dec 2026)
- 12917174: https://support.google.com/webmasters/answer/12917174 (bulk export sample queries)
- 12917991: https://support.google.com/webmasters/answer/12917991 (bulk export tables)
- 2022 deep dive: https://developers.google.com/search/blog/2022/10/performance-data-deep-dive
- API reference: https://developers.google.com/webmaster-tools/v1/searchanalytics/query
