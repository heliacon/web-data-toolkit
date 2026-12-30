---
name: seo-diagnosis
description: Interprets a change in Google organic search traffic without guessing and reviews SEO conclusions. Gives a triage checklist built from Google's guide to debugging traffic drops, what each shape of the line can mean and the evidence each explanation needs before it can be stated - demand, ranking, click rate, footprint, outlier days, Google update timing, seasonality, migrations, mix effects, cannibalisation and data breaks. Use when the user asks why organic traffic, clicks or impressions dropped or rose, why rankings or CTR fell, whether the core update hit us, what a GSC (Google Search Console) chart means, or asks to check or review someone else's SEO explanation. For running the reports themselves, use gsc-analysis.
---

# Diagnosing a search traffic change

Check that the data is complete first. Then [match the shape of the line](#shape-of-the-line-and-what-it-can-mean), such as a sudden drop across
the site or a slow decline in one section, to what could be behind it.

<!-- agents -->
`docs/questions.md` has a command for each question and
`kb/answer-contract.md` says what belongs in the answer.

<!-- /agents -->

## Triage checklist

This follows Google's guide to debugging traffic drops and its 2021 post on analysing them. Go through all of it, even if step two already seems
to explain everything.

<!-- agents -->
```
Triage progress:
- [ ] 1. Anomalies: Google's data anomalies page and the known breaks for these dates
- [ ] 2. Shape of the line: a cliff, a slow decline, a step, a spike, a yearly repeat
- [ ] 3. 16 months: does the same window move the same way a year earlier?
- [ ] 4. Same days of the week: per day, previous period or 364 days back
- [ ] 5. Breakdowns: query class, page segment, pages, queries, country, device, appearance
- [ ] 6. Each search type on its own: WEB, IMAGE, VIDEO, NEWS, DISCOVER, GOOGLE_NEWS
- [ ] 7. Check these in Search Console and Google Trends
      - [ ] Page indexing report (site-wide drops)
      - [ ] Crawl stats report (server errors, robots.txt fetch failures)
      - [ ] Security issues report
      - [ ] Manual actions report
      - [ ] Google Trends for the top queries (demand)
```

<!-- /agents -->

**1. Anomalies.** Sometimes the data's wrong at Google's end, so look at the [known breaks](../search-console-data/reference/anomalies.md) and the
ones in your config. If you've recorded a known period, run `check` as well. If the cross-check in the overview doesn't say `ok`, sort that out before you
go any further.

```
python3 -m toolkit.run run overview --start 2026-11-01 --end 2026-11-28
```

**2. Shape of the line.** The first command shows six months with updates and site events marked, because a slow decline doesn't show in four weeks. The
second tests the change and finds when it started. Then look the shape up below for an idea of where to start.

```
python3 -m toolkit.run run weekly --start 2026-06-01 --end 2026-11-29
python3 -m toolkit.run ask diagnose --start 2026-11-01 --end 2026-11-28
```

**3. 16 months.** Google suggests 16 months so you can see if the same drop happened last year. Start from your earliest date if you have
more, though `yoy_health` only takes up to 364 days at a time. You need three comparable years before you can call it seasonal and `run seasonality` checks that.

```
python3 -m toolkit.run run yoy_monthly --start 2025-08-01 --end 2026-11-30
python3 -m toolkit.run ask yoy_health --start 2026-09-01 --end 2026-11-30
```

**4. Same days of the week.** Compare per day, either with the period before or with `--compare yoy`. That goes back 364 days so the
weekdays match, which they don't if you use last year's calendar dates.

**5. Breakdowns.** This splits it by brand, by segment and by impressions against click rate, then looks at reach and odd days:

```
python3 -m toolkit.run ask traffic_change --start 2026-11-01 --end 2026-11-28
```

Then look at one part at a time:

```
python3 -m toolkit.run run segment_drill --segment <name> --start 2026-11-01 --end 2026-11-28
python3 -m toolkit.run run page_lifecycle --start 2026-11-01 --end 2026-11-28
python3 -m toolkit.run run countries --start 2026-11-01 --end 2026-11-28
python3 -m toolkit.run run devices --start 2026-11-01 --end 2026-11-28
```

On BigQuery you also have `run appearance`, but its rows overlap so don't add them up.

**6. Each search type.** `queries/site/site_search_type_breakdown.sql` puts them side by side. An SQL file has dates of its own, so replace both with `--set`. If one of them moved, run the
playbook again for that type, which has to be in your local copy. Never mix them in one figure.

```
python3 -m toolkit.run sqlfile queries/site/site_search_type_breakdown.sql \
  --set 2026-09-01=2026-11-01 --set 2026-09-30=2026-11-28
python3 -m toolkit.run ask traffic_change --start 2026-11-01 --end 2026-11-28 --search-type IMAGE
```

**7. Check these in Search Console and Google Trends.** The toolkit can't see page indexing, crawl stats, security issues, manual
actions or how many people search for your top queries. If you haven't looked at one of them, say so in the answer.

## Shape of the line and what it can mean

The commands in this table go after `python3 -m toolkit.run`, with your dates.

| Shape | Can mean | Evidence it needs | Check outside the toolkit |
|---|---|---|---|
| **Cliff on one date, every segment** | A data or tracking problem; a technical issue across the whole site, which Google says gives a sharp drop; a change of property or host | The same step on the same date in every segment (`run daily_segments`, `ask diagnose`); the cross-check and `check`; a known break or site event on that date | Crawl stats, page indexing and server logs |
| **Cliff or step on one segment only** | A release, template, redirect or `noindex` on those pages; an update that hit that type of page | A step that's only in that segment (`ask diagnose` level 3, `run segment_drill`); lost pages in `run page_lifecycle`; a site event on the date (`impact`) | The release log and URL Inspection on a few of the pages |
| **Slow decline over weeks** | A problem on some pages that Google finds as it recrawls, which it says is slower; rankings slipping; fewer people searching; showing up for fewer searches | Worse positions on the queries that lost clicks (`queries/site/site_query_movers.sql`); falling reach (`run reach`); lost pages (`run page_lifecycle`); brand and non-brand both falling, which points to demand | Page indexing and Google Trends |
| **Yearly repeat** | Seasonality | The same weeks in three years, each indexed (`run seasonality`, `ask yoy_health`); 16 months only shows you one repeat | Google Trends for the top queries |
| **Step inside an update window** | The timing fits the update | The pages and queries that moved during the update and hadn't moved before it (`ask update_impact`, `run update_drivers`); dates checked with `events sync` | Nothing, since the toolkit has the dates |
| **One or two days off the line** | A news story, a viral page, an outage or a gap in the logging | `run outlier_days`, then `run outlier_drivers --day YYYY-MM-DD`; the change with and without them | What happened that day |
| **Clicks down, impressions flat** | How you look in the results: the title, the snippet, a competitor's rich result or an AI Overview sitting on top of you; more people on mobile; a rich result you've lost | `run ctr_drivers`, which shows the change at the same position; `run devices`; `run appearance` (BigQuery) | The results page itself and `run ai_share`, because the standard reports don't separate [AI features](../../docs/ai-search.md) and Google won't say which queries had one |
| **Page losses with a flat site total** | A migration or a new canonical, so the clicks have moved from old URLs to new ones | Lost pages in `run page_lifecycle` that match new ones; a flat site total in `run overview`; the same queries on the new URLs (`queries/url/url_page_query_pairs.sql` for both periods); a migration in `site_events` | The redirect map and the canonical Google selected in URL Inspection |
| **Site CTR or position improves while queries worsen** | A mix effect, where low-ranked or low-CTR impressions dropped out and pulled the average up while most queries went down | `run ctr_drivers` (position mix against the same-position part); falling reach (`run reach`); query movers (`queries/site/site_query_movers.sql`); the impressions and position break that the industry reported in mid September 2025 | Nothing |

The mix effect works the other way as well. Every query can hold steady while site CTR falls, because more of your impressions
are now on queries that never got many clicks.

## 1. Is it more than broken data or an odd day?

Rule out broken data first, such as a failed pull, a revised export, a migration or a change in status codes. The giveaways are
two tables that disagree on clicks by more than 1%, a known period with different totals or a step on the same date in every
segment.

Then look for odd days. Show the change with and without them and only leave them out for good if you know what caused them.

Seasonality needs the same weeks from **three** years, each indexed to its own start, so with only two years you can't tell.

## 2. Split the clicks

Clicks are impressions times click rate, so split the change into those two parts for the whole site and for each segment.

If it's mostly impressions then fewer people searched or fewer of them saw you. Look at demand, ranking and reach.

If it's mostly click rate, split it again. Impressions that moved to lower positions are a ranking loss, even though it shows up
as click rate. A lower click rate at the same position is about the title, the snippet, the SERP features or the intent.
`run ctr_drivers` works this out, so run it before you tell anyone that rankings fell.

If the numbers disagree, such as impressions up and clicks down, run `ask explain_metrics`. It follows the same searches from one
period to the next and gives you the [evidence for and against](../../docs/metrics-that-disagree.md) each explanation.

## 3. What could explain it

| Explanation | Evidence that supports it | Evidence against |
|---|---|---|
| **Fewer people searching** | Impressions fell while the average position on the same queries stayed flat; brand queries did the same; so did an outside source such as Google Trends | Position got worse on the queries that lost impressions |
| **Ranking loss** | Position got worse on the pages and queries that lost clicks, usually in particular segments | Position is flat and the loss is spread evenly |
| **Showing for fewer searches** | Fewer different pages and queries with impressions (reach), often in the long tail | Reach is flat |
| **Click rate down** | Impressions are flat or up, CTR is down and positions on page one haven't changed | Position got worse, which makes it a ranking loss |
| **Brand or non-brand** | Only non-brand fell, so it's about generic visibility and people still want the business | Both fell together, which points to demand or tracking |
| **Google update** | It starts during the rollout, the pages and queries that moved are the ones behind the loss and they hadn't moved in the control period before | It started before the update or the same pages moved in the control period too |
| **Migration or a new canonical** | The lost URLs match new ones on the same queries, the site total is flat and there's a migration on record | The queries have gone from every URL |
| **Mix effect** | Site CTR or position went one way and most queries went the other; reach or the set of queries changed | The queries moved the same way as the site average |
| **Cannibalisation** | Several of your pages share a query and when one goes up the other goes down | They only appear together, which is often fine for a page and its section |
| **Concentrated or spread out** | The top 100 pages explain most of it, so look at those pages | The top movers explain very little, so look at templates, sections and anything that affects the whole site |

## 4. Before you write it up

- An update that overlaps the drop is only a coincidence until you've shown which pages and queries moved during it and hadn't
  moved before. Say where the update dates came from too.
- Say which segment had the biggest share of the change and what that share was. Don't call it "significant" unless you tested it.
- Say what you compared it with and which search type it is, and keep it per day.
- List what you didn't check. None of step 7 is in this data, so those always go on the list unless someone's looked.
- If you've already sent it and then find a mistake, tell whoever has it.

## 5. Checking someone else's conclusion

For each claim, find the shape or explanation it relies on in the tables above and see whether they've shown the evidence. Then
compare the answer with `kb/answer-contract.md`. The [worked example](../../kb/worked-example-traffic-change.md) takes a bad answer apart this way.

## Sources
- Google Search Central, "Debugging drops in Google Search traffic":
  https://developers.google.com/search/docs/monitor-debug/debugging-search-traffic-drops
- Google Search Central Blog, "Analyzing Google Search traffic drops" (20 July 2021):
  https://developers.google.com/search/blog/2021/07/search-traffic-drops
