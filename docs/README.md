# Web Data Toolkit docs

These live in the repository with the code, so they match the version you have.

## Start here

| Page | For |
|---|---|
| [Quick start](quick-start.md) | Try it on demo data in 2 minutes, then connect your own property |
| [Tutorial: diagnose a drop](tutorial.md) | Work through a traffic drop on data you can check by hand |
| [Prompt library](prompts.md) | Prompts to paste into your coding agent |
| [Use it with an AI agent](agents.md) | Any coding agent, agent skills, the MCP server or a local agent |
| [Credentials](credentials.md) | Google access with OAuth, a service account, the bulk export or `gcloud` |
| [Questions it answers](questions.md) | Look up a question and get the command for it |
| [Track AI Overviews and AI Mode](ai-search.md) | Track the share of your search traffic that comes from AI answers and how conversational your queries are |
| [What to work on first](pages-to-work-on.md) | One list of the pages with the most clicks to gain |
| [Impressions up, clicks down](metrics-that-disagree.md) | Why your clicks, impressions, CTR and position disagree |
| [Test a change on some of your pages](page-tests.md) | Compare groups of pages before and after a change and join any data by URL |
| [CTR by position](ctr-by-position.md) | Your own click rate curve, the pages below it and the queries just off page one |
| [Content decay](content-decay.md) | Pages that have been fading for months |
| [Traffic scenarios](traffic-scenarios.md) | A low and a high figure for moving up, going back to an old position or fixing a low CTR |
| [Ranking history](ranking-history.md) | Searches in the top 3 and 10 over time, and a watchlist |
| [CSV analyser](../site/tools/csv-analyser.md), [calculators](../site/tools/calculators.md) and [tools for files](../site/tools/file-tools.md) | Reading a Search Console export in the browser, with nothing to install |
| [The dashboard](dashboard.md) | Filters, one page or one search, and a copy to keep |
| [Keyword cannibalisation](keyword-cannibalisation.md) | Queries where Google keeps swapping your pages |
| [New content](new-content.md) | How long your new pages take to get traffic |
| [Content audit](content-audit.md) | Every page sorted by what the data says about it |
| [Content gaps](content-gaps.md) | Growing topics without a clear page |
| [Internal links](internal-links.md) | Pages that could link to a page, and pages with no links |
| [Site migration](site-migration.md) | What each page kept, when it came back and wrong redirects |
| [Recovery after a Google update](google-update-recovery.md) | How far clicks fell after each update and how much came back |
| [Search Console and GA4](search-console-vs-ga4.md) | Why they don't match and which pages have broken tracking |
| [Wrong page ranking](wrong-page-ranking.md) | Searches where Google shows another page than the one you want |
| [Content ROI](content-roi.md) | What each page cost and brought in, next to its clicks |
| [ChatGPT traffic](chatgpt-traffic.md) | Visits from AI assistants in a GA4 export or a server log |
| [Monthly report](monthly-seo-report.md) | A report for each month, and one page for all your sites |
| [Alerts](search-console-alerts.md) | Get told when something falls, drops out of the index or a pull is late |
| [Seasonal calendar](seasonal-calendar.md) | When each topic starts to rise and peaks |
| [Forecast](traffic-forecast.md) | Clicks for the next weeks with a tested range |
| [Index status](index-status.md) | Check sitemaps and index status in bulk |
| [Anonymised queries](anonymised-queries.md) | How much the query reports leave out |
| [Query topics and types](query-topics-and-types.md) | Group and classify queries |
| [Ways to run it](ways-to-run.md) | Local database, BigQuery with the CLI, BigQuery through MCP, local models |

## Reference

| Page | For |
|---|---|
| [README](../README.md) | What it is, how to install it and a list of the SQL reports |
| [AGENTS.md](../AGENTS.md) | The steps and rules a coding agent follows |
| [RUNBOOK.md](../RUNBOOK.md) | Every command, if you want to run it without an agent |
| [kb/glossary.md](../kb/glossary.md) | What the terms mean |
| [kb/mistakes.md](../kb/mistakes.md) | What goes wrong in Search Console analysis and how to check |
| [kb/worked-example-traffic-change.md](../kb/worked-example-traffic-change.md) | A good answer and a bad one to the same question |
| [skills/](../skills/) | Agent skills for analysis, charts, statistics, diagnosis and the data itself |

## Commands at a glance

```
python3 -m toolkit.demo                     demo data in demo/
python3 -m toolkit.run playbooks            the questions the toolkit answers
python3 -m toolkit.run ask <playbook> ...   answer one: a summary, findings and limits
python3 -m toolkit.run list                 the reports behind the playbooks
python3 -m toolkit.run run <report> ...     one report
python3 -m toolkit.run render runs/<dir>    an HTML page with charts and tables
python3 -m toolkit.run pack runs/<dir>      one Markdown file to upload to a chat app
python3 toolkit/mcp_server.py --config ...  the toolkit as MCP tools for a chat app
python3 -m toolkit.run check                stop if recorded numbers changed
```
