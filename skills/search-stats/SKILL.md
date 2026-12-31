---
name: search-stats
description: Statistics for Google Search Console (GSC) and organic search data - clicks, impressions, CTR, average position. Tests whether a change is beyond normal day-to-day variation, gives intervals for a change in clicks or CTR, finds when a step started, tests many segments at once and sets alerts against a seasonal baseline. The unit is the day, weekdays are matched, CTR is resampled by day not by impression. Use before calling any search change significant, real, a drop or a spike - for example when the user says impressions dropped, clicks fell, organic traffic is down or rankings slipped, or asks whether a dip is just noise - or when choosing a test for daily search data.
---

# Statistics for search data

Compare whole days and match the weekdays. A test tells you how unusual the change is and it can't tell you the cause.

## Pick two periods you can compare

Say you want to know if November 2026 was worse than October:

| Periods | Weekdays in them | Use them? |
|---|---|---|
| 1 to 30 November and 1 to 31 October | 5 Sundays and 5 Mondays in November. October has 5 Thursdays, Fridays and Saturdays | No. If your site is quiet at weekends, part of the difference is the calendar |
| 2 to 29 November and 5 October to 1 November | 4 of each in both | Yes |

Then test the second pair, for example with `ask diagnose`:

- If p is 0.003, the fall is more than the usual ups and downs. Give its size and range, then look for the cause.
- If p is 0.3, you can't tell the fall from a normal month. That isn't proof that nothing changed.

To test a change to some of your pages, [compare them in pairs with pages you left alone](../../docs/page-tests.md). Two periods of the same pages can't separate your change
from everything else that happened.

## The basics

- Compare days with days, because a single impression or click isn't a separate observation.
- Match the weekdays, so Mondays only get shuffled with Mondays. Otherwise a period that starts on a different day of the week
  can look like a change.
- Work per day, using the days each table really has data for.
- Give the level and the p-value, such as "beyond normal day-to-day variation (p=0.003 < 0.05)". The level is up to the user and
  is 0.05 unless they say otherwise. Don't change it once you've seen the data.
- Give the size and the interval as well, because a change of 0.4% can pass the test and still be tiny.
- When a test finds nothing, there isn't enough evidence to tell the change apart from the usual ups and downs. That isn't proof that
  nothing changed. Give the size and the interval anyway, because a small change, a few days of data or an unsuitable comparison can all
  leave a test undecided.
- The user decides what counts as a big change, so don't invent a threshold for it.

## Which method for which question

| Question | Method | Toolkit |
|---|---|---|
| Did daily clicks change between two periods? | Permutation test on the difference in daily means, shuffled within weekdays | `permutation_test(a, b, days_a, days_b)` |
| How big is the change and how sure are we? | Bootstrap interval for the difference and the % change, with days resampled within weekdays. When a weekday has only one day in a period, whole weekdays are resampled | `bootstrap_diff` |
| Did CTR (or any other ratio) change? | Permutation test that swaps whole days between the periods within weekdays, so a day's clicks and impressions stay together. The interval comes from resampled days | `ratio_test(clicks_a, impr_a, clicks_b, impr_b, ...)` |
| Are these days higher or lower, ignoring one big spike? | Rank test within weekdays, where a spike only counts as one rank | `stratified_rank_test` |
| When did it start? | A split scored on ranks (Pettitt) with a permutation p-value that keeps the weekdays. The levels are medians | `change_point(values, days)` |
| Which of these segments changed? | Test each one, then adjust with Holm and report the adjusted p-value | `holm(pvals)` |
| Are the last few days unusual for this time of year? | Expected clicks from the same weekdays in recent weeks, scaled by how those weeks moved a year ago. It alerts when the fall passes the user's threshold and a test | `toolkit/monitor.py` `alerts` |
| Did the pages that were changed do better than the ones that weren't? | Each group's change against the control's, with pages shuffled between the groups, or swapped within their pairs. The unit is the page and not the day | `test <name>` ([page tests](../../docs/page-tests.md)) |
| What will next month look like? | Three simple forecasts tested on earlier periods with only what was known then. The range covers the worst miss and the other methods | `run forecast` ([forecasting](../../docs/traffic-forecast.md)) |
| Is this CTR low? | The query against your own curve at its position, with the query itself left out. The gap has to be larger than chance for the number of queries tested and larger than the usual difference between queries at one position | `run ctr_gap` ([CTR by position](../../docs/ctr-by-position.md)) |
| Did a release, test or update change anything? | The days after against the same number of days before, matched by weekday and tested. It flags events that overlap | `toolkit/monitor.py` `event_impact` |

