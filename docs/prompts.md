# Prompt library

Open [your agent](agents.md) in the toolkit's folder, paste a prompt and replace the text in angle brackets. If there's a command
below the prompt, check afterwards that the agent used it.

For prompts that run in the active browser tab, see [15 WebMCP examples](webmcp.md).

## Set up

**Install**

```
Install Web Data Toolkit v1.5.1 in a new folder and start with sample data only:
git clone --branch v1.5.1 https://github.com/heliacon/web-data-toolkit.git
Read AGENTS.md and follow steps 1 and 2. I choose the sample data, so ask me
nothing about my Google account, property or credentials.
Use a Python 3.10 or later that is already on this computer. Do not change
system software. If there is no suitable Python, explain the options and wait
for my choice.
When the setup ends, tell me the version, the sample result for 10 to 30
November 2026, the clicks and impressions of queries/site/site_overview.sql
for the same dates, where the SQL files are and how to start, stop and reopen
the sample dashboard. Label every figure as sample data. Do not open a browser.
Stop there. Before you connect real data, explain what your model provider can
see and ask me whether to continue. Never ask me to paste a secret or upload
an export.
```

**Connect your own data**

```
Connect my own Search Console data to the toolkit in this folder. Follow
AGENTS.md from step 3. First tell me what your model provider can see. Ask me
for my property, the data path, the credential method and the dates. Do not
guess my answers. Do not create Google credentials or projects for me. Tell me
where the credential file goes and wait for me to put it there.
Keep my data on this machine. Never commit credentials or data.
When my data is in, run the overview report for the last 28 days and
show me the cross-check note. Then start the dashboard with
python3 -m toolkit.run dashboard --serve and give me its address.
Do not open a browser.
```

**Check the installation**

```
Run python -m toolkit.doctor in this folder with the Python in .venv. Show me
each problem with its code and its repair step. Do not repair anything before
I agree. Never open a credential file.
```

**Update**

