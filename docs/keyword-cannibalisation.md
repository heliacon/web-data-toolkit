# Find keyword cannibalisation in Google Search Console

Find the searches where your leading page changes from one week to the next. It's normal for two pages to show for the same search, so
check whether the change cost you clicks before you merge anything.

## Find pages that swap places

```
python3 -m toolkit.run run page_switching \
  --start 2026-05-04 --end 2026-11-29
```

Sample output:

| `query` | `kind` | `switches` | `weeks` | `page_weeks` | `page_position` | `other_weeks` | `other_position` |
|---|---|---|---|---|---|---|---|
| camping chair | swapping | 9 | 30 | 16 | 6.2 | 14 | 9.5 |
| trail running shoes | replaced | 1 | 30 | 15 | 7.4 | 15 | 7.4 |

The page that leads a week is the one with at least 60% of the query's impressions and `switches` is how often that changed.
Give it about six months of data, because it needs at least four weeks with a clear leader and a short period can make a swap
look like a replacement.

| `kind` | What it means |
|---|---|
| `swapping` | A page lost the lead and got it back, so look at these first |
| `replaced` | The lead moved on and never came back, which is what you want after a redirect or a better page |

The report also has both addresses, their CTR and `shared_weeks`, which is how many weeks had no clear leader.

## Decide what to do

Search for the query and read both pages before you change anything:

- If they do the same job, merge them and redirect the weaker one.
- If they do different jobs, make that clear in the titles and link from one to the other with the words people search for.
- If the position and CTR are about the same whichever one shows, leave them alone.

For every query with more than one page, including the ones that never swap, use
[`url_shared_queries.sql`](../queries/url/url_shared_queries.sql).

<details markdown="1"><summary>Use sample data</summary>

The results on this page are from a made-up site, so don't read them as a benchmark. These commands create it on your computer and
give you the same ones:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run run page_switching \
  --start 2026-05-04 --end 2026-11-29 \
  --config demo/shop/growth.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `0 queries found` | No query changed its main page in those dates. Use 3 months or more, because it compares one week with the next |
| `no data for` | The site in your config isn't the one in your data. The message lists the ones it has |

## What this can't tell you

It uses weekly totals, so it won't see a swap that only lasts a day. Both pages can also be right for different people, such
as in two countries or on phones and desktop. Google often shows several of your pages for a brand query, so those are left
out if you've set `brand_regex` in your config.
