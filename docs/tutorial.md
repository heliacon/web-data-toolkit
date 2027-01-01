# Tutorial: diagnose a drop

Clicks fell on a small demo site in November 2026. Find the first day they fell and the page responsible, then check your answer after step 4. It
takes about 15 minutes and you need the [toolkit's folder](quick-start.md#get-the-toolkit).

```
python3 -m toolkit.demo
```

That makes two years of web search data for `sc-domain:example.com` in `demo/`, with numbers small enough to check by hand.

## Step 1: check the data

```
python3 -m toolkit.run run overview --start 2026-11-03 --end 2026-11-30 \
  --config demo/config.json
```

```
note: cross-check: url-table clicks differ from site-table clicks by 0.0% (tolerance 1.0%) - ok
```

Search Console keeps a site table and a page table and adds them up differently. On a real site they'll rarely match exactly. If they're
more than 1% apart, look for missing days first. With a local copy, pull those dates again and run this once more.

## Step 2: ask why clicks changed

```
python3 -m toolkit.run ask traffic_change --start 2026-11-03 --end 2026-11-30 \
  --config demo/config.json
```

It compares against the 28 days before, which are 6 October to 2 November. There's a short summary at the top and
the full findings are below it. These are the ones we care about:

```
1. Clicks per day 25.71 -> 10.5 (-59.2%) ...
5. Of the click change (-15.21/day), -3.66 comes from impressions and -11.55 from click rate (24% / 76%).
8. Outlier days in the comparison period: 2026-10-20 (315 clicks, robust z 22.34).
9. Sensitivity: without those outlier days the change is -30.0% (with them -59.2%).
10. Google updates overlapping the two periods: spam 2026-09-24..2026-10-08; core 2026-11-10..2026-11-24; ...
```

About half of the fall is one day in October. Without it, clicks went from 15 to 10.5 a day, which is -30.0%.
The playbook gives you both figures because you shouldn't drop a day from the final numbers until you know what caused it.

Most of the change is click rate, so people were still seeing the pages and just weren't clicking on them as much. There's
a core update in there as well, but we'll come back to that.

## Step 3: explain the odd day

```
python3 -m toolkit.run run outlier_drivers --day 2026-10-20 \
  --start 2026-10-06 --end 2026-11-02 \
  --config demo/config.json
```

```
day 2026-10-20  page  https://example.com/spike  300.0  0.0  300.0 ...
```

One page and one query account for the whole thing. On a real site this is where you'd go and ask around: was there a
newsletter, did something take off on social, was it a bot? Save whatever you find with `event add` so you don't have to
work it out again next time.

## Step 4: drill down with statistics

```
python3 -m toolkit.run ask diagnose --start 2026-11-10 --end 2026-11-30 \
  --config demo/config.json
```

`diagnose` tests each level and only goes deeper if the change is real. Shortened a bit, it says:

```
1. Level 0 - did clicks change? 29.3 -> 9.0 clicks/day ... beyond normal day-to-day variation (p<0.001, below 0.05)
3. Level 0 - outlier days: 2026-10-20 (315 clicks, robust z 16.76). Without them: 15.0 -> 9.0 clicks/day (-40.0%
4. Level 1 - through what? ... mostly click rate. Next: ranking or presentation.
5. Level 2b - ranking or presentation? CTR 0.1640 -> 0.0600 (-0.1040): -0.0013 from position mix ...,
   -0.1027 from click rate at the same position ...
9. Level 3 - inside depth1 without the outlier days (2026-10-20): pages https://example.com/a -6; queries q -6.
10. Level 4 - when? The strongest step is on 2026-11-10 (15.0 -> 9.0 clicks/day, medians, p<0.001).
   Events within 3 days: google core update (2026-11-10..2026-11-24).
```

Level 0 gives you the drop with the spike day (-69.3%) and without it (-40.0%). These don't match step 2 because we're
looking at 21 days here instead of 28.

The position didn't move here, so it isn't a ranking loss. Something changed
about how the result looks or what people want when they search, such as the title, the snippet, the SERP features or the intent.

Level 3 names page `/a` once the spike is out of the way. Level 4 finds the day it started and uses medians to do it,
so October's spike can't drag the date around.

## Check your answer

<details markdown="1"><summary>Show the answer</summary>

Page `/a` lost 6 clicks a day from 10 November without moving position. One odd day in October makes the fall look a lot worse than it was. This is
what's in the demo:

| Item | Every day | Except |
|---|---|---|
| Page `/a` | 10 clicks, 100 impressions, position 4 | 4 clicks a day from 10 November 2026 |
| Page `/a/b` | 5 clicks, 50 impressions, position 4 | |
| Brand query `acme shoes` | 4 clicks, 20 impressions | |
| Page and query `spike` | nothing | 300 clicks, 600 impressions on 20 October 2026 |

</details>

## Step 5: test the update timing

Google updates come last, because you want to know that the data is sound and that there's a fall to explain first.

```
python3 -m toolkit.run ask update_impact --start 2026-10-01 --end 2026-11-30 \
  --config demo/config.json
```

```
3. core update 2026-11-10..2026-11-24 [overlaps core 2026-11-24: the two cannot be separated]:
   clicks per day -6.00 against the 2026-10-26..2026-11-09 days before; ...
   top pages: https://example.com/a -6; https://example.com/a/b +0.
```

Page `/a` moved during the update and hadn't moved in the days before it, so the timing fits. If you'd shipped a new
template on 10 November it'd look exactly the same though, which is why the toolkit won't tell you the update did it.

If you want to look closer, `update_drivers` checks each page against a control period and draws them on a scatter chart.
Pages that only moved during the update sit on the vertical line.

## Step 6: see it

```
python3 -m toolkit.run render runs/<the folder after saved: in step 4>
```

Open `report.html` in that folder. The findings and limits are at the top, followed by a chart and a table for each report.
If you'd rather draw your own charts, there's a `chart.csv` and a Vega-Lite `chart.vl.json` next to most of them.

## Step 7: catch numbers that change later

Google can revise its data and imports go wrong, so save a finished month and check it before you report again:

```
python3 -m toolkit.run record --start 2026-10-01 --end 2026-10-31 --label "October 2026" \
  --config demo/config.json
python3 -m toolkit.run check \
  --config demo/config.json
```

```
ok      October 2026 (WEB): recorded {... 'clicks': 765, 'impressions': 5250 ...}
```

That's 31 days of 15 clicks plus the 300 from the spike. If October ever comes back with a different number, `check` will
tell you before someone in a meeting does.

`check` exits with code 0 when every period is the same, 3 when one changed and 1 when one couldn't be measured. A period without any data isn't
recorded, because a later check of it would always pass.

## What the steps found

| Question | Answer | From |
|---|---|---|
| Is the data sound? | Yes, the two tables agree | Step 1 |
| How big is the fall? | -30.0% without the October spike and -59.2% with it | Step 2 |
| Impressions or click rate? | Mostly click rate | Steps 2 and 4 |
| Ranking or presentation? | Presentation, since click rate fell at the same position | Step 4 |
| Where? | Page `/a` | Steps 4 and 5 |
| When? | 10 November 2026 | Step 4 |
| Was it a Google update? | The timing fits but that's all we know | Step 5 |

The same steps work on your own data and [the prompt library](prompts.md) has a prompt for each if you're using an agent.
