# Web Data Toolkit

Pull your Google Search Console data into a local SQLite database, or use the BigQuery bulk export. Then answer questions about it with ready-made SQL reports and fixed analyses. It is free, open source and runs on your own machine.

It is for SEO practitioners, developers, data analysts and AI coding agents who want direct access to their search data without a third party platform.

## What you can do with it

- **Keep your history.** The API gives about 16 months. A local database keeps every day you have pulled.
- **Run the SQL.** [{{report_count}} reports](queries) cover trends, comparisons, [striking distance queries](queries/site/site_striking_distance.sql), [low click rates](queries/site/site_ctr_opportunities.sql) and [cannibalisation](queries/url/url_shared_queries.sql).
- **Use the same reports in BigQuery.** The local tables have the same table and column names as the bulk export, without the search appearance columns.
- **Explain a change.** [Playbooks](/web-data-toolkit/playbooks/) test whether a change is real, then find where and when it happened. The [tutorial](docs/tutorial.md) shows one step by step.
- **Work with an AI agent.** The agent runs fixed reports, so the same question gets the same numbers. See the [prompt library](docs/prompts.md).

## Try it in 2 minutes

The demo data is made up and needs only Python 3.10 or later.

```
git clone https://github.com/heliacon/web-data-toolkit.git
cd web-data-toolkit
python3 -m toolkit.demo
python3 -m toolkit.run ask traffic_change \
  --start 2026-11-03 --end 2026-11-30 \
  --config demo/config.json
```

The [quick start](docs/quick-start.md) explains the output and connects your own property.

## Install with a coding agent

Open an agent that runs on your own computer, such as Claude Code, Codex or Cursor. Paste this:

```
{{install_prompt}}
```

## Where your data goes

The pull scripts write to a database file on your machine. They do not send your data to any third party analytics service. The Search Console sign-in asks for read-only access. If you give an AI agent access to the database, what it does with the data depends on that agent.

## Common questions

| Question | Start here |
|---|---|
| Why did my clicks drop? | [How to diagnose a drop](docs/tutorial.md) |
| Which queries are just off page one? | [Striking distance queries](queries/site/site_striking_distance.sql) |
| Why do Search Console, the API and BigQuery disagree? | [Why the numbers differ](skills/search-console-data/reference/ui-vs-export.md) |
| Is this change real or noise? | [Test a change](skills/search-stats/SKILL.md) |
| Were there errors in Google's data? | [Known data breaks](skills/search-console-data/reference/anomalies.md) |

## Further reading

- [Welcome to my free all-you-can-eat SQL buffet for Google Search Console](https://medium.com/@petedainty/welcome-to-my-free-all-you-can-eat-sql-buffet-for-google-search-console-4e4ee981d1d5): the companion article.
- [Three Ways to Connect AI Agents to Google Search Console Data](https://medium.com/@petedainty/three-ways-to-give-your-ai-agent-google-search-console-data-5b25c04136e7): the approaches and their trade-offs.
