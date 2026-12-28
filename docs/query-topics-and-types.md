# Group and classify Search Console queries

A list of 10,000 queries doesn't tell you much. Put them into topics or types and you can see what people want from you and which part
is growing.

You can try it on made-up data first:

```
python3 site/showcase.py demo/shop
```

Then add `--config demo/shop/growth.json` to the commands. The numbers on this page are from there, so they aren't a benchmark.

## Let it find the topics

```
python3 -m toolkit.run run topics --compare yoy \
  --start 2026-11-02 --end 2026-11-29
```

| `topic` | `queries` | `clicks_per_day_prev` | `clicks_per_day_now` | `clicks_change_per_day` |
|---|---|---|---|---|
| tent | 3 | 115.57 | 71.32 | -44.25 |
| (no topic) | 20 | 285.21 | 285.89 | 0.68 |
| (brand) | 1 | 64.43 | 70.43 | 6.0 |
| camping | 19 | 122.61 | 132.5 | 9.89 |
| repair | 10 | 55.29 | 88.04 | 32.75 |
| clean | 10 | 57.39 | 101.18 | 43.79 |
| pack | 8 | 13.36 | 66.21 | 52.86 |
| store | 12 | 110.79 | 167.54 | 56.75 |
| choose | 12 | 45.75 | 120.36 | 74.61 |

It takes the word or pair of words that covers the most impressions, puts those queries in a topic and starts again with the rest. Each query is
in one topic, so the rows add up to your total for named queries. Plurals go with the singular.

A topic needs at least 3 queries and there are 30 at most. A word that's in more than a quarter of your impressions only counts as part
of a pair. Everything left over is in `(no topic)`.

It goes by the words and not the meaning, so read the `examples` column. `boots` and `footwear` will be two topics.

## Sort queries by type

```
python3 -m toolkit.run run query_types --compare yoy \
  --start 2026-11-02 --end 2026-11-29
```

| `query_type` | `clicks_per_day_prev` | `clicks_per_day_now` | `impression_share_pct` |
|---|---|---|---|
| other | 218.5 | 168.46 | 17.8 |
| comparison | 162.79 | 118.29 | 5.8 |
| buying | 109.79 | 108.54 | 11.5 |
| brand | 64.43 | 70.43 | 0.8 |
| question | 314.89 | 637.75 | 64.0 |

| Type | Queries with words like |
|---|---|
| `brand` | Your `brand_regex` |
| `follow_up` | `yes please` or `show me more`, which are nearly always [from AI Mode](ai-search.md) |
| `local` | near me, open now |
| `buying` | buy, price, cheap, delivery |
| `comparison` | best, vs, review, alternative |
| `question` | how, what, can, is |
| `other` | None of those |

The first one that matches wins, in that order. So `best tent near me` is `local`.

This is a list of words and not a model. It can't tell that `40l rucksack` is someone shopping, so plenty will be in `other`.
That's more honest than guessing.

## Use your own

Once you like some topics, fix them so that they're the same every month. Put them in `query_groups` in `toolkit/config.json` and use `run query_groups`:

```
"query_groups": {
  "topics": {
    "order": ["tents", "boots"],
    "patterns": {
      "tents": "\\b(tents?|tarps?)\\b",
      "boots": "\\b(boots?|shoes?)\\b"
    },
    "other": "other"
  }
}
```

`\\b` is the edge of a word, so `tent` doesn't match `content`.

To change the types, add `query_types` to the config in the same shape as `topics` above, with your own order and patterns. You need this if your
searches aren't in English.

## What this can't tell you

It only has [queries that Google names](anonymised-queries.md). A topic can go up because more people searched and not because you
did better, so look at `position_now` as well.
