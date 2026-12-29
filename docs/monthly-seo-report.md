# Make a monthly SEO report from Search Console

One command makes the report you'd otherwise put together by hand each month. You get a page to open in your browser, the same text in Markdown and
the numbers in a CSV file.

The numbers on this page come from an example site with synthetic data. To follow along, create it with this and add
`--config demo/shop/growth.json` to the commands below:

```
python3 site/showcase.py demo/shop
```

## Make the report

```
python3 -m toolkit.run ask monthly_report --month 2026-11
```

It has these parts:

| Part | What's in it |
|---|---|
| Clicks and impressions | Per day, against the days before and the same weekdays last year, and whether the change is more than normal |
| What Search Console shows | All of its clicks. The rest of the report only has the searches Google names, so its clicks are lower |
| Without your brand | The same without searches for your name |
| Winners and losers | The three pages that gained most and the three that lost most |
| What happened | Google updates, your own releases and the page tests that were running |
| What to look at next | Three pages from the [list of pages to work on](pages-to-work-on.md) |
| Limits | Missing days, a month that isn't complete and known faults in Google's data |

Everything is per day, so February and March can be compared. For the example the clicks fell 7.1% against the days before but they're up 26.4% on last year, so
one without the other would give people the wrong idea. Search Console itself shows 1,784 clicks a day, because it also counts searches that it doesn't name. For that line run
[`basic_totals.py`](anonymised-queries.md) first. The clicks beside the pages to work on are what they could bring and not a forecast.

The folder has these files:

| File | What it's for |
|---|---|
| `report.html` | The page to send or print. Each line links to the table it came from |
| `FINDINGS.md` | The same in text, to paste into an email or a document |
| `monthly_numbers/result.csv` | The numbers with the report each one came from. `not_compared` names the ones that a known fault in Google's data makes unsafe to compare. The folder name starts with the time |

The report has your pages and searches in it. If it's going to somebody who shouldn't see the searches, use
[pack with `--redact-queries`](ways-to-run.md).

## Make it every month

It uses the days you have, so wait until the third or fourth. This runs it on the 4th at 8:00 for the month before, on Linux:

```
0 8 4 * * cd ~/web-data-toolkit && python3 -m toolkit.run ask monthly_report --month $(date -d "last month" +\%Y-\%m)
```

On a Mac the date is `$(date -v-1m +\%Y-\%m)`.

## See all your sites on one page

If you look after a few sites, give it a folder of configs or a list with commas:

```
python3 -m toolkit.run sites --configs a.json,b.json
```

Each site has what to look at, its last day with data, clicks a day against the 28 days before, the odd days and a small chart. A name opens that site's dashboard.
Sites that couldn't be measured come first, then the ones with old data and then the ones that fell most. "Clicks fell more than normal" means it's more than day-to-day
variation. If two configs are for the same property, the name of the config is under it. On BigQuery every site runs the queries of a dashboard, so look at what that costs you before you put it on a timer.

## If it doesn't work

| What it says | What to do |
|---|---|
| `couldn't be worked out` | It's in the limits with the reason, and the rest of the report is still right. It's often last year's data that's missing |
| `no site could be measured` | The reason for each site is under it |

## What this can't tell you

It says what changed and what else happened in those weeks. It never says that one caused the other. For a change you need to explain, run
[`ask diagnose`](tutorial.md).
