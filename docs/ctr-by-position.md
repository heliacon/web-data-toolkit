# CTR by position from your own Search Console data

Published click rate curves are an average of other people's sites. Yours depends on your searches, your brand and what Google puts
above you, so work it out from your own data. Then you can see which pages get fewer clicks than their position should bring.

You can try it on made-up data first:

```
python3 site/showcase.py demo/shop
```

Then add `--config demo/shop/growth.json` to the commands. The numbers on this page are from there, so they aren't a benchmark.

## Work out your own CTR curve

```
python3 -m toolkit.run run ctr_curve \
  --start 2026-11-02 --end 2026-11-29
```

| `position` | `queries` | `impressions` | `ctr` | `curve_ctr` |
|---|---|---|---|---|
| 2 | 5 | 51870 | 0.1162 | 0.1162 |
| 3 | 5 | 33634 | 0.1065 | 0.1065 |
| 4 | 3 | 27497 | 0.0715 | 0.0715 |
| 5 | 5 | 46776 | 0.0554 | 0.0554 |
| 6 | 6 | 39170 | 0.0438 | 0.0438 |
| 7 | 22 | 173184 | 0.03 | 0.03 |

| Column | What it tells you |
|---|---|
| `ctr` | Clicks divided by impressions for the queries at that position |
| `curve_ctr` | The same with any rise further down the page averaged out. The other report uses this one |
| `low_quarter_ctr` and `high_quarter_ctr` | A quarter of the queries are below the first and a quarter are above the second |

Look at the quarters before you use the curve. If they're far apart then position doesn't tell you much about click rate on your
site. They're blank when a position has fewer than 8 queries with 100 impressions, so there's too little there to trust.

Queries with fewer than 10 impressions and anything past position 20 are left out.

Brand queries are left out because nearly everyone clicks them, so they'd make position 1 look far better than it is. Set
`brand_regex` in your config first or they'll still be in there.

## Find pages with a low CTR for their position

```
python3 -m toolkit.run run ctr_gap \
  --start 2026-11-02 --end 2026-11-29
```

| `level` | `key` | `clicks` | `position` | `ctr` | `expected_ctr` | `missing_clicks` |
|---|---|---|---|---|---|---|
| page | https://www.example.com/guides/camp-coffee/ | 574 | 2.0 | 0.0324 | 0.1595 | 2247.2 |

A 3% CTR is good at position 8 and bad at position 2, so a list of pages under some fixed CTR isn't much use. This compares each
query with your other queries at the same position. Then it adds them up for the page.

I built the example so that the coffee guide gets a fifth of the clicks it should. It's the only page that comes up. Its
expected CTR is higher than the 0.1162 in the curve because its own low CTR is left out when it's judged.

A page is only listed if it gets at least a quarter fewer clicks than expected and it does worse than the position below by more
than chance. If your queries at the same position usually differ by more than a quarter, the bar goes up to that. The notes say
what it was. A curve needs plenty of queries at each position, so on a small site treat the list as pages to look at.

Before you rewrite the title, search for it and look:

- An AI Overview, a featured snippet or a box of products above you takes clicks whatever your title says.
- Some searches get their answer on the results page, so nobody clicks anything.
- The title might promise something else to what people want. This is the one you can fix.

If you change some titles then [test it](page-tests.md) against pages you left alone.

## How many clicks would a better position bring?

The `move up` rows in the same report are queries below position 3 that already get the clicks their position should bring.
`extra_clicks_at_3` is what they'd gain at position 3 with the same impressions. Use it to put them in order and don't promise it to
anyone, because it assumes the click rate would follow your curve.

## What this can't tell you

It only has queries that Google names. From the API that can be well under half of your clicks, so [check how much is
missing](anonymised-queries.md). An average position of 5 can also be position 1 on phones and 9 on desktop.
