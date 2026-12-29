# Find content gaps with Search Console

Search Console can show you topics where people already see your site but you don't have a proper page for them yet. This finds the ones
that are growing.

The numbers on this page come from an example site with synthetic data. To follow along, create it with this and add
`--config demo/shop/mixed.json` to the commands below:

```
python3 site/showcase.py demo/shop
```

## Find topics without a clear page

```
python3 -m toolkit.run run content_gaps \
  --start 2026-11-02 --end 2026-11-29
```

| topic | queries | impressions_per_day_now | impressions_per_day_prev | position | pages | main_page_share_pct |
|---|---|---|---|---|---|---|
| bag | 6 | 1428.1 | 562.4 | 13.4 | 4 | 32.4 |
| walking pole | 4 | 1378.1 | 876.9 | 10.5 | 3 | 49.3 |
| headtorch | 3 | 807.2 | 337.2 | 10.8 | 2 | 58.5 |
| cool box | 3 | 698.3 | 282.0 | 14.0 | 2 | 58.9 |

A topic is in the list when all of these are true:

- it had 100 impressions or more in your dates and 20% more a day than in the period before
- its average position is past 10
- none of your pages has 60% of its impressions

If one page does have most of them, that page needs work and a new one would only compete with it. The notes tell you how many topics that is.

The result also has the page Google shows most for the topic, its position and three example searches. Look at that page first. Sometimes
it only needs a section on the subject.

A topic can grow because it's the time of year. To take that out, compare with last year by adding `--compare yoy`.

The topics come from words that your searches share. [Query topics and types](query-topics-and-types.md) explains how that works and how
to set your own.

## If it doesn't work

| What it says | What to do |
|---|---|
| `this needs data in both periods` | Pull the period before your dates too, or use later dates |
| `no named queries in these periods` | There are no searches in these dates, so check your property and your filters |

## What this can't tell you

Search Console only knows the searches your site already appeared for. If you've never written about something then it isn't here,
however many people search for it. You need a keyword tool or your competitors' sites for that.

It doesn't know how many people search for a topic in total, or whether they'd buy anything.
