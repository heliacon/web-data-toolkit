# Why is Google ranking the wrong page?

Make a CSV file with two columns, `query` and `page`. This compares the page you want for each search with the one that gets the most
impressions for it.

## Compare the intended and most visible URLs

Write each search in the file exactly as it is in Search Console.

```
python3 -m toolkit.run run wrong_page \
  --start 2026-11-02 --end 2026-11-29 \
  --file targets.csv
```

`not seen` means there's no impression for the search in your data. `level with another page` is a tie, so `page_shown` has both. Sample output:

| state | query | impressions | wanted_page | wanted_share_pct | page_shown | shown_position |
|---|---|---|---|---|---|---|
| another page | best tents 2025 | 8710 | https://www.example.com/shop/tents/ | 0.0 | https://www.example.com/guides/best-tents-2025/ | 3.2 |
| not seen | tent pole repair | 0 | https://www.example.com/guides/repair-tent-pole/ |  |  |  |
| the right page | camping chair | 10458 | https://www.example.com/shop/camping-chairs/ | 50.8 | https://www.example.com/shop/camping-chairs/ | 6.2 |

`another page` means that a different page of yours gets the most impressions. Open both before you decide which one fits, because the page in your
file may be the one to change.

`the right page` can still have a low share. If it's near half, as it is for "camping chair", then two pages may be
[taking turns](keyword-cannibalisation.md).

## What to do about it

1. Search for it yourself. If the other results are all guides, then a product page is unlikely to take their place.
2. If the page you want does fit, read both pages next to each other. They may well answer the same thing.
3. See [which pages link to the one you want](internal-links.md) and what the links say.
4. Check that the page you want [is in Google's index](index-status.md).

<details markdown="1"><summary>Use sample data</summary>

Create the sample dataset, which is a made-up site, and reproduce this result:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run run wrong_page \
  --start 2026-11-02 --end 2026-11-29 \
  --file demo/shop/targets.csv \
  --config demo/shop/growth.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `has two pages, so it's not clear which one you want` | Keep one row for each search |
| `has no search or no page that can be read` | Those rows are left out. Write each page as an address or as a path such as `/tents/` |
| `has no searches with a page in it` | Your file needs the columns `query` and `page` |

## What this can't tell you

"Not seen" can mean Google never showed you, or that so few people searched for it that Google
[doesn't name the search](anonymised-queries.md).
