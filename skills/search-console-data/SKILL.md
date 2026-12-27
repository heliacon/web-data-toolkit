---
name: search-console-data
description: Facts about Google Search Console (GSC) data needed to compute anything correctly from it. Covers organic traffic numbers - clicks, impressions, CTR and average position - in the Search Console UI, the Search Analytics API and the BigQuery bulk export. Tables and columns, aggregation by property vs by page, why chart and table totals differ, average position maths, anonymised queries and filters, search types, Discover and Google News, canonical URLs, preliminary data, row limits and known breaks in the series. Use whenever reading, querying, loading, comparing or explaining Search Console numbers, whatever the tool.
---

# Search Console data: what the numbers are

Most wrong Search Console numbers come from one of these. Each fact links to the Google page it came from.

## Where to look

| Page | Use it for |
|---|---|
| [reference/ui-vs-export.md](reference/ui-vs-export.md) | Numbers from the UI, the API and the export that disagree |
| [reference/discover-news.md](reference/discover-news.md) | Any Discover or Google News figure. |
| [reference/anomalies.md](reference/anomalies.md) | Dates when Google's own data was wrong. Check it before you compare periods |
| [kb/mistakes.md](../../kb/mistakes.md) | The errors to rule out before you give a conclusion |

## Two tables, two aggregations

| | `searchdata_site_impression` | `searchdata_url_impression` |
|---|---|---|
| Aggregation | by property | by page |
| Position column | `sum_top_position` | `sum_position` |
| One result element with 3 of your links | 1 impression | 3 impressions, one per page |
| Same as UI view | chart, Queries, Countries, Devices, Dates | Pages, Search appearance |

- Source: 7042828 for the impression rule, 7576553 for the UI views.
- Impression totals of the two tables differ. Say which table a number came from and never mix them in one calculation.
- This toolkit flags a clicks gap above 1% between the tables. The 1% is this toolkit's tolerance, not a Google figure.

## Average position

- Position is the **topmost** position your link held, averaged over impressions (7042828).
- The export stores a sum of zero-based positions. Average = `SUM(sum_top_position) / SUM(impressions) + 1` on the site
  table, `SUM(sum_position) / SUM(impressions) + 1` on the URL table (12917991, 12917174).
- Weight by impressions. Never average a column of averages. CTR is a ratio of sums too: `SUM(clicks) / SUM(impressions)`.
- No position for Discover or Google News. The API returns none for `discover` and `googleNews` (API reference) and
  Google News position is not recorded (7042828).
- A lower number is higher on the page.

## Anonymised queries

Google hides a query that no more than a few dozen people searched for over two to three months. The clicks still count in
the chart total (2022 deep dive).

| Fact | Source |
|---|---|
| Query text is a zero-length string | 12917174. 12917991 says zero-length string in the `query` field and null in the `is_anonymized_query` description. Handle both: `query IS NULL OR query = ''` |
| A query filter drops them, so "contains" plus "does not contain" is less than the total | 17011259. The 2022 deep dive has an example: 175 + 275 = 450 clicks against a chart total of 550 |
| The UI table and the API have no row for them | 2022 deep dive |
| Chart totals include them unless you filter by query | 17011259 |
| A local database filled from the API does not have them, so its totals are lower than the chart | the pull asks for queries |

- **Keep them in totals** (clicks, impressions, pages). **Drop them only for query-level counts and lists.**
- In query breakdowns treat them as their own group ("anonymised"). They can be a large share of a change.

## API versus bulk export

| | Search Analytics API | Bulk export |
|---|---|---|
| Rows | top rows only. At most 50,000 per day per site per search type. 25,000 per request, page with `startRow` | all rows, subject to privacy filtering |
| Anonymised queries | no row when the query dimension is requested | rows with `is_anonymized_query` true |
| Search appearance columns | dimension only | `is_*` columns. Flags overlap, do not add them up |

