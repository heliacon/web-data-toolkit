# How to do a content audit with Search Console data

A content audit usually starts with a spreadsheet of every page and ends with somebody deleting half of them. This sorts your pages by
what the search data says about each one, gives you the reason and leaves the decision to you. It never tells you to delete a page.

The numbers on this page come from an example site with synthetic data. To follow along, create it with this and add
`--config demo/shop/growth.json` to the commands below:

```
python3 site/showcase.py demo/shop
```

## Sort your pages

Give it a list of your pages, because Search Console doesn't know about the ones Google never showed. A sitemap works, and so does a
CSV file from your CMS:

```
python3 -m toolkit.run ask content_audit \
  --start 2026-11-02 --end 2026-11-29 \
  --file demo/shop/pages.csv
```

The file needs a column called `url`. If it has one called `published` with dates like 2026-11-30, that decides which pages are new.
You can also put the file in your config as `"files": {"pages": "pages.csv"}`.

It says how many pages are in each group, how many clicks they have and names the first three. This is what you get for the example:

| Group | Pages | Clicks |
|---|---|---|
| Check indexing | 4 | 141 |
| No data | 2 | 0 |
| Seasonal | 1 | 3 |
| Refresh | 3 | 1,403 |
| Consolidate | 1 | 98 |
| Improve | 15 | 1,529 |
| Review | 1 | 0 |
| Protect | 45 | 23,057 |
| Leave | 30 | 4,666 |

Every page is in `audit_pages` in the run folder, with its group and the reason. Use the latest 28 days for your dates. It reads up to 16
months back by itself.

## What each group means

A page goes in the first group that fits, in this order:

| Group | What it found | What to do |
|---|---|---|
| Check indexing | Google doesn't have the page in its index or it chose another one | [Inspect it](index-status.md) before anything else |
| No data | It's in your list and no search showed it | See whether other pages link to it and it's in your sitemap |
| Too early | It's less than 90 days old | Look again in three months |
| Seasonal | It's down from its best but was just as low this time last year | Get it ready before [its season](seasonal-calendar.md) |
| Refresh | It has been [losing clicks for months](content-decay.md) | See what changed on the page or in its results |
| Consolidate | It [takes turns with another page](keyword-cannibalisation.md) for the same search | Read them side by side. Two pages can both have a reason to exist |
| Improve | It has a [low click rate for its position](ctr-by-position.md) or it's just off page one | Look at the title and at what ranks above it |
| Review | It redirects, Google hardly shows it or its clicks stopped | Read the reason beside it |
| No traffic | Google shows it and nobody clicked in all of your data | See whether people reach it another way |
| Protect | It's one of the pages behind 80% of your clicks | Take care when you change it |
| Leave | It has some clicks and nothing stands out | Nothing |

No data and no traffic aren't the same thing. One was never shown and the other was shown and not clicked.

The index check only counts if you've run `GSC-setup/basic_index_check.py`. Without it, the limits say so.

## See everything about every page

`page_list` has the figures behind it, with the first and last day Google showed each page:

```
python3 -m toolkit.run run page_list \
  --start 2026-11-02 --end 2026-11-29 \
  --file demo/shop/pages.csv
```

| page | clicks | impressions | clicks_all | seen |
|---|---|---|---|---|
| https://www.example.com/ | 1972 | 6537 | 37559 | in these dates |
| https://www.example.com/guides/checklist/ | 0 | 0 | 0 | never |

## If it doesn't work

| What it says | What to do |
|---|---|
| `none of the pages in your list are in the data` | The addresses in your file are for another site or another version of it, so compare one with Search Console |
| `is a list of sitemaps` | Use one of the sitemaps in it |
| `has no column for` | Call the column with the addresses `url` |

## What this can't tell you

It doesn't read your pages, so it can't say whether one is good, out of date or a copy of another. Search data doesn't know what a page
is for either. A returns policy with no clicks from Google can still be a page you need.

Pages in `No data` may have been shown a few times for searches that [Google doesn't name](anonymised-queries.md).
