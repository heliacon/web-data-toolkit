<div class="hero">
<h1>Find out why your Google organic traffic changed</h1>
<p class="lead">See which pages and searches gained or lost clicks and whether it's more than the normal ups and downs. It's free, open source and runs on your own Search Console data, on your computer or in BigQuery.</p>
<p class="actions"><a class="button" href="/web-data-toolkit/example-dashboard/">Explore the live demo</a> <a class="button quiet" href="#install-it">Install it</a></p>
<p class="caption">The demo is an example shop on synthetic data. There's nothing to install and you don't need a Google account.</p>
</div>

{{picture:dashboard}}

## Why did the shop's traffic drop?

It lost {{fall}} of its Google clicks in November. Here's what the toolkit found:

- **The guides lost {{guides}} clicks a day** while the shop pages gained {{shop}}.
- **CTR fell by {{ctr}} points** and a change in the mix of search positions accounts for {{ranking}} of them. That's either existing searches ranking lower or new ones appearing further down.
- **One busy day made it look worse.** Without the {{odd_clicks}} clicks on {{odd_day}} the fall is {{fall_without}}.
- **A Google core update started on {{update}}**, so the dates overlap. That doesn't prove it was the cause.

{{picture:detail}}

## Questions it answers

{{playbooks}}

Each finding names the report it came from, so you can read the SQL behind it. There are [{{report_count}} SQL reports](queries) in all and a list of [every question and the command for it](docs/questions.md).

## Only have an export?

The [CSV analyser](site/tools/csv-analyser.md) opens the file from Search Console in your browser and lists what to look at first. There are [calculators](site/tools/calculators.md) and [tools for other files](site/tools/file-tools.md) too. Nothing is uploaded.

## Install it

You need Python 3.10 or later and a terminal. This builds the example shop on your computer and gives you the numbers above:

```
git clone https://github.com/heliacon/web-data-toolkit.git
cd web-data-toolkit
python3 site/showcase.py demo/shop
python3 -m toolkit.run ask traffic_change \
  --start {{start}} --end {{end}} \
  --config demo/shop/config.json
python3 -m toolkit.run dashboard --serve --config demo/shop/config.json
```

The last command prints an address to open in your browser. The [quick start](docs/quick-start.md) then connects your own data.

<details markdown="1"><summary>Set it up with an AI agent</summary>

Paste this into a coding agent that runs on your own computer. I've tested it with Claude Code and there are [notes for Codex, Cursor and others](docs/agents.md).

```
{{install_prompt}}
```

If the agent uses a hosted model then whatever it reads from your data goes to that provider. A [local model](docs/agents.md#4-local-agents) keeps it on your computer.

</details>

## Your data

It stays in a file on your computer or in your own BigQuery project and the Google sign-in is read only. The toolkit doesn't send it anywhere.

## Is it for you?

It's for people who look after a site's organic search and want more than the standard reports, or more than 16 months of history. It doesn't crawl your site, check live rankings or connect to Google Analytics, though you can [join a GA4 export](docs/page-tests.md#google-analytics-which-pages-bring-sales).
