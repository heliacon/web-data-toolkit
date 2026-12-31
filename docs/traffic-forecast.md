# Forecast SEO traffic with Google Search Console data

Forecast your weekly clicks and check the forecast errors against earlier weeks. A wider range means it's less certain.

## Forecast the next 28 days

Start from your first day of data, because it needs about 15 months before it can use last year:

```
python3 -m toolkit.run run forecast \
  --start 2025-08-04 --end 2026-11-29
```

Sample output:

| `from` | `to` | `clicks` | `low` | `high` |
|---|---|---|---|---|
| 2026-11-30 | 2026-12-06 | 12024 | 11464 | 12845 |
| 2026-12-07 | 2026-12-13 | 11775 | 11227 | 12579 |
| 2026-12-14 | 2026-12-20 | 12003 | 11444 | 12822 |
| 2026-12-21 | 2026-12-27 | 11716 | 11170 | 12515 |
| 2026-11-30 | 2026-12-27 (total) | 47518 | 45305 | 50761 |

Add `--days 56` to look further ahead, though the range usually gets wider and it needs more history.

The forecast starts the day after your last day of data. If that's before the `--end` you asked for then the first note says so and the label has the dates it's for,
because some of those days may have passed already.

`portfolio forecast --configs a.json,b.json` gives every site the same number of `--days`.

## How it works

It tries three simple methods:

| Method | What it does |
|---|---|
| `recent weeks` | The next weeks will look like the last four |
| `last year` | The same weeks last year, moved up or down by how you're doing against last year now |
| `both` | Halfway between them |

Then it goes back a week at a time, makes each forecast with only what was known at that point and compares it with what
happened. The method with the smallest average error gives you `clicks`. `low` and `high` cover the worst miss in those tests
and whatever the other methods say.

There's no machine learning in it because with 16 months of data there's only a Christmas or two to learn from, so a more
complicated model has very little to learn from.

## Read the notes

The notes give you the average error for each method and what last year did in the same weeks, which is worth knowing before
a season starts. The tests only cover the last few months, so in autumn they can't tell you how well a method does in
January.

## Use every click

The normal API pull leaves out queries that Google doesn't name. Run
[`basic_totals.py`](anonymised-queries.md#get-the-full-totals) first and the forecast will use the full figures, as long as
they're up to date and go back far enough. The bulk export has them already.

<details markdown="1"><summary>Use sample data</summary>

Create the sample dataset, which is a made-up site, and reproduce this result:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run run forecast \
  --start 2025-08-04 --end 2026-11-29 \
  --config demo/shop/growth.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `not enough history to test a forecast` | Start from your first day or ask for fewer `--days` |
| `there were no clicks in the 28 days up to` | Your site had no clicks at all in the last 28 days of your data, so there's nothing to go on. Check `site_url` and the search type, then see if the days before that look right |
| `there's too little history to use last year` | It still gives you a forecast but it can't know about your seasons. It needs 15 months or more with no gaps |

## What this can't tell you

It assumes that things carry on as they are, so it can't see a Google update, a migration, a new competitor or a page you're
about to publish. If your clicks land outside the range then something may have changed and the [tutorial](tutorial.md) shows
you how to find out what.
