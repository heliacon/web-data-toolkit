<div class="hero">
<h1>Analyse Google Search Console data</h1>
<p class="lead">See which pages and searches gained or lost clicks and whether it's more than the usual ups and downs. It's free, open source and runs on your own computer or in BigQuery.</p>
<p class="actions"><a class="button" href="/web-data-toolkit/tools/search-console-csv-analyser/">Analyse an export</a> <a class="button quiet" href="/web-data-toolkit/quick-start/#get-the-toolkit">Connect your property</a></p>
<p class="caption" id="why-did-the-shops-traffic-drop">Your export stays in your browser and there's nothing to install. You can also <a href="/web-data-toolkit/example-dashboard/">view a sample dashboard</a>.</p>
</div>

## Use a Search Console export

- **Search Console ZIP:** [find searches with no clicks and compare CTR by position](site/tools/csv-analyser.md) or [check a traffic drop](site/tools/file-tools.md#traffic-drop).
- **Additional files:** [check a migration](site/tools/file-tools.md#migration) with two page exports and a list of old and new addresses. [Competing pages](site/tools/file-tools.md#competing-pages) and [content decay](site/tools/file-tools.md#content-decay) need a file that has the fields together, which the standard download doesn't.
- **Stored history:** [check seasonality](site/tools/file-tools.md#seasonal-trend) with two complete years of daily data.
- **No file:** [calculators](site/tools/calculators.md) for traffic scenarios, brand share and a regex.

## Work with a connected property

{{playbooks}}

Each finding names its report, so you can read the SQL. See all [{{report_count}} SQL reports](queries) or [find a command by question](docs/questions.md).

## Install it

You need Python 3.10 or later and a terminal:

```
git clone https://github.com/heliacon/web-data-toolkit.git
cd web-data-toolkit
./setup.sh        # Windows: .\setup.ps1
```

Then [connect your property](docs/quick-start.md#connect-with-the-api) or [try the demo data](docs/quick-start.md#try-sample-data) without signing in.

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

It's for people who look after a site's organic search and want more than the standard reports, or more than 16 months of history. It doesn't crawl your site, check live rankings or connect to Google Analytics, though you can [join a GA4 export](docs/join-page-data.md#google-analytics-which-pages-bring-sales).
