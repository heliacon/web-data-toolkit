# CTR by position from your own Search Console data

Published click rate curves are an average of other people's sites. What you get at position 3 depends on your searches, your
brand and what Google puts above you, so this works out the curve from your own data and then finds the pages that get fewer
clicks than their position should bring.

The numbers on this page come from an example shop with synthetic data, so please don't read them as a benchmark. If you want
to follow along, create it with this and add `--config demo/shop/growth.json` to the commands below:

```
python3 site/showcase.py demo/shop
```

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
| `curve_ctr` | The same with any rise further down the page averaged out, which is the one `ctr_gap` uses |
| `low_quarter_ctr` and `high_quarter_ctr` | A quarter of the queries are below the first and a quarter are above the second |

Check how far apart the two quarters are before you use the curve, because if there's a big gap then something other than
position is deciding your clicks. They're blank when a position has fewer than 8 queries with 100 impressions, since that's
too few to say.

Brand queries are left out because nearly everyone clicks them and they'd make position 1 look far better than it is, so set
`brand_regex` in your config first. Queries with fewer than 10 impressions and anything past position 20 are left out too.

## Find pages with a low CTR for their position

```
python3 -m toolkit.run run ctr_gap \
  --start 2026-11-02 --end 2026-11-29
```

| `level` | `key` | `clicks` | `position` | `ctr` | `expected_ctr` | `missing_clicks` |
|---|---|---|---|---|---|---|
| page | https://www.example.com/guides/camp-coffee/ | 574 | 2.0 | 0.0324 | 0.1595 | 2247.2 |

A 3% CTR is good at position 8 and bad at position 2, so a list of pages under some fixed CTR isn't much use. This compares
each query with your other queries at the same position and then adds them up for the page.

I built the example so that the coffee guide gets a fifth of the clicks it should and it's the only page that comes up. Its
expected CTR is higher than the 0.1162 in the curve because a query is never compared with itself, so the guide's own low CTR
isn't in there pulling it down.

To be listed, a page has to get at least a quarter fewer clicks than expected and do worse than the position below it by more
than chance. If your queries at the same position usually differ by more than a quarter then the bar goes up to match and the
notes tell you what it was. The curve needs plenty of queries at each position, so on a small site some of the pages it lists
will have nothing wrong with them.

Search for the query yourself before you rewrite the title, because there are a few reasons people might not click:

- There's an AI Overview, a featured snippet or a box of products above you, which takes clicks whatever your title says.
- The answer is already on the results page, so nobody needs to click anything.
- The title promises something other than what people want, which is the one you can fix.

If you do change some titles then leave some similar pages alone, so you can [test whether it worked](page-tests.md).

## Find queries just off page one

```
python3 -m toolkit.run run near_page_one \
  --start 2026-11-02 --end 2026-11-29
```

| `query` | `page` | `clicks` | `impressions` | `position` | `extra_clicks` |
|---|---|---|---|---|---|
| buy hiking sock | https://www.example.com/shop/hiking-sock/ | 124 | 14213 | 15.7 | 248.0 |
| buy compass | https://www.example.com/shop/compass/ | 75 | 10629 | 13.8 | 203.2 |
| hammock | https://www.example.com/shop/hammock/ | 106 | 11709 | 10.6 | 200.4 |

These are the queries past position 10 and up to 20 that had 100 impressions or more. `extra_clicks` is what the same
impressions would bring around position 8, using your own click rate for positions 7 to 9. If you have too few queries at those
positions it says so and gives you nothing, because a guess would be worse.

[`ask opportunities`](pages-to-work-on.md) puts these in one list with your low CTR and fading pages.

## How many clicks would a better position bring?

The `move up` rows in the same report are queries below position 3 that already get the clicks their position should bring.
`extra_clicks_at_3` is what they'd gain at position 3 with the same impressions. It assumes the click rate would follow your
curve, so it's good for deciding which ones to work on first but I wouldn't promise the number to anyone.

## If it doesn't work

| What it says | What to do |
|---|---|
| `no named query has` | There isn't enough data for a curve, so use more days |
| `around position` | You have too few queries at positions 7 to 9 for `near_page_one`, so use more days |
| `no data for` | The site in your config isn't the one in your data. The message lists the ones it has, so copy the right one into `site_url` |

## What this can't tell you

It only has the queries that Google names, which can be well under half of your clicks if you use the API, so [check how much
is missing](anonymised-queries.md). Averages hide things as well, since an average position of 5 could be position 1 on
phones and 9 on desktop.
