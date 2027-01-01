# Track keyword rankings with Search Console

See how your average positions move from week to week, for the whole site or for the searches you care about. They're averages over the
times you were shown and not a rank that somebody checked on one day.

## See the whole site

```
python3 -m toolkit.run run ranking_bands \
  --start 2026-06-01 --end 2026-11-29
```

`searches` counts every search that had impressions that week and `same` only the ones that were there every week. Sample output:

| week_start | searches | searches_top_10_pct | same | same_top_10_pct |
|---|---|---|---|---|
| 2026-06-01 | 58 | 74.1 | 58 | 74.1 |
| 2026-07-20 | 82 | 53.7 | 58 | 75.9 |
| 2026-11-23 | 95 | 87.4 | 58 | 79.3 |

Use `same` for a trend. New pages usually start low, so publishing a lot can bring the share of `searches` down.

A search that disappears isn't in `same` any more, so check that `searches` isn't falling too. There's also a column for each
[band of positions](../kb/glossary.md). A position goes to the nearest place, so 3.4 is in the top 3 and 3.6 isn't.

## See what came in and what dropped out

```
python3 -m toolkit.run run ranking_changes \
  --start 2026-07-06 --end 2026-08-02
```

Sample output:

| query | top_3 | top_10 | position_prev | position_now |
|---|---|---|---|---|
| knots for camping | left | | 3.1 | 9.3 |

This compares two periods, so `--compare yoy` works too. A search has to move by half a place or more to count. Otherwise one that
sits at 10.5 would come and go every week.

A search with no impressions isn't counted as a fall, because perhaps nobody searched for it. The notes tell you how many searches were
only there in one of the two periods or had too few impressions to compare.

## Watch the searches that matter

Put them in your config:

```
"watchlist": [
  "knots for camping",
  "camping chair",
  "best tents 2025",
  "tent pole repair"
]
```

Then run this. Without a watchlist you get the 25 searches with the most impressions.

```
python3 -m toolkit.run run query_ranking \
  --start 2026-06-01 --end 2026-11-29
```

Sample output:

| query | position_first_4_weeks | position_last_4_weeks | best_position | volatility | weeks_seen |
|---|---|---|---|---|---|
| knots for camping | 3.1 | 9.2 | 3.1 | 0.31 | 26 |
| camping chair | 8.6 | 7.8 | 6.1 | 1.1 | 26 |
| best tents 2025 | 3.2 | 3.2 | 3.1 | 0.05 | 26 |
| tent pole repair |  |  |  |  | 0 |

`volatility` is how many places the average moves from one week to the next. The camping chair one is high because
[two pages take turns](keyword-cannibalisation.md) for it. Nobody saw the site for the last one, so it has no position at all.

## Look at one device or country

Positions are often different on phones and in other countries, and an average over all of them can move because you were shown somewhere
else. So check one at a time with `--device` and `--country`. It works for all three reports:

```
python3 -m toolkit.run run query_ranking \
  --start 2026-06-01 --end 2026-11-29 \
  --device MOBILE --country gbr
```

The country is the three letter code that Search Console uses.

<details markdown="1"><summary>Use sample data</summary>

Create the sample dataset, which is a made-up site, and reproduce this result:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run run ranking_bands \
  --start 2026-06-01 --end 2026-11-29 \
  --config demo/shop/growth.json
python3 -m toolkit.run run ranking_changes \
  --start 2026-07-06 --end 2026-08-02 \
  --config demo/shop/growth.json
python3 -m toolkit.run run query_ranking \
  --start 2026-06-01 --end 2026-11-29 \
  --config demo/shop/growth.json
python3 -m toolkit.run run query_ranking \
  --start 2026-06-01 --end 2026-11-29 \
  --device MOBILE --country gbr \
  --config demo/shop/growth.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `this needs two whole weeks or more` | The weekly reports leave out the half weeks at both ends, so use a longer range |
| `no named searches` | There's no data for that device or country in these dates. Try it without `--device` and `--country` |
| `not all seven days have data in the weeks of` | Fewer days means fewer searches, so don't read a dip in those weeks as a loss |
| `so it's in no band that week` | Those searches have impressions and no position in your data. Pull those days again |
| `have a position in your data` | The average is only for the impressions with a position. If that's much less than 100% then pull those days again |
| `have no positions` | Discover and Google News don't have any, so use web search |

## What this can't tell you

A week with no impressions is left blank, because it can't tell you whether you dropped out or nobody searched.

It only has the searches that Google names, and [that's not all of them](anonymised-queries.md). Position 1 can also be under an ad or an
AI Overview, so look at your [click rate](ctr-by-position.md) before you celebrate.
