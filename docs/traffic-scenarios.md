# How much more traffic could better rankings bring?

Estimate the extra clicks from a better position or a better click rate, with your impressions held at what they are now. One query can
be in more than one scenario and it can't get the same clicks twice, so look at each scenario separately and don't add them up.

## Get the figures

```
python3 -m toolkit.run run traffic_scenarios \
  --start 2026-07-06 --end 2026-08-02
```

Sample output:

| scenario | level | queries | clicks | extra_low | extra_high |
|---|---|---|---|---|---|
| to position 8 | all | 35 | 1984 | 4118.1 | 4777.1 |
| back to the old position | all | 1 | 482 | 1960.0 | 2223.8 |
| half the CTR gap closed | all | 1 | 712 | 1522.1 | 1724.7 |

These are for the four weeks you asked for. There are three scenarios:

| Scenario | What it takes |
|---|---|
| `to position 8` | Queries in places 11 to 15, moved to the middle of page one |
| `back to the old position` | Queries whose page is a place or more below where it was in the comparison period |
| `half the CTR gap closed` | Queries that get far fewer clicks than your others at the same position |

## See which queries it comes from

Under each `all` line are the 25 biggest queries, with the page, its position now and the one it would go to:

| scenario | query | position | position_aimed_at | clicks | clicks_low | clicks_high |
|---|---|---|---|---|---|---|
| to position 8 | buy compass | 13.7 | 8 | 115 | 369.1 | 408.9 |
| back to the old position | knots for camping | 9.3 | 3.1 | 482 | 2442.0 | 2705.8 |
| half the CTR gap closed | how to make coffee when camping | 2.1 |  | 712 | 2234.1 | 2436.7 |

Look at the results page for a few of them before you tell anybody a number. If there's an AI Overview or a big shopping block on top,
the low figure is probably still too high.

To compare with last year instead of the four weeks before, add `--compare yoy`. Then the old position is last year's.

## Where low and high come from

It takes your own click rate at the position the query would go to. Not every query does as well as that. So it checks how your
queries do against the others at their position, and low comes from the lower quarter and high from the upper quarter. The notes tell you
what that is for your site.

A query's own click rate counts too, and more so when it has had plenty of impressions. If people hardly click it at 13, they
probably won't at 8 either. But a query is never given fewer clicks than it has now.

Low and high aren't limits. We tried it on made-up sites where the true answer is known. The line for `all` had the truth in its
range on 76% to 100% of them, depending on the kind of site. For one query it was only 33% to 80%, so don't promise anybody a
figure for a single query. The truth was usually nearer to the low figure than to the high one.

<details markdown="1"><summary>Use sample data</summary>

The results on this page are from a made-up site, so don't read them as a benchmark. These commands create it on your computer and
give you the same ones:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run run traffic_scenarios \
  --start 2026-07-06 --end 2026-08-02 \
  --config demo/shop/growth.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `a low and a high figure need` | There are too few queries with enough clicks for a range, so use more days |
| `no named query has` | There are no queries with 10 impressions and a position of 20 or better in these dates, so use more days |
| `because Google shows another page for the query now` | The old position belonged to another page, so there's nothing to go back to. See [keyword cannibalisation](keyword-cannibalisation.md) |
| `because another page of yours is already at that position` | The query wouldn't gain much from a second page, so it's left out |
| `because you have too few other queries at the position to compare with` | Your own click rate there isn't known, so those queries are left out |

## What this can't tell you

It isn't a [forecast](traffic-forecast.md). It doesn't say how likely the move is, how long it takes or what it costs.

Impressions are held still at what they are now. A page that moves up is usually shown more, and next month people may search less.
Brand queries are left out, because their click rate is far higher. So is every query that
[Google doesn't name](anonymised-queries.md), so your real numbers are bigger than the ones here.