The code is in `toolkit/stats.py`. It only needs the Python standard library and uses a fixed seed, so the same data gives the same answer.
<!-- agents -->
Run it. Do not write these tests again.
<!-- /agents -->

## Why not a textbook test

The usual ones don't
fit, because impressions for one query rise and fall together, weekdays behave differently from weekends and one viral day can be bigger than a
month's worth of change.

## What the tests assume

- **One Monday can stand in for another.** The days are shuffled within weekdays, so a steady trend or a season between the two periods counts as
  a change too. It's a real difference but not an event, so compare with last year as well.
- **Each day stands alone.** Real days often follow each other, which gives more false alarms. The [figures are below](#methods-to-avoid-and-why).
- **Both periods are covered in the same way.** Use the same number of days and look at the days with no data first. With a few days a test can
  only find large changes.
- **No single day decides it.** One extreme day can hide a change or look like one, so give the result with and without it.
- **You asked one question.** Holm covers the groups in one result. It doesn't cover the four numbers on the dashboard, or the other dates and
  reports you tried first.
- **It only tests whether something changed.** Google update dates are timing. The splits by impressions, click rate, position or page group are
  arithmetic. Neither proves a cause.
- **Large enough to matter is a separate question.** A test can't answer it, so look at the size and what a click is worth to you.

## Methods to avoid and why

- **A two-proportion z test on CTR.** It treats every impression as independent, so it's far too sure of itself. There's a
  `two_proportion` for reference but use `ratio_test` when you have to decide something.
- **Taking the p-value from a bootstrap of only a few days.** The toolkit did this for CTR and average position up to v1.3.0. On simulated
  data with no change it gave a false alarm every time for one week against one week and about 10% of the time for 28 days, when
  it should be 5%. Swapping days between the periods gives 3% to 7% when the periods are the same length and each day stands
  alone.
- **Treating a result just under the level as settled.** Real days aren't fully independent, because a good day is often followed by
  another. On simulated data with a day-to-day correlation of 0.3 the false alarms were 8% to 11% for CTR and 6% to 10% for
  clicks. At 0.5 they were 15% to 20% and 12% to 18%. They also rise when one period is both shorter and has far fewer impressions a day. If p is close to
  the level, check it on another pair of periods.
- **Reading a one week interval as exact.** With seven days a period the 95% interval holds the true change about 90% of the time,
  so use a longer range if the decision is close. With less than a full week there's no interval at all.
- **A t-test on daily clicks without matching weekdays.** The weekly pattern adds variance and moves the mean when the two periods
  start on different days.
- **A change point based on means.** One extreme day can drag it off, so on the demo data a day with 300 clicks put the start a week
  early ("57.9 -> 11.4") until it was scored on ranks.
- **Dropping outlier days quietly.** Show the figure with and without them and only leave them out for good when you know what
  happened.
- **Averaging average positions.** Add up the position sums and divide by the impressions, using [the formula for average
  position](../search-console-data/SKILL.md#average-position).

## Reading a result

| Output | What you can say |
|---|---|
| The p-value is below the level and the interval doesn't include zero | It's beyond normal day-to-day variation. Give the size and the interval |
| The p-value is above the level | The test can't tell it apart from normal day-to-day variation, which doesn't prove nothing changed. Give the size and the interval. A wide interval means that the test couldn't have seen much |
| A change point within a few days of an event | They happened at about the same time, which doesn't mean one caused the other |
| A segment that's significant until you apply Holm | It doesn't hold up once you allow for testing several segments. Say how many you tested |
| Fewer than 7 days in a period | It won't run the test, so use a longer range |

A test can tell you the change is bigger than the usual ups and downs but it can't tell you why. For that, [work through the causes](../seo-diagnosis/SKILL.md).
