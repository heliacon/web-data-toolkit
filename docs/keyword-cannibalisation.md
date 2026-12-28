# Find keyword cannibalisation in Google Search Console

Two pages showing for the same query is normal. It's only worth your time if Google can't decide between them and keeps swapping the
one it shows. This finds those queries.

You can try it on made-up data first:

```
python3 site/showcase.py demo/shop
```

Then add `--config demo/shop/growth.json` to the commands. The numbers on this page are from there, so they aren't a benchmark.

## Find pages that swap places

```
python3 -m toolkit.run run page_switching \
  --start 2026-05-04 --end 2026-11-29
```

| `query` | `kind` | `switches` | `weeks` | `page_weeks` | `page_position` | `other_weeks` | `other_position` |
|---|---|---|---|---|---|---|---|
| camping chair | swapping | 9 | 30 | 16 | 6.2 | 14 | 9.5 |
| trail running shoes | replaced | 1 | 30 | 15 | 7.4 | 15 | 7.4 |

It works out which page led each week, which means it had at least 60% of the query's impressions. Then it counts how often the lead
changed. Give it about six months, because it needs at least four weeks with a clear leader and a short period can make a swap look like
a replacement.

| `kind` | What it means |
|---|---|
| `swapping` | A page lost the lead and got it back. These are the ones to look at |
| `replaced` | The lead moved on and never came back. That's what you want after a redirect or a better page |

The report also has both addresses, their CTR and `shared_weeks`, which is how many weeks had no clear leader.

In the example, the shop page for camping chairs sits at position 6 and the guide that keeps replacing it is at 9.5. So every swap costs
clicks.

## Decide what to do

Search for the query and read both pages first.

- **They do the same job.** Merge them and redirect the weaker one.
- **They do different jobs.** Make that clear in the titles and link from one to the other with the words people search for.
- **Both do fine.** If the position and CTR are about the same whichever one shows then leave them alone.

For every query with more than one page, including the ones that never swap, use
[`url_shared_queries.sql`](../queries/url/url_shared_queries.sql).

## What this can't tell you

It uses weekly totals, so it won't see a swap that lasts a day. Both pages can also be right for different people, such as in two
countries or on phones and desktop. It leaves out brand queries if you've set `brand_regex` in your config, because Google often shows several of your pages for those.