- Sources: the 50,000 figure is from the 2022 deep dive; 25,000 per request and `startRow` from the API reference. When both exist for a day, use the export.
- The export can be revised for a past day: ExportLog `epoch_version` starts at 0 and goes up by 1 on each update
  (12917991). Re-import revised days.
- API-only features, from the API reference: `dataState=hourly_all` with the `hour` dimension (partial data).
  `type=webMultimodal` (Google Lens, Circle to Search, image uploads). `scope=generativeAi` (from 18 May 2026, no
  position). Filter `brandedClassification` = BRANDED / NON_BRANDED (from 21 February 2026, `equals` only, not
  combinable with a `query` filter, top-level properties with enough volume only).

## Search types and surfaces

- `search_type`: WEB, IMAGE, VIDEO, NEWS, DISCOVER, GOOGLE_NEWS. **Pick one per figure and label it.**
- WEB is the combined All tab. NEWS is the News tab in Google Search. GOOGLE_NEWS is news.google.com and the Google
  News apps (API reference).
- Discover and Google News: aggregation and query availability differ between Google's own pages. See
  [reference/discover-news.md](reference/discover-news.md).

## Counting rules that change totals

| Rule | Source |
|---|---|
| Carousel item: an impression only when scrolled into view | 7042828 |
| FAQ and People Also Ask: an impression for links inside only when the item is expanded | 7042828 |
| Infinite scroll, such as mobile image search or Discover: usually only when scrolled into view | 7042828 |
| Data usually goes to the canonical URL Google selected. In some cases it can go to the actual URL | 7042828 |
| Every link in an AI Overview gets the same position | 7042828 |
| A follow-up question in AI Mode counts as a new query | 7042828 |
| Several links to the same page in one element count once for that page | 7042828 |

## Time

- Dates are Pacific time (`data_date`, 12917991).
- The newest data can be preliminary and change in the next few hours, shown dotted on the chart (7576553).
  Discover: the last 2 days may be preliminary. Data is normally available in 2-3 days (9216516).
- Compare periods **per day** over the days that actually have data, never on totals.
- Year over year: compare the same dates **364 days** back so the weekday mix matches.
- Weeks: this toolkit starts a week on Monday. Search Console runs weeks from Sunday to Saturday (17011259), so weekly
  totals differ.

## Known breaks

Read [reference/anomalies.md](reference/anomalies.md) before comparing periods: Google's dated anomalies, the
September 2025 position break that Google has not confirmed and changes to your own site.

## SQLite and BigQuery

- A local SQLite mirror stores `data_date` as ISO text and booleans as 0/1. BigQuery uses DATE and BOOL.
- Date functions differ: `strftime('%Y-%m', d)` -> `FORMAT_DATE('%Y-%m', d)` and `DATE(d, '-6 days', 'weekday 1')` ->
  `DATE_TRUNC(d, WEEK(MONDAY))`. BigQuery rejects a bare `UNION` (use `UNION ALL`). `bq` can read a leading `--`
  comment line as a flag: strip comments before piping SQL to it.
- Keep a `data_date` filter in every BigQuery query: the tables are partitioned by date and the filter limits cost.

## Sources (read 18 Dec 2026)

- 7042828: https://support.google.com/webmasters/answer/7042828 (impressions, position, clicks)
- 7576553: https://support.google.com/webmasters/answer/7576553 (Performance report)
- 9216516: https://support.google.com/webmasters/answer/9216516 (Discover report)
- 17011259: https://support.google.com/webmasters/answer/17011259 (how the Performance report groups and filters, read 27 Dec 2026)
- 12917174: https://support.google.com/webmasters/answer/12917174 (bulk export sample queries)
- 12917991: https://support.google.com/webmasters/answer/12917991 (bulk export tables)
- 2022 deep dive: https://developers.google.com/search/blog/2022/10/performance-data-deep-dive
- API reference: https://developers.google.com/webmaster-tools/v1/searchanalytics/query
