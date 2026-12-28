# How much Search Console data is missing? Anonymised queries

Google doesn't show queries that only a few people searched for. If you add up the clicks in a query report, you get less than your
real total. On some sites it's most of them. This measures how much is missing on yours.

## Get the full totals

If you use the API, run this once after the [normal pull](quick-start.md#part-2-connect-your-own-data):

```
source .venv/bin/activate
cd GSC-setup
python basic_totals.py
cd ..
```

It asks Google for the date and nothing else, so no clicks are left out. It gets up to about 16 months in one request, starting from your `START_DATE`. The bulk export has every click already, in
rows with `is_anonymized_query`.

## Measure what's missing

```
python3 -m toolkit.run run coverage \
  --start 2026-10-26 --end 2026-11-29
```

To try it on made-up data, run `python3 site/showcase.py demo/shop` first and add `--config demo/shop/growth.json`.

| `week_start` | `named_clicks` | `all_clicks` | `named_click_pct` | `named_impression_pct` |
|---|---|---|---|---|
| 2026-10-26 | 8118 | 13139 | 61.8 | 70.2 |
| 2026-11-02 | 7988 | 12871 | 62.1 | 70.4 |
| 2026-11-09 | 7839 | 12528 | 62.6 | 70.7 |
| 2026-11-16 | 7565 | 12231 | 61.9 | 70.7 |
| 2026-11-23 | 7505 | 12101 | 62.0 | 71.7 |

The percentages are what's left after Google hides the rest. Sites with lots of long and unusual searches lose the most. On a very big site some of the gap can also be the API's limit of 50,000 rows a day. The pull warns you when you reach it.

## What it means for your reports

| Report | What to do |
|---|---|
| Total clicks and impressions | Use the full totals and never the sum of your queries |
| Top queries, brand split and topics | Fine for comparing queries with each other. Say that it's only the named ones |
| Clicks for a page | From the API these come from the named queries too. [`basic_ai_pull.py`](ai-search.md#get-the-generative-ai-data-from-the-api) has the full figure for each page from 18 May 2026 |
| Lost queries | A query can disappear because fewer people searched for it, so Google stopped naming it |

If the percentage moves from one week to the next, some of the change in your query reports comes from what Google names. Check this before you explain a fall in non-brand
clicks.

## Can you get the hidden queries back?

No. Google leaves them out to protect the people searching. You can see which pages got those clicks but not the words.
