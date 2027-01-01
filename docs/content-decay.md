# Find content decay in Google Search Console

Compare each page's latest 12 weeks with its best 12 weeks to find the ones that have been losing clicks for months. You need at least
six months of data. With 15 months of history it also compares the decline with the same weeks last year.

## Find the pages that are fading

Start from your first day of data:

```
python3 -m toolkit.run run fading_pages \
  --start 2025-08-04 --end 2026-11-29
```

Sample output:

| `page` | `kind` | `change_pct` | `last_year_pct` | `shape` | `mostly` |
|---|---|---|---|---|---|
| https://www.example.com/guides/best-tents-2025/ | fading | -61.3 | -57.0 | gradual | fewer impressions |
| https://www.example.com/guides/knots/ | fading | -82.1 | -80.1 | one drop | lower position |
| https://www.example.com/shop/trail-shoes-old/ | fading | -100.0 | -100.0 | one drop | fewer impressions |
| https://www.example.com/shop/camping-chairs/ | fading | -54.6 | -50.2 | one drop | fewer impressions |
| https://www.example.com/guides/keeping-cool/ | seasonal | -91.2 | 8.3 | gradual | fewer impressions |

`change_pct` compares the latest 12 weeks with the best 12 weeks the page has had and `last_year_pct` compares them with the
same weeks last year. A page is listed if it's down 30% or more from its best, it's still down in each of the last three
blocks of 28 days and the fall is more than chance.

It's marked `seasonal` if it's less than 15% down on last year. Pages that got fewer than 30 clicks in their best 12 weeks
are left out.

`shown_last_4_weeks_pct` compares the impressions of the last four weeks with the page's best 12 weeks. If it's close to 0 then
Google hardly shows the page any more, which is what you'd expect after a redirect. [`ask opportunities`](pages-to-work-on.md) leaves
those pages out of its list, unless the index check found a problem with them.

Each 12 weeks are three blocks of 28 days in a row, and the latest three end on your `--end`. A block needs data on at least half of its days. If one of the latest three
has less then no page gets a verdict. If it's an older one then it can't be in a page's best 12 weeks. `days_peak` and `days_now` say how many of the 84 days have data.

## Work out why

| What you see | What it usually means | What to look at |
|---|---|---|
| `kind` is `seasonal` | It's down from its peak but about the same as last year | It isn't fading, so get it ready for next season |
| `gradual` and `fewer impressions` at the same position | Fewer people search for it or another of your pages shows instead | Whether the topic has dated, which a year in the title will do. Run [`page_switching`](keyword-cannibalisation.md) to see if it's one of your own pages |
| `lower position` | Other pages are better or newer, or something changed on yours | Compare yours with the ones above it |
| `one drop` | Something happened around `biggest_drop` | A release, a redirect, a lost link or a Google update |
| `lower CTR` | The results page changed | Look for an AI Overview or a new feature above you |

Check `site_change_pct` as well, because if the whole site fell by the same amount then the page probably isn't the problem.

## Should you update, merge or remove it?

Search Console can tell you that a page is fading but it can't tell you whether it's worth saving, so [join your sales or
leads](join-page-data.md) to see what it brings in. If you're updating a group of pages then leave some
similar ones alone and you'll be able to [test whether it worked](page-tests.md).

<details markdown="1"><summary>Use sample data</summary>

Create the sample dataset, which is a made-up site, and reproduce this result:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run run fading_pages \
  --start 2025-08-04 --end 2026-11-29 \
  --config demo/shop/growth.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `fading_pages needs at least` | Start from your first day. If you only have a few months, [pull more](quick-start.md) because Search Console keeps 16 |
| `four-week blocks have data on half of their days` | There are gaps in your data or you don't have 6 months yet. Pull the missing days |
| `the latest 12 weeks aren't complete` | The message names the four weeks that are short of data. Pull them, or use an earlier `--end` if your data stops before it |
| `no 12 weeks in a row before the latest ones` | There's a gap in each older part of your data, so there's no peak to compare with. Pull the missing days |
| `no best 12 weeks are taken from` | The message names the four weeks with a gap. The pages it lists did fall, and they may have been even better in those weeks |
| `there is no data for the same weeks last year` | It still works, but a seasonal page looks the same as a fading one. Check anything seasonal yourself |

## What this can't tell you

With less than about 15 months of data a seasonal page looks the same as a fading one and the report says so when that
happens. Google only keeps 16 months, so it's worth [starting your own copy](quick-start.md#connect-with-the-api)
now.
