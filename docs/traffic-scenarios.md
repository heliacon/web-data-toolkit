# How much more traffic could better rankings bring?

Most estimates use somebody else's click rates, multiply them by a search volume and give you one big number. This uses your own
impressions and your own click rate at each position. You get a low and a high figure, and the queries they come from.

The numbers on this page come from an example site with synthetic data, so please don't read them as a benchmark. If you want
to follow along, create it with this and add `--config demo/shop/growth.json` to the commands below:

```
python3 site/showcase.py demo/shop
```

## Get the figures

```
python3 -m toolkit.run run traffic_scenarios \
  --start 2026-07-06 --end 2026-08-02
```

| scenario | level | queries | clicks | extra_low | extra_high |
|---|---|---|---|---|---|
| to position 8 | all | 35 | 1984 | 4240.4 | 4912.6 |
| back to the old position | all | 2 | 713 | 1994.1 | 2286.5 |
| half the CTR gap closed | all | 1 | 712 | 1522.1 | 1724.7 |

These are for the four weeks you asked for. There are three scenarios:

| Scenario | What it takes |
|---|---|
| `to position 8` | Queries in places 11 to 15, moved to the middle of page one |
| `back to the old position` | Queries that are a place or more below where they were in the comparison period |
| `half the CTR gap closed` | Queries that get far fewer clicks than your others at the same position |

Don't add them up. One query can be in two of them, and it can't get the same clicks twice.

## See which queries it comes from

Under each `all` line are the 25 biggest queries, with the page, its position now and the one it would go to:

| scenario | query | position | position_aimed_at | clicks | clicks_low | clicks_high |
|---|---|---|---|---|---|---|
| to position 8 | hammock | 10.7 | 8 | 140 | 421.8 | 467.4 |
| back to the old position | knots for camping | 9.3 | 3.1 | 482 | 2271.1 | 2516.4 |
| half the CTR gap closed | how to make coffee when camping | 2.1 |  | 712 | 2234.1 | 2436.7 |

Look at the results page for a few of them before you tell anybody a number. If there's an AI Overview or a big shopping block on top,
the low figure is probably still too high.

To compare with last year instead of the four weeks before, add `--compare yoy`. Then the old position is last year's.

## Where low and high come from

It takes your own click rate at the position the query would go to. Not every query does as well as that. So it checks how your
queries do against your own curve, and low is where the lower quarter starts and high is where the upper quarter does. The notes tell you what
that is for your site. A query is never given fewer clicks than it has now.

## If it doesn't work

| What it says | What to do |
|---|---|
| `a low and a high figure need` | There are too few queries with enough clicks for a range, so use more days |
| `no named query has` | There are no queries with 10 impressions and a position of 20 or better in these dates, so use more days |
| `because you have too few other queries at the position to compare with` | Your own click rate there isn't known, so those queries are left out |

## What this can't tell you

It isn't a [forecast](traffic-forecast.md). It doesn't say how likely the move is, how long it takes or what it costs.

Impressions are held still at what they are now. A page that moves up is usually shown more, and next month people may search less.
Brand queries are left out, because their click rate is far higher. So is every query that
[Google doesn't name](anonymised-queries.md), so your real numbers are bigger than the ones here.
