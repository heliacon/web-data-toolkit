# Analysis mistakes and what to do instead

## Four core errors

Each one gives a wrong number from correct data. The [data guide](../skills/search-console-data/SKILL.md) has the Google sources.

<!-- agents -->
Never report these as the user's numbers.

<!-- /agents -->

| Mistake | What it looks like | Right method | Check with this toolkit | Demo number |
|---|---|---|---|---|
| **Site and page impressions mixed** | Page impressions added up to a site total, or site clicks divided by page impressions. One result with 3 of your links is 1 impression by property and 3 by page | Use one table for each calculation: the site table for site totals and the URL table for pages. Say which one you used | `python3 -m toolkit.run run overview --start D1 --end D2` prints a row for each table and a cross-check note | The demo can't show this one, since both tables were built with the same 114,600 impressions over 760 days. The cross-check reads 0.0% |
| **Averages averaged** | `AVG(ctr)` or `AVG(position)` over rows or days, so a tiny row counts as much as a huge one | CTR is `SUM(clicks) / SUM(impressions)`. Position is `SUM(sum_*position) / SUM(impressions) + 1` | `python3 -m toolkit.run sql <report> --start D1 --end D2 \| grep -ic 'avg('` prints 0 | For web search in November 2026 the average of the CTRs is 8.56% and the real one is 7.20%. The overview report has it as `ctr_now` 0.072 |
| **Totals compared over unequal days** | A 31-day month against a 30-day month, or a period with days missing | Divide each total by the days that have data and compare those | `python3 -m toolkit.run run overview --start D1 --end D2` has per-day columns and `sql overview` prints the query that counts the days | August 2026 had 465 clicks in 31 days and September had 450 in 30. The total fell 3.2% but it's 15.0 a day in both |
| **Average position calculated wrongly** | No `+ 1` on a sum that starts at zero, a plain average that ignores impressions, impressions without a position in the divisor, or a position for Discover or Google News | `SUM(sum_position) / SUM(impressions) + 1`, with `sum_top_position` on the site table. If a local copy has rows without a position, only divide by the impressions that have one. Discover and Google News don't have one | `python3 -m toolkit.run sql overview --start D1 --end D2 \| grep -o 'SUM(sum_[a-z_]*position)'` shows the sums it divides | For web search in November 2026 it's 3.0 without the `+ 1` and 4.0 with it. The overview report has `position_now` 4.0 |

## Reproduce these examples

The demo numbers are from 18 Dec 2026. This makes the same data in a folder of its own, and its config is what the commands above need:

```
python3 -m toolkit.demo /tmp/kbf-demo
python3 -m toolkit.run run overview \
  --config /tmp/kbf-demo/config.json \
  --start 2026-11-01 --end 2026-11-30
```

## Other mistakes

| Mistake | What went wrong | Do instead |
|---|---|---|
| **Seasonality from one year** | "Last year's same weeks barely moved, so this isn't seasonal". That was one year and a third one showed the opposite. | Index the same weeks in three years. If you don't have three full years, say you can't tell. |
| **Blaming the update** | A fall that started after a core update was called "the update's impact". | Run `update_impact` to see which pages and queries moved during the rollout and whether they were already moving before it. Until you've done that, you only know the dates overlap. |
| **Assuming visibility held** | "Impressions are flat, so visibility held", when far fewer pages and queries were getting impressions. | Run `reach` before you say anything about visibility. |
| **Switching to your own SQL** | The analysis went from the named reports to hand-written queries and nobody mentioned it. | Use the playbook or report. If you have to write SQL, say so when you do it and save it with a header. |
| **Leaving spike days in** | A few big days in the earlier period made the fall look several points larger than it was. | Run `outlier_days` and show it both ways. Only leave a day out for good when you know what caused it. |
| **Mixing search types** | Web-only figures were compared with figures for all types. | Use one search type for the whole answer and say which it is. |
| **Comparing calendar dates year over year** | 1 Jan-30 Sep against the same dates a year earlier, which has different weekdays in it. | Go back 364 days with `--compare yoy`. |
| **Dividing by calendar days** | The export runs 2-3 days behind, so dividing by the calendar made the latest period look about 10% lower. | Divide by the days that have data. The toolkit does this and tells you when it has. |
| **Grouping by week number** | `%Y-%W` split the week across New Year into two short weeks. | Group weeks by their Monday. |
| **Losing position 10.5** | `BETWEEN 11 AND 20` missed every average between 10 and 11. | Use `> 10 AND <= 20`. |
| **Dropping anonymised rows from the footprint** | Filtering them out of the whole query also threw away their clicks and pages. | Keep them in the totals and only drop them when you count queries. |
| **Several pages for one query** | Two pages showed up for one query and it was reported as cannibalisation. | Check whether the pages answer the same thing and whether clicks fell when the leading page changed. Until then call them shared queries. |
| **Reading "not significant" as "no change"** | "The test found nothing, so traffic is stable", when a week of data could only have shown a very large change. | Say that the test can't tell, then give the size and the interval. |
| **Making up a threshold** | A change was "significant" or "not meaningful" against a bar that nobody had set. | Put the parts in order, give their shares and leave it there. |
| **Update dates from news sites** | A config had the December core update starting on 2 Dec. Google's Search Status Dashboard said 24 Nov and had another update that the notes had missed. | Run `events sync` to get the dashboard's dates and say where they came from. |
| **Calling a click-rate fall a ranking loss** | "CTR fell, so rankings fell", when the positions hadn't changed. | Run `ctr_drivers` to see how much is position and how much is click rate at the same position. Then try `devices`, because more people on mobile lowers site CTR by itself. On BigQuery look at `appearance` for a lost rich result. |
| **Judging CTR without the position** | A page with 2% CTR was rewritten because the site average was 4%. It was at position 8, where 2% is normal. | Use `ctr_gap`, which compares it with your other queries at that position. |
| **Calling a seasonal page dead** | The guide to keeping a tent cool lost 90% of its clicks by November, so it was deleted. It does that every year. | Look at `last_year_pct` in `fading_pages`. |
| **Giving a forecast as one number** | The plan said 47,500 clicks. The range was 45,300 to 50,800 and nobody was told. | Give the range and the average error from `forecast`. |
| **Testing a change without a control** | Clicks on the changed pages fell 5%, so the change was called a failure. The pages nobody touched fell 20%. | Use `test` with a control group, so you compare the two changes. |
| **Joining on the raw URL** | A crawl export had `http` and no slash at the end, so half the pages didn't match and nobody noticed. | Use `page_data` or join on `url_key` and look at how many pages matched. |
| **Calling question searches AI traffic** | Queries that start with how or what were counted as AI Overviews traffic. People asked questions before AI answers and Google doesn't say which queries had one. | Use `run ai_share` for AI traffic. Give `run conversational_share` as the wording of queries and nothing more. |
| **Replacing old numbers quietly** | A known period had new totals after a re-import and they were reported as if nothing had happened. | Run `check` first and find out why before you report. |
