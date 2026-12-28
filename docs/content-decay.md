# Find content decay in Google Search Console

Some pages lose traffic so slowly that you never see it. Comparing this month with last month won't show it because each step is
small. This looks at the whole life of each page instead and finds the ones that peaked and never came back.

You can try it on made-up data first:

```
python3 site/showcase.py demo/shop
```

Then add `--config demo/shop/growth.json` to the commands. The numbers on this page are from there, so they aren't a benchmark.

## Find the pages that are fading

Use all the data you have. It needs 6 months and works best with 15 or more, because then it can check for seasons:

```
python3 -m toolkit.run run fading_pages \
  --start 2025-08-04 --end 2026-11-29
```

| `page` | `kind` | `change_pct` | `last_year_pct` | `shape` | `mostly` |
|---|---|---|---|---|---|
| https://www.example.com/guides/best-tents-2025/ | fading | -61.3 | -57.0 | gradual | fewer impressions |
| https://www.example.com/guides/knots/ | fading | -82.1 | -80.1 | one drop | lower CTR |
| https://www.example.com/shop/trail-shoes-old/ | fading | -100.0 | -100.0 | one drop | fewer impressions |
| https://www.example.com/shop/camping-chairs/ | fading | -54.6 | -50.2 | one drop | fewer impressions |
| https://www.example.com/guides/keeping-cool/ | seasonal | -91.2 | 8.3 | gradual | fewer impressions |

For each page it finds the best 12 weeks and compares them with the latest 12, which is `change_pct`. `last_year_pct` is against the
same weeks last year. A page is listed if it's down 30% or more, it's still
down in each of the last three months and the fall is more than chance. A month here is 28 days.

Pages with fewer than 30 clicks in their best 12 weeks are left out. A page is `seasonal` if it's less than 15% down on the same weeks
last year.

## Work out why

| What you see | What it usually means | What to look at |
|---|---|---|
| `kind` is `seasonal` | It's down from its peak but about the same as last year | Nothing is wrong. Get it ready for next season |
| `gradual` and `fewer impressions` at the same position | Fewer people search for it or another of your pages shows instead | Is the topic dated? A year in the title does this. Run [`page_switching`](keyword-cannibalisation.md) for the other one |
| `gradual` with a worse position | Other pages are better or newer | Compare yours with the ones above it |
| `one drop` | Something happened around `biggest_drop` | A release, a redirect, a lost link or a Google update |
| `lower CTR` at the same position | The results page changed | Look for an AI Overview or a new feature above you |

In the example, best tents 2025 lost its searches bit by bit. The knots guide went from position 3 to 9 in July and the trail shoes
page was replaced by a new address. The camping chairs page is sharing its
searches with a guide, so it isn't really dying. Keeping cool only gets traffic in summer, so leave it alone.

Check `site_change_pct` as well. If the whole site fell by the same amount then it isn't about this page.

## Should you update, merge or remove it?

Search Console can tell you that a page is fading but not if it's worth saving. [Join your sales or leads](page-tests.md#join-any-data-by-url)
to see what the page brings in. If you update a group of pages then leave some similar ones alone, so you can
[test if it worked](page-tests.md).

## What this can't tell you

With less than about 15 months of data it can't tell a seasonal page from a fading one. The report says so when that happens. Google only keeps 16
months, so [start your own copy](quick-start.md#part-2-connect-your-own-data) now.
