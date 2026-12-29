# Did your site recover after a Google update?

Compare your clicks before, during and after each Google update. Look at whether they were already falling before it started, because the
dates by themselves don't show that the update was the cause.

## See what came back

Start before the first update you want to look at and end on your latest day:

```
python3 -m toolkit.run run update_recovery \
  --start 2026-05-01 --end 2026-11-29
```

Sample output:

| segment | state | clicks_per_day_before | lowest_pct | regained_pct | first_back_week_to |
|---|---|---|---|---|---|
| (all) | back, then down again | 1743.61 | -25.7 | 78.7 | 2026-09-04 |
| guides | back | 952.54 | -46.0 | 97.8 | 2026-09-11 |
| shop | no clear fall | 703.54 | -2.1 |  |  |

These are the rows for one core update in May. Read the groups as well as the total. Here the total is `back, then down again` because the shop
lost clicks in November, long after the guides came back.

| State | What it means |
|---|---|
| `no clear fall` | No week in the first six was under 90% of before and lower than every week of the two months before |
| `still down` | Less than a quarter of the loss has come back |
| `partly back` | A quarter or more has come back |
| `back` | The latest week is at 95% of before or more |
| `back, then down again` | It got to 95% and has fallen since |

## Check that it was the update

It could've been falling already, so look at `change_before_it_pct`. That's what the four weeks before the update did against the four before those.
`last_year_pct` has the same dates last year, and if that fell by about as much then it's probably your season.

A fall that starts more than six weeks after an update isn't put down to it. If two updates overlap then the notes say so, because their effects can't be told apart.

`ask update_impact` shows which pages moved [during each update](questions.md#find-your-question).

<details markdown="1"><summary>Use sample data</summary>

The results on this page are from a made-up site, so don't read them as a benchmark. These commands create it on your computer and
give you the same ones:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run run update_recovery \
  --start 2026-05-01 --end 2026-11-29 \
  --config demo/shop/trends.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `no Google update in the config starts in these dates` | Start earlier, or run `events sync --write` to get Google's latest dates |
| `days since it started, and this needs` | Wait until there are two weeks of data after the update |

## What this can't tell you

It's only timing. A release or a competitor in the same week looks exactly the same, so
[put your own changes on the timeline](dashboard.md#add-a-note-to-the-timeline) and check them too.
