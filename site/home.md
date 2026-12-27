<div class="hero">
<h1>Find out what's driving your Google organic traffic</h1>
<p class="lead">Web Data Toolkit is a free, open source SEO analytics tool. See which pages and searches bring people in, what changed and whether it matters. It uses your own Google Search Console data, on your own machine or in the cloud with BigQuery. Use it with or without an AI agent.</p>
<p class="actions"><a class="button" href="#try-it-in-2-minutes">Try it out on synthetic data</a> <a class="button quiet" href="/web-data-toolkit/example-dashboard/">Open the example dashboard</a></p>
</div>

{{picture:dashboard}}

<p class="caption">The dashboard for a made-up outdoor shop. <a href="/web-data-toolkit/example-dashboard/">Open it</a> and click a tile to change the chart.</p>

## Why did organic traffic drop?

The shop lost {{fall}} of its Google clicks in November. This is what one command finds.

| Question | Answer |
|---|---|
| Where? | The guides lost {{guides}} clicks a day. The shop pages gained {{shop}}. |
| Rankings or click rate? | Rankings. They explain {{ranking}} of the {{ctr}} points that CTR fell. |
| Did one odd day skew it? | A little. {{odd_day}} had {{odd_clicks}} clicks. Without it the fall is {{fall_without}}. |
| Was it a Google update? | A core update started on {{update}}. The dates overlap. That is not proof. |

```
python3 -m toolkit.run ask traffic_change --start {{start}} --end {{end}}
```

Each finding names the report it came from, so you can read the SQL behind it. The [playbook page](/web-data-toolkit/playbooks/traffic-change/) has a full set of findings.

{{picture:detail}}

## Five questions it answers

{{playbooks}}

There are also [{{report_count}} SQL reports](queries) for everything else, such as [striking distance queries](queries/site/site_striking_distance.sql), [low click rates](queries/site/site_ctr_opportunities.sql) and [cannibalisation](queries/url/url_shared_queries.sql). Most run on both SQLite and the BigQuery bulk export.

## What it checks before you blame Google

- **Odd days.** One viral day can make a normal month look like a crash. The toolkit finds it and shows the change without it.
- **Google's own mistakes.** Search Console has had logging errors and missing days. The toolkit warns you when [a known data break](skills/search-console-data/reference/anomalies.md) affects your dates.
- **Normal ups and downs.** Search traffic moves every day. The toolkit [tests whether a change is bigger than that](skills/search-stats/SKILL.md).
- **Two sets of totals.** Search Console counts by property and by page and [the totals differ](skills/search-console-data/reference/ui-vs-export.md). The toolkit compares both before you quote either.

## Try it in 2 minutes

You need Python 3.10 or later. The demo has its own small set of synthetic data so you do not need a Google account.

```
git clone https://github.com/heliacon/web-data-toolkit.git
cd web-data-toolkit
python3 -m toolkit.demo
python3 -m toolkit.run dashboard --serve --config demo/config.json
```

Open the address it prints. The [quick start](docs/quick-start.md) then connects your own property.

## Use it with any AI agent

Paste this into Claude Code, Codex, Cursor, OpenCode or another agent that runs on your own computer.

```
{{install_prompt}}
```

It also has [agent skills, an MCP server and a guide to local agents](/web-data-toolkit/google-search-console-ai-agents/), so the model can stay on your computer too.

## Your data stays with you

Keep your data in a file on your own machine or in your own BigQuery project. The toolkit sends it to no one else. The Google sign-in is read only. If you let an AI agent read the database, what happens next depends on the agent.

## Is it for you?

It suits you if organic search matters to your site and you want to see past the standard reports, keep more than 16 months of history or have an agent give the same answer twice.

It is not a crawler or a rank tracker and it does not read Google Analytics. You need a terminal or a coding agent. Bing support is new and has not been run on live data yet.

## Why I made it

> If this saves someone a few hours of work, helps someone learn SQL or Python or gives someone a starting point to build something much better, then that's great.

From [Welcome to my free all-you-can-eat SQL buffet for Google Search Console]({{article_buffet}}) by [Pete Dainty]({{medium}}). To choose between an MCP server, BigQuery and a local copy, read [Three Ways to Connect AI Agents to Google Search Console Data]({{article_ways}}).
