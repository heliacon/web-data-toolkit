# Find content gaps with Search Console

Find growing topics where no single page of yours gets 60% of the impressions. Check which of your pages already cover the topic before
you write another one.

## Find topics without a clear page

```
python3 -m toolkit.run run content_gaps \
  --start 2026-11-02 --end 2026-11-29
```

Sample output:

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

A topic where one page has most of the impressions isn't listed, because a new page could end up competing with it. The notes tell you how many
of those there are.

The result also has the page Google shows most for the topic, its position and three example searches. Look at that page first. Sometimes
it only needs a section on the subject.

A topic can grow because it's the time of year. To take that out, compare with last year by adding `--compare yoy`.

The topics come from words that your searches share. [Query topics and types](query-topics-and-types.md) explains how that works and how
to set your own.

<details markdown="1"><summary>Use sample data</summary>

The results on this page are from a made-up site, so don't read them as a benchmark. These commands create it on your computer and
give you the same ones:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run run content_gaps \
  --start 2026-11-02 --end 2026-11-29 \
  --config demo/shop/mixed.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `this needs data in both periods` | Pull the period before your dates too, or use later dates |
| `no named queries in these periods` | There are no searches in these dates, so check your property and your filters |

## What this can't tell you

Search Console only knows the searches your site already appeared for. If you've never written about something then it isn't here,
however many people search for it. You need a keyword tool or your competitors' sites for that.

It doesn't know how many people search for a topic in total, or whether they'd buy anything.
