# Prompt library

Open your agent in the toolkit's folder and paste any of these in, changing whatever's in the angle brackets. They work with
Claude Code, Codex, Cursor or anything else that [runs on your own computer](quick-start.md#with-a-coding-agent).

Most of them tell you which command the agent should end up running, so you can check it did what you asked. The rules it
follows are in [AGENTS.md](../AGENTS.md).

## Set up

**Install**

```
Install the Web Data Toolkit from https://github.com/heliacon/web-data-toolkit.
Clone it, read AGENTS.md and follow its steps in order. They start by asking
me for my Search Console property, the data path, the credential method and
the dates, then check the install on demo data. Do not guess my answers.
Do not create Google credentials or projects for me. Tell me where the
credential file goes and wait for me to put it there.
Keep my data on this machine. Never commit credentials or data.
When my data is in, run the overview report for the last 28 days and
show me the cross-check note. Then start the dashboard with
python3 -m toolkit.run dashboard --serve and give me its address.
Do not open a browser.
```

**Start a session on an installed toolkit**

```
Use the Web Data Toolkit in this folder to answer my Search Console
questions. Read AGENTS.md, then kb/README.md. Use its playbooks and
reports, not your own SQL. Quote the findings as written, with both
periods' dates, the search type and the limits. A Google update is
timing, not cause. Keep my data on this machine. Do not open a browser.
```

**Pull the history from the API**

```
Follow AGENTS.md step 4 to pull my Search Console history through the API for
<sc-domain:example.com> from <2025-08-01>. Run basic_check.py after the pull and show me
the days, rows and totals it reports.
```

**Set up the daily BigQuery copy**

```
Set up the BigQuery-to-local path from AGENTS.md for project <my-project> and dataset
<searchconsole>. Use my service account file in GSC-setup. Copy the last 7 days, then
show me basic_check.py. Tell me how to run it every day. Do not schedule it yourself.
```

**Get the AI Overviews and AI Mode data**

```
Run GSC-setup/basic_ai_pull.py with the property and credentials we already use, then
run basic_check.py and show me the days and totals for ai_search_daily.
```

**Make the config**

```
Copy toolkit/config.example.json to toolkit/config.json and fill it in with me, as in
AGENTS.md "Set up the config once". Ask me each question. Do not guess. Then run the
overview report for the last 28 days and show me the cross-check note.
```

**Set the page segments from evidence** - leads to `run segment_helper`

```
Run segment_helper for the last 28 days and show me how my URLs group by impressions
and how much falls into "other". Suggest segment patterns from what you see, then wait
for me to agree before you change the config.
```

**Check the brand pattern** - leads to `run brand_helper`

```
Run brand_helper for the last 90 days. Show me the queries it flags as possible brand
variants or misspellings. Do not change the brand pattern yourself.
```

## Ask questions

**Why did traffic change?** - leads to `ask traffic_change`

```
Why did clicks change between <2026-11-01> and <2026-11-28> against the 28 days before?
Use the traffic_change playbook. Lead with the findings in order, keep the numbers as
written and put the limits next to the headline.
```

**Is the change real? Where and when did it start?** - leads to `ask diagnose`

```
Run the diagnose playbook for <2026-11-10> to <2026-11-30>. Tell me at which level it
stopped and why. If a segment is significant, tell me the pages and queries inside it.
```

**Did a Google update hit us?** - leads to `ask update_impact`

```
Did the <November 2026 core update> affect us? First run events sync to check the
update dates against Google's Search Status Dashboard and tell me about differences.
Then run update_impact for <2026-10-01> to <2026-11-30>. Timing is not cause: tell me
which pages moved inside the window and whether they also moved before it.
```

**How are we doing against last year?** - leads to `ask yoy_health`

```
How are we doing against the same weekdays last year for <September to November 2026>?
Use yoy_health. Tell me whether seasonality can be settled with the years we have.
```

**Are we showing for fewer pages or searches?** - leads to `ask visibility`

```
Are we showing for fewer pages or searches in <November 2026>? Use the visibility
playbook and give me the change by segment against the previous period and last year.
```

**What happened on one day?** - leads to `run outlier_days`, then `run outlier_drivers`

```
Find the outlier days between <2026-10-01> and <2026-11-30>. For the largest one, run
outlier_drivers and tell me which pages and queries explain it.
```

**Why did click rate fall?** - leads to `run ctr_drivers`, `run devices`, `run appearance`

```
Click rate fell between <period> and <period>. Run ctr_drivers and tell me how much is
position mix and how much is click rate at the same position. Then check devices. If we
are on BigQuery, run appearance too. Its rows overlap.
```

**Which pages are new, lost or shrinking?** - leads to `run page_lifecycle`

```
Run page_lifecycle for <2026-11-01> to <2026-11-28> and show me new, lost, growing and
shrinking pages by segment with the clicks each group accounts for.
```

**Compare several sites** - leads to `portfolio`

```
Run the overview report for every config in <configs/> for <2026-11-01> to <2026-11-28>
with portfolio. Give me one table with all the sites.
```

## Things to repeat

**Weekly refresh with alerts** - leads to `refresh --alert-drop`

```
Run refresh for the latest 28 days. Alert me on any segment whose clicks per day fall
by at least <20>%. Show me the changes since the last refresh. Do not pick a different
threshold.
```

**Check the numbers before a report** - leads to `check`

```
Before you report any numbers, run check. If a known period changed, stop and tell me
which one and by how much.
```

**Record a closed period** - leads to `record`

```
Record <October 2026> as a known period so later checks can catch changed data.
```

**Add a site change to the timeline** - leads to `event add`

```
Add an event: on <2026-11-12> we <released a new product page template>. Use the kind
<release>.
```

**Did our releases change anything?** - leads to `impact`

```
Run impact for <2026-09-01> to <2026-11-30> and tell me, for each release, test,
migration or update in the timeline, the change after it against the same days before,
with the test result.
```

**Did the pages we changed do better?** - leads to `test`

```
Add a page test to toolkit/config.json. The pages we changed on <2026-10-05> are <URL
pattern or file> and the control is <URL pattern or file>. Read docs/page-tests.md first
and show me the groups before you run it. Then run it and give me the CHECK note if there is one.
```

**Join our own page data** - leads to `pages --by`

```
Add <data/crawl.csv> to page_data in toolkit/config.json. Its URL column is <address>. Run
pages for the last 28 days by <crawl.template> and tell me how many pages did not match.
```

**Why do the numbers disagree?** - leads to `ask explain_metrics`

```
Impressions are up but clicks are down. Use explain_metrics for the last 28 days. Tell me which
pattern it found, then each explanation with the evidence for it and the evidence against
it. Say what this data can't show and what to check next.
```

**What could better rankings bring?** - leads to `run traffic_scenarios`

```
Run traffic_scenarios for <dates>. For each scenario give me the low and the high figure and the three
queries that matter most. Say that impressions are held still. Do not add the scenarios up and do not
call it a forecast.
```

**How do our rankings move?** - leads to `run ranking_bands` and `run query_ranking`

```
Put <first search> and <second search> in the watchlist in toolkit/config.json. Run query_ranking and
ranking_bands for the last six months. Tell me where each search was in the first and the last
four weeks. Call them average positions and do not guess a rank for a week with no impressions.
```

**Which pages should we work on?** - leads to `ask opportunities`

```
Use opportunities for the last 28 days. Give me the first five pages, what was found for
each one, its queries, the extra clicks a month and what to check next. Do not add up
the estimates. Do not tell me to rewrite a title before you have said what is above us
on the results page.
```

**What should we do with each page?** - leads to `ask content_audit`

```
Use content_audit for the last 28 days with the pages in <sitemap or CSV file>. Give me each group with
the number of pages, the clicks and the reason for the first three. Do not tell me to delete
anything, and list what the data can't know about these pages.
```

**Did our migration work?** - leads to `ask migration`

```
We moved on <date>. The old and new addresses are in <file>. Use migration from the day after the
move until now. Tell me what the moved pages kept against the rest of the site, which redirects
look wrong and whether the clicks are back.
```

**What goes in the monthly report?** - leads to `ask monthly_report`

```
Make the monthly report for <month>. Give me the clicks a day against the days before and last year,
the three winners and losers and what to look at next. Do not say that an update or a release caused
a change.
```

**Did we recover after the update?** - leads to `run update_recovery`

```
Run update_recovery from two months before the <month> core update until now. Tell me which page groups fell,
how much came back and whether they were already falling before it or at the same time last year.
```

**What should we expect next month?** - leads to `run forecast`

```
Run basic_totals.py, then run forecast from our first day of data. Give me the clicks,
the range, the average error of the method and what last year did in the same weeks.
```

**Which pages are not indexed?** - leads to `run index_status`

```
Read docs/index-status.md, then run basic_index_check.py for 200 pages. Tell me which
sitemaps have a problem and which pages with traffic or in a sitemap are not indexed.
Say how many pages you checked out of how many.
```

**What are people searching for?** - leads to `run topics` and `run query_types`

```
Run topics and query_types for the last 28 days against last year. Suggest query_groups
for the config from the topics that make sense and show me before you save them.
```

**How much of our search traffic is AI?** - leads to `run ai_share` and `run conversational_share`

```
Run ai_share and conversational_share from <2026-05-18> to <2026-11-29> and show me both by
week. Then run ai_signal_check and tell me which signals find AI searches on our site.
Do not add the two shares together or call conversational queries AI traffic.
```

## Show the results

**Make the report page** - leads to `render`

```
Render the last run folder as an HTML report and tell me where report.html is.
```

**See the latest numbers** - leads to `dashboard --serve`

```
Start the dashboard on my machine and tell me the address. Do not open a browser.
```

**Take the results to a chat app** - leads to `pack`

```
Pack the last run folder for me with --redact-queries and tell me where the file is.
Do not upload it anywhere.
```

**Estimate the BigQuery cost first** - leads to `ask ... --estimate`

```
Before you run the diagnose playbook on BigQuery for <dates>, run it with --estimate
and tell me the size. Wait for me before you run it.
```

## Write your own

Say what you want to know, for which dates and compared with what, then let the playbook worry about how. It helps to ask for
the numbers exactly as the findings have them, with the limits next to the headline. If the agent tells you a Google update
caused something, ask it to show you `update_impact`.
