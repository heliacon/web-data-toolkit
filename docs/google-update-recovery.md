# Did your site recover after a Google update?

Knowing that an update hit you is one thing and knowing if you're over it is another. This takes every Google update in your dates
and shows how far clicks fell, how low they got and how much has returned, for the whole site and each page group.

The numbers on this page come from an example site with synthetic data. To follow along, create it with this and add
`--config demo/shop/trends.json` to the commands below:

```
python3 site/showcase.py demo/shop
```

## See what came back

Start before the first update you want to look at and end on your latest day:

```
python3 -m toolkit.run run update_recovery \
  --start 2026-05-01 --end 2026-11-29
```

| segment | state | clicks_per_day_before | lowest_pct | regained_pct | first_back_week_to |
|---|---|---|---|---|---|
| (all) | back, then down again | 1743.61 | -25.7 | 78.7 | 2026-09-04 |
| guides | back | 952.54 | -46.0 | 97.8 | 2026-09-11 |
| shop | no clear fall | 703.54 | -2.1 |  |  |

These are the rows for the core update in May. The guides lost 46% after it and were back in the week to 11 September, while the shop never fell. The total says "back, then down again",
which sounds like the update came back to bite. It didn't, because the shop lost clicks in November for another reason. That's why
it's worth reading the groups and not only the total.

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

A fall that starts more than six weeks after an update isn't put down to it. If two updates overlap, the notes say so and nobody can tell them apart.

`ask update_impact` shows which pages moved [during each update](questions.md#find-your-question).

## If it doesn't work

| What it says | What to do |
|---|---|
| `no Google update in the config starts in these dates` | Start earlier, or run `events sync --write` to get Google's latest dates |
| `days since it started, and this needs` | Wait until there are two weeks of data after the update |

## What this can't tell you

It's only timing. A release or a competitor in the same week looks exactly the same, so
[put your own changes on the timeline](dashboard.md#add-a-note-to-the-timeline) and check them too.
