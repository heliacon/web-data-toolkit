# Search Console UI, API and bulk export: why the numbers differ

Page totals can differ from the chart because they count impressions differently: the chart by property and the Pages table by page.
Query tables leave out anonymised queries, the interface only exports 1,000 rows and the API only
gives you the top ones.

## What each view counts by

| Where | Counts by | Source |
|---|---|---|
| Performance chart and its totals | property | 7576553 |
| Table: Queries, Countries, Devices, Dates | property | 7576553 |
| Table: Pages, Search appearance | page | 7576553 |
| Discover report | page, never property | 9216516, 7042828 |
| Export `searchdata_site_impression` | property | 12917991 |
| Export `searchdata_url_impression` | page | 12917991 |

If one search result has links to three of your pages, that's 1 impression by property and 3 by page. Several links to the same
page still only count once for that page (7042828). The filters you set in the report can also change whether it counts by property
or by page.

## Why totals disagree

| Comparison | Why | Source |
|---|---|---|
| Chart total and Pages table | The chart counts by property and the table by page | 7576553 |
| Chart total and the Queries table added up | The table has no row for anonymised queries but the chart counts them, unless you filter by query | 2022 deep dive |
| Queries containing A plus queries not containing A | Any query filter drops anonymised queries | 17011259. The 2022 deep dive has an example: 175 + 275 = 450 clicks against a chart total of 550 |
| Local database from the API and the chart | The pull asks for queries, so anonymised queries are missing | 2022 deep dive |
| Weekly report and weekly chart | Our weeks start on Monday and Search Console's start on Sunday | 17011259 |
| UI export and the full data | The UI exports at most 1,000 rows | 2022 deep dive |
| API and bulk export | The API returns the top rows, up to 50,000 a day for each site and search type | 2022 deep dive (the API reference gives 25,000 rows a request) |
| Today's number and the same day later on | The newest data can still change | 7576553 |
| Site table and URL table in the export | One counts by property and the other by page | 12917991, 7042828 |

## Choosing a view

| You want | Use |
|---|---|
| Site totals, trends, CTR or position | The site table or the chart |
| Pages that gained or lost | The URL table or the Pages tab. Don't add page impressions up to get a site total |
| A list of queries | The site table without the anonymised rows, but keep them in the totals |
| To match a number someone took from the UI | Ask which tab and filters they used, then go to the matching table |

If two figures still don't match, check these in both:

- What it counts by. [Each view](#what-each-view-counts-by) counts by property or by page.
- The dates, and whether the newest days have changed since.
- The search type.
- The filters. Any query filter drops anonymised queries.
- Whether [anonymised queries](../../../docs/anonymised-queries.md) are included.

## Sources

Read on 18 Dec 2026:

- 7576553: https://support.google.com/webmasters/answer/7576553 (Performance report)
- 7042828: https://support.google.com/webmasters/answer/7042828 (how impressions and position are counted)
- 17011259: https://support.google.com/webmasters/answer/17011259 (how the report groups and filters, read on 27 Dec 2026)
- 9216516: https://support.google.com/webmasters/answer/9216516 (Discover report)
- 12917991: https://support.google.com/webmasters/answer/12917991 (bulk export tables)
- 2022 deep dive: https://developers.google.com/search/blog/2022/10/performance-data-deep-dive
- API reference: https://developers.google.com/webmaster-tools/v1/searchanalytics/query