```
Update the toolkit in this folder to <v1.5.1>. Follow "Update it" in
docs/install.md. Make the backup first and show me the preview of the update.
Wait for me to agree before you add --write.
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

**Set the page segments from evidence**

```
Run segment_helper for the last 28 days and show me how my URLs group by impressions
and how much falls into "other". Suggest segment patterns from what you see, then wait
for me to agree before you change the config.
```

Command: `run segment_helper`

**Check the brand pattern**

```
Run brand_helper for the last 90 days. Show me the queries it flags as possible brand
variants or misspellings. Do not change the brand pattern yourself.
```

Command: `run brand_helper`

## Ask questions

**Why did traffic change?**

```
Why did clicks change between <2026-11-01> and <2026-11-28> against the 28 days before?
Use the traffic_change playbook. Lead with the findings in order, keep the numbers as
written and put the limits next to the headline.
```

Command: `ask traffic_change`

**Is the change real? Where and when did it start?**

```
Run the diagnose playbook for <2026-11-10> to <2026-11-30>. Tell me at which level it
stopped and why. If a segment is significant, tell me the pages and queries inside it.
```

Command: `ask diagnose`

**Did a Google update hit us?**

```
Did the <November 2026 core update> affect us? First run events sync to check the
update dates against Google's Search Status Dashboard and tell me about differences.
Then run update_impact for <2026-10-01> to <2026-11-30>. Timing is not cause: tell me
which pages moved inside the window and whether they also moved before it.
```

Command: `ask update_impact`

**How are we doing against last year?**

```
How are we doing against the same weekdays last year for <September to November 2026>?
Use yoy_health. Tell me whether seasonality can be settled with the years we have.
```

Command: `ask yoy_health`

**Are we showing for fewer pages or searches?**

```
Are we showing for fewer pages or searches in <November 2026>? Use the visibility
playbook and give me the change by segment against the previous period and last year.
```

Command: `ask visibility`

**What happened on one day?**

```
Find the outlier days between <2026-10-01> and <2026-11-30>. For the largest one, run
outlier_drivers and tell me which pages and queries explain it.
```

Command: `run outlier_days`, then `run outlier_drivers`

**Why did click rate fall?**

```
Click rate fell between <period> and <period>. Run ctr_drivers and tell me how much is
position mix and how much is click rate at the same position. Then check devices. If we
are on BigQuery, run appearance too. Its rows overlap.
```

Command: `run ctr_drivers`, `run devices`, `run appearance`

**Which pages are new, lost or shrinking?**

```
Run page_lifecycle for <2026-11-01> to <2026-11-28> and show me new, lost, growing and
shrinking pages by segment with the clicks each group accounts for.
```

Command: `run page_lifecycle`

**Compare several sites**

```
Run the overview report for every config in <configs/> for <2026-11-01> to <2026-11-28>
with portfolio. Give me one table with all the sites.
```

Command: `portfolio`

## Things to repeat

**Weekly refresh with alerts**

```
Run refresh for the latest 28 days. Alert me on any segment whose clicks per day fall
by at least <20>%. Show me the changes since the last refresh. Do not pick a different
threshold.
```

Command: `refresh --alert-drop`

**Check the numbers before a report**

```
Before you report any numbers, run check. If a known period changed, stop and tell me
which one and by how much.
```

Command: `check`

**Record a closed period**

```
Record <October 2026> as a known period so later checks can catch changed data.
```

Command: `record`

**Add a site change to the timeline**

```
Add an event: on <2026-11-12> we <released a new product page template>. Use the kind
<release>.
```

Command: `event add`

**Did our releases change anything?**

```
Run impact for <2026-09-01> to <2026-11-30> and tell me, for each release, test,
migration or update in the timeline, the change after it against the same days before,
with the test result.
```

Command: `impact`

**Did the pages we changed do better?**

```
Add a page test to toolkit/config.json. The pages we changed on <2026-10-05> are <URL
pattern or file> and the control is <URL pattern or file>. Read docs/page-tests.md first
and show me the groups before you run it. Then run it and give me the CHECK note if there is one.
```

Command: `test`

**Join our own page data**

```
Add <data/crawl.csv> to page_data in toolkit/config.json. Its URL column is <address>. Run
pages for the last 28 days by <crawl.template> and tell me how many pages did not match.
```

Command: `pages --by`

**Why do the numbers disagree?**

```
Impressions are up but clicks are down. Use explain_metrics for the last 28 days. Tell me which
pattern it found, then each explanation with the evidence for it and the evidence against
it. Say what this data can't show and what to check next.
```

Command: `ask explain_metrics`

**What could better rankings bring?**

```
Run traffic_scenarios for <dates>. For each scenario give me the low and the high figure and the three
queries that matter most. Say that impressions are held still. Do not add the scenarios up and do not
call it a forecast.
```

Command: `run traffic_scenarios`

**How do our rankings move?**

```
Put <first search> and <second search> in the watchlist in toolkit/config.json. Run query_ranking and
ranking_bands for the last six months. Tell me where each search was in the first and the last
four weeks. Call them average positions and do not guess a rank for a week with no impressions.
```

Command: `run ranking_bands` and `run query_ranking`

**Which pages should we work on?**

```
Use opportunities for the last 28 days. Give me the first five pages, what was found for
each one, its queries, the extra clicks a month and what to check next. Do not add up
the estimates. Do not tell me to rewrite a title before you have said what is above us
on the results page.
```

Command: `ask opportunities`

**What should we do with each page?**

```
Use content_audit for the last 28 days with the pages in <sitemap or CSV file>. Give me each group with
the number of pages, the clicks and the reason for the first three. Do not tell me to delete
anything, and list what the data can't know about these pages.
```

Command: `ask content_audit`

**Did our migration work?**

```
We moved on <date>. The old and new addresses are in <file>. Use migration from the day after the
move until now. Tell me what the moved pages kept against the rest of the site, which redirects
look wrong and whether the clicks are back.
```

Command: `ask migration`

**What goes in the monthly report?**

```
Make the monthly report for <month>. Give me the clicks a day against the days before and last year,
the three winners and losers and what to look at next. Do not say that an update or a release caused
a change.
```

Command: `ask monthly_report`

**Did we recover after the update?**

```
Run update_recovery from two months before the <month> core update until now. Tell me which page groups fell,
how much came back and whether they were already falling before it or at the same time last year.
```

Command: `run update_recovery`

**What should we expect next month?**

```
Run basic_totals.py, then run forecast from our first day of data. Give me the clicks,
the range, the average error of the method and what last year did in the same weeks.
```

Command: `run forecast`

**Which pages are not indexed?**

```
Read docs/index-status.md, then run basic_index_check.py for 200 pages. Tell me which
sitemaps have a problem and which pages with traffic or in a sitemap are not indexed.
Say how many pages you checked out of how many.
```

Command: `run index_status`

**What are people searching for?**

```
Run topics and query_types for the last 28 days against last year. Suggest query_groups
for the config from the topics that make sense and show me before you save them.
```

Command: `run topics` and `run query_types`

**How much of our search traffic is AI?**

```
Run ai_share and conversational_share from <2026-05-18> to <2026-11-29> and show me both by
week. Then run ai_signal_check and tell me which signals find AI searches on our site.
Do not add the two shares together or call conversational queries AI traffic.
```

Command: `run ai_share` and `run conversational_share`

## Show the results

**Make the report page**

```
Render the last run folder as an HTML report and tell me where report.html is.
```

Command: `render`

**See the latest numbers**

```
Start the dashboard on my machine and tell me the address. Do not open a browser.
```

Command: `dashboard --serve`

**Take the results to a chat app**

```
Pack the last run folder for me with --redact-queries and tell me where the file is.
Do not upload it anywhere.
```

Command: `pack`

**Estimate the BigQuery cost first**

```
Before you run the diagnose playbook on BigQuery for <dates>, run it with --estimate
and tell me the size. Wait for me before you run it.
```

Command: `ask ... --estimate`

## Write your own

Say what you want to know, for which dates and compared with what. Ask for
the numbers exactly as the findings have them, with the limits next to the headline. If the agent tells you a Google update
caused something, ask it to show you `update_impact`.
