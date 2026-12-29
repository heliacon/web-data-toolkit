# Why doesn't Search Console match Google Analytics?

They count different things, so they'll never match. What you want to know is which pages are further apart than the rest, because that's usually
broken tracking.

The numbers on this page come from an example site with synthetic data. To follow along, create it with this and add
`--config demo/shop/growth.json` to the commands below:

```
python3 site/showcase.py demo/shop
```

## Compare them page by page

In GA4, open the Landing page report, filter it to Organic Search, choose the same dates and download the CSV file. Then run this:

```
python3 -m toolkit.run run analytics_compare \
  --start 2026-11-02 --end 2026-11-29 \
  --file demo/shop/analytics.csv
```

| page | state | clicks | sessions | sessions_per_100_clicks |
|---|---|---|---|---|
| https://www.example.com/shop/tarp/ | clicks but no sessions | 115 | 0 | 0.0 |
| https://www.example.com/shop/dry-bag/ | far fewer sessions than usual | 55 | 15 | 27.3 |
| /account/login | only in Google Analytics | 0 | 85 |  |
| https://www.example.com/ | as usual | 1972 | 1582 | 80.2 |

The example site usually has 85 sessions for 100 clicks. The tarp page has none at all, so its tracking is probably missing, and the dry bag page
gets less than a third of what it should.

"Usual" is the middle of your own pages, so there's no right number to aim for. It's only odd when a page is at less than half of that or more than double.

## Why they're different

| Reason | What it does |
|---|---|
| Clicks and sessions | Someone who clicks twice in half an hour is two clicks and one session |
| Consent and blockers | People who refuse cookies or block scripts are clicks and never sessions |
| Time zone | Search Console days are in Pacific Time and GA4 uses the one you chose |
| Page addresses | Search Console counts the canonical page and GA4 the page that loaded |
| Channel | Organic Search has every search engine in it and not only Google |
| Missing searches | A pull from the API leaves out [searches Google doesn't name](anonymised-queries.md), so your clicks are too low |

## If it doesn't work

| What it says | What to do |
|---|---|
| `none of the landing pages are in the search data` | GA4 exports paths, so set `host` in your config |
| `so export it again for the same dates` | The dates in your file aren't the ones you asked for |
| `has no landing pages in it` | You've exported another report |

## What this can't tell you

It can't tell you which one is right. Use Search Console for what happened on Google and GA4 for what people did after that.
