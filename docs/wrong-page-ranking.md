# Why is Google ranking the wrong page?

You built a page for a search and Google shows another one of yours. Give this a list of your searches with the page you want for each, and it
tells you where Google doesn't agree.

The numbers on this page come from an example site with synthetic data. To follow along, create it with this and add
`--config demo/shop/growth.json` to the commands below:

```
python3 site/showcase.py demo/shop
```

## Compare the page you want with the page they see

Make a CSV file with two columns, `query` and `page`. Write each search exactly as it is in Search Console.

```
python3 -m toolkit.run run wrong_page \
  --start 2026-11-02 --end 2026-11-29 \
  --file demo/shop/targets.csv
```

| state | query | impressions | wanted_page | wanted_share_pct | page_shown | shown_position |
|---|---|---|---|---|---|---|
| another page | best tents 2025 | 8710 | https://www.example.com/shop/tents/ | 0.0 | https://www.example.com/guides/best-tents-2025/ | 3.2 |
| not seen | tent pole repair | 0 | https://www.example.com/guides/repair-tent-pole/ |  |  |  |
| the right page | camping chair | 10458 | https://www.example.com/shop/camping-chairs/ | 50.8 | https://www.example.com/shop/camping-chairs/ | 6.2 |

For "best tents 2025" I'd wanted the shop page and Google always shows the guide. And I'd say Google is right, because someone who searches for that
wants a comparison and not a shelf. So the thing to change there is my list.

Look at "camping chair" too. It has the right page, but only for 50.8% of the impressions, so two pages are
[taking turns](keyword-cannibalisation.md).

If two pages have just as many impressions as each other, the state is `level with another page` and `page_shown` has both.

## What to do about it

1. Search for it yourself. If the other results are all guides, then a product page is unlikely to take their place.
2. If the page you want does fit, read both pages next to each other. They may well answer the same thing.
3. See [which pages link to the one you want](internal-links.md) and what the links say.
4. Check that the page you want [is in Google's index](index-status.md).

## If it doesn't work

| What it says | What to do |
|---|---|
| `has two pages, so it's not clear which one you want` | Keep one row for each search |
| `has no searches with a page in it` | Your file needs the columns `query` and `page` |

## What this can't tell you

"Not seen" can mean Google never showed you, or that so few people searched for it that Google
[doesn't name the search](anonymised-queries.md).
