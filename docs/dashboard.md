# Use the dashboard

The dashboard runs on your own machine and reads the data you've already pulled. Start it with this and open the address it prints:

```
python3 -m toolkit.run dashboard --serve
```

## Read the top first

Check the dates and the daily averages, then open the pages behind the largest change under **What changed**. **About the data** is next to it and has anything that could make the
numbers wrong, such as missing days, a period that starts on another weekday or a known fault in Google's own data. A number that a fault
affects isn't compared in the tiles or in What changed. The charts and lists still show both periods.

Each tile is an average for a day. Under it you'll see whether the change is larger than the usual differences between days, and you can
open that to read what it means. If the average went one way and the same weekdays went the other then the tile shows both, without a colour, and "Why the figures differ" explains it. Yellow is always something that got worse. Choose a button above the chart, or a tile, to see another metric.

## Look at one part of the site

On BigQuery every new view runs queries that count towards your bill. A page is kept for an hour before it runs them again.

You can choose the dates, what to compare them with, a device, a country, brand or non-brand searches and a page group. Brand needs your
brand name in `query_classes.brand_regex` in the config and the groups are the ones in `segments`.

The same filters work on the command line for the dashboard and for the reports that read your pages and searches:

```
python3 -m toolkit.run run overview \
  --start 2026-11-02 --end 2026-11-29 \
  --device MOBILE --country gbr
```

If nothing matches you get a note that says so. There's also `--brand non-brand`, `--group shop`, `--page` with a whole address and `--query`.

A day when nobody saw that part counts as a day with nothing. It isn't treated as a day without data.

## Open one page

Click any page or paste its address. You get its clicks and position by week for up to a year, the searches it gained and lost, its CTR against
your own usual one, your other pages that show for the same searches, its index status and what it did in each Google update.

The index status is only there for pages you've checked with `basic_index_check.py`, and only in the local database.

## Open one search

Click any search or type one. It has to be written exactly as it is in Search Console. You get its position by week, the pages that
show for it, whether Google switched between them, devices, countries and other searches that show the same pages.

Your filters stay as they are when you open a page or a search. The address in your browser only has a number in it, so nobody can read a search in
a link or in your history. The numbers stop working when you stop the dashboard or
after 40 newer pages, and an old tab tells you so.

## Add a note to the timeline

Open "Add a note to the timeline" at the top of a served dashboard, choose the day and say what happened, such as "new shop templates went live". It goes in your config next to
Google's updates, and you'll see it on the charts, in `impact` and in the [monthly report](monthly-seo-report.md). `event add` does the same from the command line.

## Keep a copy

Leave out `--serve` and you get one HTML file that you can send to somebody. It has the numbers for the dates and filters you give it, but nothing
in it opens a page or a search. Every table has a CSV button in both.

```
python3 -m toolkit.run dashboard \
  --start 2026-11-02 --end 2026-11-29 \
  --page https://www.example.com/shop/camping-chairs/
```

Notes about your site show up on the chart as numbers. Use the form on the page or `event add --date 2026-11-12 --what "new templates"`. To change or remove one, edit
`site_events` in your config.

## If it doesn't work

| What it says | What to do |
|---|---|
| `is in use, perhaps by another dashboard` | Another dashboard is still running. Stop that one or add `--port 0` |
| `is not a three letter code` | Countries are written as in Search Console, so `gbr` and not `uk` |
| `no page group` | Use a name from `segments` in your config |
| `needs your brand name` | Fill in `query_classes.brand_regex` in the config |
| `There's no data for this in the period` | Check the address or the search. Google also leaves out searches that very few people made |

## What this can't tell you

It shows what moved and not why. A Google update at the same time as a fall is timing and not a cause. For the question behind a number, use a
[playbook](questions.md).

Summed URL impressions can be more than the property total, because one result with two of your pages counts once for the property and once for each page. On BigQuery the searches Google doesn't name are in the totals but not in the lists. A local copy from the API doesn't have them at all, so its clicks are lower than in
Search Console, and [it can be a lot](anonymised-queries.md).
