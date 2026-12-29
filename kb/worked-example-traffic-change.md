# Worked example: "Why did our clicks drop in November?"

Clicks fell during a Google update, but the dates alone can't establish why. Both answers below come from the same made-up data, which is in
`tests/test_playbooks.py` so you can check every number by hand.

| In the data | What it is |
|---|---|
| `depth1` | Pages one folder deep. The main one goes from 10 to 4 clicks a day on 10 November, during a core update. `/spike` only exists on 20 October |
| `depth2` | Pages two folders deep. There's one and it stays flat |
| Queries | One brand, one non-brand and some anonymised ones |
| 20 October | A spike of 300 clicks |

## 1. A good answer

> **Clicks fell 30%, from 15.0 to 10.5 a day, in web search for 3-30 November against the four weeks before.** You'll see -59%
> in the headline, but that's because of one spike on 20 October with 315 clicks. Unless someone knows what caused it, 30% is the
> fairer number.
>
> - It's all non-brand and all in one group of pages (`depth1`). Brand and the other pages are flat.
> - It's click rate that fell. Leave the spike out and we lost 4.5 clicks a day with no change in impressions
>   (`run contribution --exclude 2026-10-20`). Position hasn't changed either, so people see the pages and choose them less.
> - It lines up with the November core update (10-24 Nov), although that's only timing so far. `update_impact` will show whether
>   the pages that fell were already falling before it.
> - Nothing happened in the same weeks last year, but one year isn't enough to say whether it's seasonal.
>
> This is web search only, per day over the days with data. The update dates are from the config, so they still need checking
> against Google's Search Status Dashboard with `events sync`.

## 2. A bad answer and what is wrong with it

> "Traffic dropped 59% because of the November core update, which hit our depth1 pages. Rankings fell."

| Claim | Problem |
|---|---|
| "59%" | This includes the spike on 20 October and it's only 30% without it |
| "because of the core update" | The dates overlap but nobody's checked whether the pages were already moving |
| "rankings fell" | Average position didn't change and it's all click rate once you leave out the spike |
| No dates, search type or limits | You can't tell what was compared with what |

## 3. Pick the playbook

The question is why clicks changed, so that's `traffic_change`:

```
python3 -m toolkit.run ask traffic_change --start 2026-11-03 --end 2026-11-30
```

## 4. The playbook's findings

This is FINDINGS.md, shortened but with the same numbers in the same order.

1. Clicks per day 25.71 -> 10.5 (-59.2%); impressions per day 171.4 -> 150.0; CTR 0.15 -> 0.07; average position 4.0 -> 4.0. _(overview)_
2. cross-check: url-table clicks differ from site-table clicks by 0.0% (tolerance 1.0%) - ok. _(overview)_
3. By query class: non-brand -15.21/day (100% of the change); anonymised 0; brand 0. _(query_classes)_
4. By page segment: depth1 -15.21/day (100% of the change); depth2 0. _(contribution)_
5. Of the click change (-15.21/day), -3.66 from impressions and -11.55 from click rate (24% / 76%); this split
   includes the spike day, which also added impressions. _(contribution)_
6. CTR 0.1500 -> 0.0700 (-0.0800): -0.0010 from position mix, -0.0790 from click rate at the same position, +0.0000
   from the anonymised group. _(ctr_drivers)_
7. Distinct pages with impressions 3 -> 2 (-33.3%): the spike page existed only in October. _(reach)_
8. Outlier day in the comparison period: 2026-10-20 (315 clicks, robust z 22.34). _(outlier_days)_
9. Sensitivity: without that day the change is -30.0% (with it -59.2%). _(overview --exclude)_
10. Google updates overlapping the periods: spam 24 Sep-8 Oct; core 10-24 Nov; core 24 Nov-18 Dec. _(config events)_
11. The same two periods last year changed by 0.0%. One earlier year cannot settle seasonality. _(overview, last year)_

Limits: reach compares distinct counts; update dates from the config are timing, not cause; all figures WEB, per day
over the days with data; impressions and position before mid-September 2025 not comparable (an industry-reported break).

## 5. What to run next

```
python3 -m toolkit.run ask update_impact --start 2026-10-01 --end 2026-11-30
```

On this data it shows the depth1 page losing 6 clicks a day during the core update compared with the same number of days before it, and the
weekly trend steps down in the week it started. That's enough to say the fall started during the update, although something else
that week could still have caused it.
