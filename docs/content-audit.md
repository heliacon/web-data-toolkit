# How to do a content audit with Search Console data

Start with a sitemap or a CSV file with a `url` column and sort every page by what the search data says about it. It doesn't read your
pages, so look at the ones with no search data yourself before you remove anything.

## Sort your pages

Give it a list of your pages, because Search Console has no row for a page without impressions. A sitemap works, and so does a
CSV file from your CMS. Without a list it still runs but it can't show you the pages with no data:

```
python3 -m toolkit.run ask content_audit \
  --start 2026-11-02 --end 2026-11-29 \
  --file pages.csv
```

If the file has a column called `published` with dates like 2026-11-30, that decides which pages are new.
You can also put the file in your config as `"files": {"pages": "pages.csv"}`.

It says how many pages are in each group, how many clicks they have and names the first three. This is from the sample data:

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

`No data` means the page is in your list but has no row in the search data, and `No traffic` means it has impressions and no clicks. Neither is a reason to
remove a page. For `No data`, check the dates, the address and [how many searches Google doesn't name](anonymised-queries.md) before you change anything.

Every page is in `audit_pages` in the run folder, with its group and the reason. Use the latest 28 days for your dates. It reads up to 16
months back by itself.

## What each group means

A page goes in the first group that fits, in this order:

| Group | What it found | What to do |
|---|---|---|
| Check indexing | Google doesn't have the page in its index or it chose another one | [Inspect it](index-status.md) before anything else |
| No data | It's in your list and has no row in the search data | Check the dates, the address and the [searches without a name](anonymised-queries.md). Then see whether other pages link to it |
| Too early | It's less than 90 days old | Look again in three months |
| Seasonal | It's down from its best but was just as low this time last year | Get it ready before [its season](seasonal-calendar.md) |
| Refresh | It has been [losing clicks for months](content-decay.md) | See what changed on the page or in its results |
| Consolidate | It [takes turns with another page](keyword-cannibalisation.md) for the same search | Read them side by side. Two pages can both have a reason to exist |
| Improve | It has a [low click rate for its position](ctr-by-position.md) or it's just off page one | Look at the title and at what ranks above it |
| Review | It redirects, Google hardly shows it or its clicks stopped | Read the reason beside it |
| Not known | There's no page data for your dates, so nothing can be said from its clicks | Pull the days that are missing and run it again |
| No traffic | It has impressions and no clicks in all of your data | See whether people reach it another way |
| Protect | It's one of the pages behind 80% of your clicks | Take care when you change it |
| Leave | It has some clicks and nothing stands out | Nothing |

The index check only counts if you've run `GSC-setup/basic_index_check.py`. Without it, the limits say so.

If days are missing from your page data then the first limit says how many. A page keeps its 0 when it had no clicks on the days you have. When every day is missing there are no clicks to
sort by, so you only get the groups that don't need them.

## See everything about every page

`page_list` has the figures behind it, with the first and last day each page had an impression (`never` means there's no row for it):

```
python3 -m toolkit.run run page_list \
  --start 2026-11-02 --end 2026-11-29 \
  --file pages.csv
```

Sample output:

| page | clicks | impressions | clicks_all | seen |
|---|---|---|---|---|
| https://www.example.com/ | 1972 | 6537 | 37559 | in these dates |
| https://www.example.com/guides/checklist/ | 0 | 0 | 0 | never |

<details markdown="1"><summary>Use sample data</summary>

Create the sample dataset, which is a made-up site, and reproduce this result:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run ask content_audit \
  --start 2026-11-02 --end 2026-11-29 \
  --file demo/shop/pages.csv \
  --config demo/shop/growth.json
python3 -m toolkit.run run page_list \
  --start 2026-11-02 --end 2026-11-29 \
  --file demo/shop/pages.csv \
  --config demo/shop/growth.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `none of the pages in your list are in the data` | The addresses in your file are for another site or another version of it, so compare one with Search Console |
| `is a list of sitemaps` | Use one of the sitemaps in it |
| `has no column for` | Call the column with the addresses `url` |

## What this can't tell you

It can't say whether a page is good, out of date or a copy of another. Search data doesn't know what a page
is for either. A returns policy with no clicks from Google can still be a page you need.

Pages in `No data` may have been shown a few times for searches that [Google doesn't name](anonymised-queries.md).
