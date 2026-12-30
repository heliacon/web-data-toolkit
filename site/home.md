<div class="hero">
<h1>Analyse Google Search Console data</h1>
<p class="lead">See which pages and searches gained or lost clicks and whether it's more than the usual ups and downs. It's free, open source and runs on your own computer or in BigQuery.</p>
<p class="actions"><a class="button" href="/web-data-toolkit/tools/search-console-csv-analyser/">Analyse an export</a> <a class="button quiet" href="/web-data-toolkit/quick-start/#get-the-toolkit">Connect your property</a></p>
<p class="caption" id="why-did-the-shops-traffic-drop">Your export stays in your browser and there's nothing to install. You can also <a href="/web-data-toolkit/example-dashboard/">view a sample dashboard</a>.</p>
</div>

## Use a Search Console export

- **Search Console ZIP:** [find searches with no clicks and compare CTR by position](site/tools/csv-analyser.md), [check a traffic drop](site/tools/file-tools.md#traffic-drop) or [work out your brand share](site/tools/calculators.md#brand-share).
- **Additional files:** [check a migration](site/tools/file-tools.md#migration) with two page exports and your URL map. [Competing pages](site/tools/file-tools.md#competing-pages) and [content decay](site/tools/file-tools.md#content-decay) need the fields together in one file, which the standard download doesn't have.
- **Stored history:** [check seasonality](site/tools/file-tools.md#seasonal-trend) with two years of daily data.
- **No file:** [estimate traffic](site/tools/calculators.md#traffic-scenario) or [build a regex](site/tools/calculators.md#regex-for-search-console).

## Work with a connected property

{{playbooks}}

Each finding names its report, so you can read the SQL. The [catalogue](queries) has {{entry_count}} entries and {{sql_count}} are plain SQL. [Look up a question](docs/questions.md).

## Install it

You need Python 3.10 or later and a terminal:

```
git clone https://github.com/heliacon/web-data-toolkit.git
cd web-data-toolkit
./setup.sh        # Windows: .\setup.ps1
```

Then [connect your property](docs/quick-start.md#connect-with-the-api) or [try the demo data](docs/quick-start.md#try-sample-data).

<details markdown="1"><summary>Set it up with an AI agent</summary>

Paste this into a coding agent that runs on your own computer. I've tested it with Claude Code and there are [notes for Codex, Cursor and others](docs/agents.md).

```
{{install_prompt}}
```

</details>

## Your data

Your database is on your computer or in your own BigQuery project, with read-only access to Google. A hosted AI model gets whatever your agent reads. A
[local model](docs/agents.md#4-local-agents) avoids that.

## Is it for you?

It's for people who look after a site's organic search and want more than the standard reports, or more than 16 months of history. It doesn't crawl your site, check live rankings or connect to Google Analytics, though you can [join a GA4 export](docs/join-page-data.md#google-analytics-which-pages-bring-sales).
