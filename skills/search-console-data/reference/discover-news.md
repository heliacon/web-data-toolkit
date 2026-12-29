# Discover and Google News

Start with the URL table and check which search types your export has before you filter. Neither Discover nor Google News has queries or a position,
so you get pages, clicks and impressions.

## Search types

| Type | What it is | Source |
|---|---|---|
| DISCOVER | Discover results | API reference, 12917991 |
| GOOGLE_NEWS | news.google.com and the Google News apps on Android and iOS | API reference |
| NEWS | The News tab in Google Search, which is a separate thing from Google News | API reference |

## How they're counted

| Fact | Source |
|---|---|
| Discover counts by page and never by property | 9216516, 7042828 |
| Clicks and impressions go to the canonical URL, which might not be the page someone landed on. You only see them in the property that has the canonical. The page about the export's tables says the opposite, that `url` is where the person landed (12917991) | 9216516 |
| Discover rows with too few impressions are hidden but still count in the site totals | 9216516 |
| In the export those rows have `is_anonymized_discover` set to true and are missing fields such as the URL and country | 12917991 |
| The API doesn't return a position for `discover` or `googleNews` and Google News doesn't record one | API reference, 7042828 |
| Google News only counts an impression when the link is scrolled into view | 7042828 |
| The last 2 days of Discover can still change. Data normally turns up in 2-3 days | 9216516 |
| Discover has no query data | 9216516 |

## Use the URL table for Discover

Check what your export has in each table:

```
SELECT search_type, COUNT(*) FROM searchdata_url_impression GROUP BY 1;
SELECT search_type, COUNT(*) FROM searchdata_site_impression GROUP BY 1;
```

It shows how your export spells the types as well. Google's sample SQL has `DISCOVER` in capitals, but I haven't found a page that shows Google
News in a query. If yours isn't `GOOGLE_NEWS`, change it in the SQL you run.

Take the figures from the URL table even if the site table has them. Google lists `discover` and `googleNews` as search types there (12917991) but
says Discover is only ever counted by page (9216516, 7042828).

Don't add them to your web figures either. If Discover suddenly drops, look at [the known data breaks](anomalies.md) first,
because Google has had a few logging errors there this year.

## Sources

Read on 18 Dec 2026:

- 9216516: https://support.google.com/webmasters/answer/9216516 (Discover report)
- 7042828: https://support.google.com/webmasters/answer/7042828 (how impressions and position are counted)
- 12917991: https://support.google.com/webmasters/answer/12917991 (bulk export tables)
- API reference: https://developers.google.com/webmaster-tools/v1/searchanalytics/query
