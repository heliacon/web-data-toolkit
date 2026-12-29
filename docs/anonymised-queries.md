# How much Search Console data is missing? Anonymised queries

Compare your daily totals with the clicks on searches that Google names. The difference is how much is missing from your query reports,
because Google doesn't show you the searches that only a few people made.

## Get the full totals

| Your data | What to do |
|---|---|
| API | Run the script below once after the [normal pull](quick-start.md#part-2-connect-your-own-data) |
| Bulk export | Nothing. The rows without a query are already in it, marked `is_anonymized_query` |

```
source .venv/bin/activate
cd GSC-setup
python basic_totals.py
cd ..
```

It asks Google for the date and not for the query, so the totals include the clicks on searches that aren't named. One request gets up to
about 16 months, starting from your `START_DATE`.

## Measure what's missing

```
python3 -m toolkit.run run coverage \
  --start 2026-10-26 --end 2026-11-29
```

Sample output:

| `week_start` | `named_clicks` | `all_clicks` | `named_click_pct` | `named_impression_pct` |
|---|---|---|---|---|
| 2026-10-26 | 8118 | 13139 | 61.8 | 70.2 |
| 2026-11-02 | 7988 | 12871 | 62.1 | 70.4 |
| 2026-11-09 | 7839 | 12528 | 62.6 | 70.7 |
| 2026-11-16 | 7565 | 12231 | 61.9 | 70.7 |
| 2026-11-23 | 7505 | 12101 | 62.0 | 71.7 |

The percentages are what's left after Google hides the rest. Sites with lots of long and unusual searches lose the most. The
API also stops at 50,000 rows a day, so on a very big site some of the gap comes from that and the pull warns you when you
reach it.

## What it means for your reports

| Report | What to do |
|---|---|
| Total clicks and impressions | Use the full totals, because adding up your queries comes out too low |
| Top queries, brand split and topics | Fine for comparing queries with each other, as long as you say it's only the named ones |
| Clicks for a page | From the API these come from the named queries too. [`basic_ai_pull.py`](ai-search.md#get-the-generative-ai-data-from-the-api) asks for pages without their queries, so nothing is lost to hidden queries. It goes back to 18 May 2026 and Google can still leave out small pages on a big site |
| Lost queries | A query can disappear because fewer people searched for it, so Google stopped naming it |

If the percentage moves from one week to the next then some of the change in your query reports comes from what Google names,
so check it before you explain a fall in non-brand clicks.

<details markdown="1"><summary>Use sample data</summary>

The results on this page are from a made-up site, so don't read them as a benchmark. These commands create it on your computer and
give you the same ones:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run run coverage \
  --start 2026-10-26 --end 2026-11-29 \
  --config demo/shop/growth.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `needs data that isn't in the local database` | Run `basic_totals.py` first |
| `no day has both the full totals and your queries` | The two pulls are for different dates, so run both for the same ones |

## Can you get the hidden queries back?

No, because Google leaves them out to protect the people searching. You can still see which pages got those clicks.
