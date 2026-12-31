# Why doesn't Search Console match Google Analytics?

Compare your Search Console clicks with organic sessions in GA4 for each landing page. The two count different things, so check the dates,
the time zones and any missing rows before you look for a tracking problem.

## Compare them page by page

In GA4, open the Landing page report, filter it to Organic Search, choose the same dates and download the CSV file. Organic Search has every search engine in it. To compare
with Google only, filter on Session source / medium `google / organic` instead. Then run this:

```
python3 -m toolkit.run run analytics_compare \
  --start 2026-11-02 --end 2026-11-29 \
  --file analytics.csv
```

Sample output:

| page | state | clicks | sessions | sessions_per_100_clicks |
|---|---|---|---|---|
| https://www.example.com/shop/tarp/ | clicks but no sessions | 115 | 0 | 0.0 |
| https://www.example.com/shop/dry-bag/ | far fewer sessions than usual | 55 | 15 | 27.3 |
| https://www.example.com/shop/walking-pole/ | not in your file | 896 |  |  |
| /account/login | only in Google Analytics | 0 | 85 |  |
| https://www.example.com/ | as usual | 1972 | 1582 | 80.2 |

The first line of the result is every page and the second is the pages that are in both files, with the rate for those. "Usual" is the middle of your own pages, which is 85 sessions for 100 clicks in the sample. A page is only odd when it's at less than half of that or
more than double.

If a page has clicks and no sessions, check these before you check its tag:

- Both files have the same dates.
- Its address in GA4 is the one that Search Console counts and not a redirect or another version of it.

`not in your file` is something else. The page has clicks and there's no row for it in the export, so its sessions aren't known and nothing is said about its tag. See whether the export has
every row and whether GA4 has the page under another address.

## Why they're different

| Reason | What it does |
|---|---|
| Clicks and sessions | Someone who clicks twice in half an hour is two clicks and one session |
| Consent and blockers | Some visits may go unrecorded when people refuse cookies or block scripts |
| Time zone | Search Console days are in Pacific Time and GA4 uses the one you chose |
| Page addresses | Search Console counts the canonical page and GA4 the page that loaded |
| Channel | Organic Search has every search engine in it and not only Google |
| Missing searches | A pull from the API leaves out [searches Google doesn't name](anonymised-queries.md), so your clicks are too low |

<details markdown="1"><summary>Use sample data</summary>

Create the sample dataset, which is a made-up site, and reproduce this result:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run run analytics_compare \
  --start 2026-11-02 --end 2026-11-29 \
  --file demo/shop/analytics.csv \
  --config demo/shop/growth.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `none of the landing pages are in the search data` | GA4 exports paths, so set `host` in your config |
| `a count is a whole number from 0` | A cell has a minus or a fraction in it. The message names the page |
| `have the same heading` | Two columns have the same name, so delete or rename the one you don't need |
| `usual is 0 sessions` | At least half of your pages have none, so check the file and the tag before you look at single pages |
| `so export it again for the same dates` | The dates in your file aren't the ones you asked for |
| `has no landing pages in it` | You've exported another report |

## What this can't tell you

It can't tell you which one is right. Use Search Console for what happened on Google and GA4 for what people did after that.
