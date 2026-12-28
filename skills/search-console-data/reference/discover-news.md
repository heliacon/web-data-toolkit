# Discover and Google News

There's no query data and no position for either of these, so all you have to go on is pages, clicks and impressions.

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

Google's documentation contradicts itself here. One page lists `discover` and `googleNews` as search types in
`searchdata_site_impression` (12917991), but others say Discover is never counted by property (7042828) and is always counted by
page (9216516).

So take these figures from the URL table. If you want to know whether your export has them in the site table as well:

```
SELECT search_type, COUNT(*) FROM searchdata_site_impression GROUP BY 1;
```

It also shows how your export spells them. Google's sample SQL has `DISCOVER` in capitals, but I haven't found a page that shows
Google News in a query. If yours isn't `GOOGLE_NEWS`, change it in the SQL you run.

Don't add them to your web figures either. If Discover suddenly drops, look at [the known data breaks](anomalies.md) first,
because Google has had a few logging errors there this year.

## Sources

Read on 18 Dec 2026:

- 9216516: https://support.google.com/webmasters/answer/9216516 (Discover report)
- 7042828: https://support.google.com/webmasters/answer/7042828
- 12917991: https://support.google.com/webmasters/answer/12917991
- API reference: https://developers.google.com/webmaster-tools/v1/searchanalytics/query
