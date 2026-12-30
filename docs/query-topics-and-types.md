# Group and classify Search Console queries

There are two ways to start:

- **Discover topics automatically** from the words your searches share. A topic needs at least three searches.
- **[Define categories](#use-your-own)** of your own in the config, or use the types that come with it, such as questions and comparisons.

## Let it find the topics

```
python3 -m toolkit.run run topics --compare yoy \
  --start 2026-11-02 --end 2026-11-29
```

Sample output:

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

It finds the word or pair of words that covers the most impressions, puts those queries in a topic and starts again with
what's left. Each query is only in one topic, so the rows add up to your total for named queries. Plurals count as the same
word.

A topic needs at least 3 queries, you get 30 topics at most and everything left over goes in `(no topic)`. A word that's in
more than a quarter of your impressions only counts as part of a pair, because on its own it would swallow everything else.

It matches words without knowing what they mean, so `boots` and `footwear` will be two topics. The `examples` column shows
you what ended up in each one.

## Sort queries by type

```
python3 -m toolkit.run run query_types --compare yoy \
  --start 2026-11-02 --end 2026-11-29
```

Sample output:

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
| `follow_up` | `yes please` or `show me more`, and single words such as `photos`. [What that can tell you](conversational-queries.md#how-the-signals-did-on-one-site) |
| `local` | near me, open now |
| `buying` | buy, price, cheap, delivery |
| `comparison` | best, vs, review, alternative |
| `question` | how, what, can, is |
| `other` | None of those |

The first type that matches wins, in that order, so `best tent near me` is `local`.

It's only a list of words, so it can't tell that someone typing `40l rucksack` is shopping and you'll get plenty in `other`.

## See the searches behind each type

`query_types` gives you totals. This lists the searches themselves, so you can find the questions, comparisons and long searches people use and the page each one goes to:

```
python3 -m toolkit.run run query_type_searches \
  --start 2026-11-02 --end 2026-11-29
```

It has the 25 with most impressions for each type. `long` is a search of five words or more that didn't fit another type.

## Find topics that are taking off

One busy week isn't a trend. This looks at the last 12 weeks in three parts and only lists a topic when each part has at least 10% more impressions than the one before:

```
python3 -m toolkit.run run rising_topics \
  --start 2026-11-02 --end 2026-11-29
```

In the sample data it finds "heated vest", up 47.1%, and leaves out a meteor shower that everybody searched for in one week. `season` says whether it grew at the same time last
year too, and `with` tells you if your position got better, because then the growth may be yours and not a trend.

It only knows searches you already show up for, so something completely new won't be here.

## Use your own

Once you've found topics you like, put them in `query_groups` in `toolkit/config.json` so that they're the same every month
and use `run query_groups`:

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

`\\b` is the edge of a word, which stops `tent` matching `content`.

You can change the types as well by adding `query_types` to the config in the same shape as `topics` above, with your own
order and patterns. You'll need to if your searches aren't in English.

<details markdown="1"><summary>Use sample data</summary>

Create the sample dataset, which is a made-up site, and reproduce this result:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run run topics --compare yoy \
  --start 2026-11-02 --end 2026-11-29 \
  --config demo/shop/growth.json
python3 -m toolkit.run run query_types --compare yoy \
  --start 2026-11-02 --end 2026-11-29 \
  --config demo/shop/growth.json
python3 -m toolkit.run run query_type_searches \
  --start 2026-11-02 --end 2026-11-29 \
  --config demo/shop/growth.json
python3 -m toolkit.run run rising_topics \
  --start 2026-11-02 --end 2026-11-29 \
  --config demo/shop/trends.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `no named queries in these periods` | The dates are outside your data, or none of the queries in them are named. Try other dates |
| `query_types in the config needs` | Your own types need a list of names in `order` and a regex for each one in `patterns` |
| `no query_groups in the config` | `query_groups` only works with groups that you've set up. `topics` finds them for you |

## What this can't tell you

It only has [queries that Google names](anonymised-queries.md). A topic can also go up just because more people searched for
it, so look at `position_now` to see whether you did any better.
