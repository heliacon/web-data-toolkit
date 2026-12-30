# How long does new content take to get traffic?

Group your new pages by age and see what they got in week 1, week 2 and so on. Week 1 starts with the page's first recorded
impression, which can be later than the day you published it. Pages with an impression in the first 28 days of your data are left out, because they might have been
there for years.

## See how your new pages grow

```
python3 -m toolkit.run run new_pages \
  --start 2026-05-04 --end 2026-11-29
```

Sample output:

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
| `week` | Weeks since the page's first recorded impression |
| `pages` | How many pages are old enough to count, so later weeks have fewer |
| `still_shown_pct` | Pages that had an impression that week |
| `had_a_click_pct` | Pages that have had at least one click so far |
| `clicks_per_page` | Clicks in that week, averaged over every page that's old enough |

There's also a set of rows for each of your segments with 10 new pages or more, so you can compare guides with products.

Look at `median_impressions` in the full result as well, because if it's far below the average then a few pages are doing all
the work.

## What you can do with it

- Compare a new page with what your others had at the same age.
- Multiply `clicks_per_page` by the number of pages you want to publish to get a rough idea of the clicks a week.
- The report only has pages that got an impression, so compare it with your list of published pages and [check the index
  status](index-status.md) of any that are missing.

<details markdown="1"><summary>Use sample data</summary>

Create the sample dataset, which is a made-up site, and reproduce this result:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run run new_pages \
  --start 2026-05-04 --end 2026-11-29 \
  --config demo/shop/growth.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `no page was seen for the first time in this period` | Use an earlier `--start`. Pages from the first 28 days of your data don't count |
| `new pages have a full week of data` | There are too few new pages for an average, so use a longer period |

## What this can't tell you

If you need the time since you published, compare it with your own publication dates. A page that moved to a new address counts as
new.

If you use the API, a page only turns up once Google names one of its queries, so small pages look later than they were.
