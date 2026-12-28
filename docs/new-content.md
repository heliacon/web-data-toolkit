# How long does new content take to get traffic?

You'll find plenty of averages for this. Your own new pages have already shown you the answer for your site. This lines them up
by age and shows what they got in week 1, week 2 and so on.

You can try it on made-up data first:

```
python3 site/showcase.py demo/shop
```

Then add `--config demo/shop/growth.json` to the commands. The numbers on this page are from there, so they aren't a benchmark.

## See how your new pages grow

```
python3 -m toolkit.run run new_pages \
  --start 2026-05-04 --end 2026-11-29
```

| `week` | `pages` | `still_shown_pct` | `had_a_click_pct` | `impressions_per_page` | `clicks_per_page` |
|---|---|---|---|---|---|
| 1 | 42 | 100.0 | 85.7 | 400.1 | 5.74 |
| 2 | 42 | 100.0 | 100.0 | 780.1 | 9.14 |
| 4 | 42 | 97.6 | 100.0 | 1289.3 | 12.05 |
| 8 | 42 | 100.0 | 100.0 | 2058.3 | 19.79 |
| 12 | 42 | 97.6 | 100.0 | 2166.9 | 48.74 |
| 16 | 34 | 97.1 | 100.0 | 2161.1 | 58.47 |

| Column | What it tells you |
|---|---|
| `week` | Weeks since the page first had an impression |
| `pages` | How many pages are old enough to count. Later weeks have fewer |
| `still_shown_pct` | Pages that had an impression that week |
| `had_a_click_pct` | Pages that have had at least one click so far |
| `clicks_per_page` | Clicks in that week, averaged over every page that's old enough |

There's also a set of rows for each of your segments with 10 new pages or more, so you can compare guides with products.

Look at `median_impressions` in the full result as well. If it's far below the average then a few pages are doing all the work.

## Use it

- **Set expectations.** If your pages take 12 weeks to settle then don't judge one after 3.
- **Look for pages that never turned up.** This report only has pages that got an impression. Compare it with your list of published
  pages and [check the index status](index-status.md) of any that are missing.
- **Plan.** Multiply `clicks_per_page` by the number of pages you want to publish to get clicks a week.

## What this can't tell you

Week 1 starts when the page was first seen in search and not when you published it. A page that moved to a new address counts as new. Anything seen in
the first 28 days of your data is left out, because it might have been there for years.

From the API a page only turns up once Google names one of its queries. So small pages look later than they were.
