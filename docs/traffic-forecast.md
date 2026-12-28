# Forecast SEO traffic with Google Search Console data

Anyone can draw a line into the future. The useful part is knowing how wrong it usually is. This makes a simple forecast, tests it on
your own past and gives you a range.

You can try it on made-up data first:

```
python3 site/showcase.py demo/shop
```

Then add `--config demo/shop/growth.json` to the commands. The numbers on this page are from there, so they aren't a benchmark.

## Forecast the next 28 days

Give it all your data. It needs about 15 months before it can use last year:

```
python3 -m toolkit.run run forecast \
  --start 2025-08-04 --end 2026-11-29
```

| `from` | `to` | `clicks` | `low` | `high` |
|---|---|---|---|---|
| 2026-11-30 | 2026-12-06 | 12024 | 11464 | 12845 |
| 2026-12-07 | 2026-12-13 | 11775 | 11227 | 12579 |
| 2026-12-14 | 2026-12-20 | 12003 | 11444 | 12822 |
| 2026-12-21 | 2026-12-27 | 11716 | 11170 | 12515 |
| 2026-11-30 | 2026-12-27 (total) | 47518 | 45305 | 50761 |

Add `--days 56` to look further ahead. The range gets wider and the history has to be longer.

## How it works

It tries three simple methods:

| Method | What it does |
|---|---|
| `recent weeks` | The next weeks will look like the last four |
| `last year` | The same weeks last year, moved up or down by how you're doing against last year now |
| `both` | Halfway between them |

Then it goes back in time, one week at a time. At each point it makes the forecast with only what you knew then and compares it with
what happened. The method with the smallest average error is used for `clicks`.

`low` and `high` go as far as the worst miss in those tests and as far as what the other methods say.

There's no machine learning in it. With 16 months of data there's only a Christmas or two to learn from, so a clever model would only be guessing with more
decimals.

## Read the notes

The notes have the average error for each method and what last year did in the same weeks. Read that one before a season starts.
The tests are all from the last few months, so in autumn they can't tell you how well a method does in January.

## Use every click

The normal API pull leaves out queries that Google doesn't name. Run [`basic_totals.py`](anonymised-queries.md#get-the-full-totals)
first and the forecast uses the full figures when they cover all your dates. The bulk export has them already.

## What this can't tell you

It assumes that nothing changes. It can't see a Google update, a migration, a new competitor or a page you're about to publish. If what happens
falls outside the range then something may have changed, so [find out what](tutorial.md).
