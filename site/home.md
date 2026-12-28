<div class="hero">
<h1>Find out what's driving your Google organic traffic</h1>
<p class="lead">Web Data Toolkit is a free, open source SEO analytics tool that shows you which pages and searches bring people in, what's changed and whether you should care. It uses your own Google Search Console data, on your machine or in the cloud with BigQuery, and works with or without an AI agent.</p>
<p class="actions"><a class="button" href="#try-it-in-2-minutes">Try it out on synthetic data</a> <a class="button quiet" href="/web-data-toolkit/example-dashboard/">Open the example dashboard</a></p>
</div>

{{picture:dashboard}}

<p class="caption">The dashboard for an outdoor shop that doesn't exist. <a href="/web-data-toolkit/example-dashboard/">Open it</a> and click a tile to change the chart.</p>

## Why did organic traffic drop?

This example shop, on synthetic data, lost {{fall}} of its Google clicks in November. One command breaks the change down:

```
python3 -m toolkit.run ask traffic_change \
  --start {{start}} --end {{end}} \
  --config demo/shop/config.json
```

| Question | Answer |
|---|---|
| Which pages lost them? | The guides lost {{guides}} clicks a day while the shop pages gained {{shop}} |
| Why did CTR fall? | A change in the mix of search positions accounts for {{ranking}} of the {{ctr}} points. That's either existing searches ranking lower or new ones appearing further down, so check which |
| Did one odd day skew it? | {{odd_day}} had {{odd_clicks}} clicks so it did a bit, and without it the fall is {{fall_without}} |
| Was it a Google update? | A core update started on {{update}} so the dates overlap, but that doesn't prove it |

Every finding names the report it came from, so you can go and read the SQL behind it. You can [run this one yourself](#try-it-in-2-minutes) and get the same numbers.

{{picture:detail}}

## Five questions it answers

{{playbooks}}

There are also [{{report_count}} SQL reports](queries) for everything else, like [striking distance queries](queries/site/site_striking_distance.sql), [low click rates](queries/site/site_ctr_opportunities.sql) and [cannibalisation](queries/url/url_shared_queries.sql). Nearly all of them run on both SQLite and the BigQuery bulk export.

## Before you blame Google

- One viral day can make a normal month look like a crash, so the toolkit finds the odd days and shows you the change without them.
- Search Console has had logging errors and missing days of its own. You'll get a warning if [one of them](skills/search-console-data/reference/anomalies.md) lands in your dates.
- Traffic goes up and down every day anyway, so it [tests whether a change is any bigger than that](skills/search-stats/SKILL.md).
- Google counts by property and by page and [the two totals don't match](skills/search-console-data/reference/ui-vs-export.md), so it compares both before you quote either.

## Try it in 2 minutes

You need Python 3.10 or later. This makes the example shop's data on your machine, so there's no Google account to set up.

```
git clone https://github.com/heliacon/web-data-toolkit.git
cd web-data-toolkit
python3 site/showcase.py demo/shop
python3 -m toolkit.run ask traffic_change \
  --start {{start}} --end {{end}} \
  --config demo/shop/config.json
python3 -m toolkit.run dashboard --serve --config demo/shop/config.json
```

The first command after the download takes a few seconds and the next one prints the findings above. Open the address the last one prints to see the dashboard. When you want your own data in there, the [quick start](docs/quick-start.md) takes you through it.

## Use it with any AI agent

Paste this into Claude Code, Codex, Cursor, OpenCode or whichever agent you run on your own computer.

```
{{install_prompt}}
```

There are also [agent skills, an MCP server and a guide to local agents](/web-data-toolkit/google-search-console-ai-agents/) if you'd rather the model stayed on your machine too.

## Your data stays with you

It lives in a file on your own machine or in your own BigQuery project and the toolkit doesn't send it anywhere else. The Google sign-in is read only. If you let an AI agent read the database then where it goes after that is down to the agent.

## Is it for you?

Probably, if organic search matters to your site and you've hit the limits of the standard reports. It's also handy if you want to keep more than 16 months of history or get the same answer out of an agent twice.

It won't crawl your site, track rankings or connect to Google Analytics, though you can [join a GA4 export](docs/page-tests.md#google-analytics-which-pages-bring-sales) to your pages. You'll need a terminal or a coding agent to run it.

## Why I made it

> If this saves someone a few hours of work, helps someone learn SQL or Python or gives someone a starting point to build something much better, then that's great.

That's from [Welcome to my free all-you-can-eat SQL buffet for Google Search Console]({{article_buffet}}) by [Pete Dainty]({{medium}}). If you're deciding between an MCP server, BigQuery and a local copy, read [Three Ways to Connect AI Agents to Google Search Console Data]({{article_ways}}).
