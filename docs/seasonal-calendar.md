# Build a seasonal content calendar from Search Console

Find when each topic starts to rise and when it peaks. You need at least two full years of data. Search Console only keeps 16 months, so
it has to come from the [bulk export](credentials.md) or from a pull you've been running for a while.

## Get the calendar

It looks back up to five years from your end date, whatever your start date is:

```
python3 -m toolkit.run run seasonal_calendar \
  --start 2026-11-02 --end 2026-11-29
```

Sample output:

| topic | prepare_from | starts_to_rise | peak_week | back_to_usual | peak_pct_of_usual |
|---|---|---|---|---|---|
| thermal | 2026-09-07 | 2026-11-02 | 2026-12-21 | 2027-02-08 | 376 |
| tent | 2027-03-01 | 2027-04-26 | 2027-06-14 | 2027-08-02 | 376 |
| sleeping bag | 2027-04-26 | 2027-06-21 | 2027-08-09 | 2027-09-27 | 376 |
| gift | 2027-08-02 | 2027-09-27 | 2027-11-15 | 2028-01-03 | 376 |

The dates are for the next time and are the first day of a week.

| Column | What it is |
|---|---|
| `starts_to_rise` | The first week above the topic's own average |
| `peak_week` | The week with the most clicks |
| `back_to_usual` | The first week that's back at the average |
| `prepare_from` | Eight weeks before it starts to rise. That's a rule of thumb to give Google time to see your changes |
| `alike` | How much the years look like each other. 1 is exactly the same shape |

Each year is measured against its own average, so growth isn't taken for a season. A topic is only in the list when every year has the same shape
and its peak is 30% or more above its average. The notes say how many weren't.

The topics come from words that your searches share, as in [query topics and types](query-topics-and-types.md).

<details markdown="1"><summary>Use sample data</summary>

The results on this page are from a made-up site, so don't read them as a benchmark. These commands create it on your computer and
give you the same ones:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run run seasonal_calendar \
  --start 2026-11-02 --end 2026-11-29 \
  --config demo/shop/years.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `a season takes two full years to see` | It tells you how many months you have. Keep pulling, or use the bulk export |
| `two years can be alike by luck` | It worked, but wait for a third year before you plan around it |

## What this can't tell you

It can't tell a season from something you do yourself at the same time every year, such as a sale. Holidays that move, like Easter,
can be a few weeks out.

It doesn't say how big next year will be. The [forecast](traffic-forecast.md) does that.
