# Find content decay in Google Search Console

Some pages lose traffic so slowly that you never notice, because each month is only a bit worse than the one before. This
looks at the whole life of each page and finds the ones that peaked and never came back.

The numbers on this page come from an example shop with synthetic data, so please don't read them as a benchmark. If you want
to follow along, create it with this and add `--config demo/shop/growth.json` to the commands below:

```
python3 site/showcase.py demo/shop
```

## Find the pages that are fading

It needs at least 6 months of data and works best with 15 or more because then it can check for seasons, so start from your
first day:

```
python3 -m toolkit.run run fading_pages \
  --start 2025-08-04 --end 2026-11-29
```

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

## Work out why

| What you see | What it usually means | What to look at |
|---|---|---|
| `kind` is `seasonal` | It's down from its peak but about the same as last year | It isn't fading, so get it ready for next season |
| `gradual` and `fewer impressions` at the same position | Fewer people search for it or another of your pages shows instead | Whether the topic has dated, which a year in the title will do. Run [`page_switching`](keyword-cannibalisation.md) to see if it's one of your own pages |
| `lower position` | Other pages are better or newer, or something changed on yours | Compare yours with the ones above it |
| `one drop` | Something happened around `biggest_drop` | A release, a redirect, a lost link or a Google update |
| `lower CTR` | The results page changed | Look for an AI Overview or a new feature above you |

In the example, best tents 2025 lost its searches bit by bit, the knots guide went from position 3 to 9 in July and the trail
shoes page was replaced by a new address. The camping chairs page looks like it's dying but it's sharing its searches with a
guide. Keeping cool only gets traffic in summer, so there's nothing to fix.

Check `site_change_pct` as well, because if the whole site fell by the same amount then the page probably isn't the problem.

## Should you update, merge or remove it?

Search Console can tell you that a page is fading but it can't tell you whether it's worth saving, so [join your sales or
leads](page-tests.md#join-any-data-by-url) to see what it brings in. If you're updating a group of pages then leave some
similar ones alone and you'll be able to [test whether it worked](page-tests.md).

## If it doesn't work

| What it says | What to do |
|---|---|
| `fading_pages needs at least` | Start from your first day. If you only have a few months, [pull more](quick-start.md) because Search Console keeps 16 |
| `four-week blocks have data on half of their days` | There are gaps in your data, it stops well before `--end` or you don't have 6 months yet. Pull the missing days or use an earlier end |
| `there is no data for the same weeks last year` | It still works, but a seasonal page looks the same as a fading one. Check anything seasonal yourself |

## What this can't tell you

With less than about 15 months of data a seasonal page looks the same as a fading one and the report says so when that
happens. Google only keeps 16 months, so it's worth [starting your own copy](quick-start.md#part-2-connect-your-own-data)
now.
