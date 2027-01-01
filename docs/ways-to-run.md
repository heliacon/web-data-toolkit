# Ways to run it

Use SQLite for a local copy of your data or BigQuery for the bulk export. That's where the data is. Who runs the commands is a separate choice: you, or an agent.

## Compare the ways

### Where the data is

| Way | Where the data is | What runs | What an agent needs |
|---|---|---|---|
| [Local database](#1-local-database) | `GSC-setup/gsc.db` on your machine | Everything | To run commands, or no agent at all |
| [BigQuery with the Google Cloud CLI](#2-bigquery-with-the-google-cloud-cli) | The bulk export in BigQuery | Everything, with a cost check first | To run commands, with `bq` signed in |

### How an agent gets to it

You don't need any of these to run the commands yourself.

| Way | Where the data is | What runs | What the agent needs |
|---|---|---|---|
| [BigQuery through an MCP server or connector](#3-bigquery-through-an-mcp-server-or-connector) | The bulk export in BigQuery | Only the SQL | A BigQuery connector |
| [The toolkit's own MCP server](#4-the-toolkits-own-mcp-server) | Local database or BigQuery | Everything that reads data | An MCP client, such as a desktop app |
| [A local model](#5-a-local-model) | Any of the above | Any of the above | A model you've tested with `agent_check` |

## How an agent fits in

The agent runs the same commands that you would:

```mermaid
sequenceDiagram
    participant Y as You
    participant A as Your agent<br/>cloud or local model
    participant T as Web Data Toolkit<br/>on your machine
    participant D as Your data<br/>SQLite or BigQuery
    participant G as Search Console<br/>at Google
    G->>D: daily pull or bulk export
    Y->>A: Why did clicks drop?
    A->>T: ask traffic_change
    T->>D: the same SQL every time
    D-->>T: rows
    Note over T: tests, splits, limits
    T-->>A: numbered findings
    A-->>Y: the answer
```

If your agent can only get at BigQuery through a connector, the toolkit can't do the analysis for it:

```mermaid
sequenceDiagram
    participant Y as You
    participant A as Your agent<br/>such as a chat app
    participant C as Connector<br/>MCP server
    participant D as BigQuery<br/>bulk export
    Y->>A: Why did clicks drop?
    A->>C: SQL from the toolkit
    C->>D: runs the query
    D-->>C: rows
    C-->>A: rows
    Note over A: the agent does the sums
    A-->>Y: the answer
```

The same data, dates, config and version of the toolkit give the same figures whichever agent does the asking. What an agent then says
about them can still vary.

## 1. Local database

This is the default. The pull scripts copy your data into SQLite and after that every report, playbook and chart runs offline on
your own machine.

```
python3 -m toolkit.run ask traffic_change --start 2026-11-01 --end 2026-11-28
```

The [quick start](quick-start.md) sets it up and [credentials.md](credentials.md) covers the Google side.

## 2. BigQuery with the Google Cloud CLI

Set `"engine": "bigquery"`, `project` and `dataset` in `toolkit/config.json` and the toolkit runs its queries through the
`bq` command line, signed in as you. It does a dry run of each query first and stops if it's over your `cost_limit_gb`. It
also sets `--maximum_bytes_billed` in case the estimate is wrong.

```
gcloud init
python3 -m toolkit.run ask diagnose --start 2026-11-10 --end 2026-11-30 --estimate
python3 -m toolkit.run ask diagnose --start 2026-11-10 --end 2026-11-30
```

All the playbooks work here. So does the `appearance` report for rich results, which you can't run locally because the
local copy doesn't have those columns. [Credentials section 5](credentials.md#5-read-an-existing-export-from-your-own-machine)
has the install and the roles you need.

## 3. BigQuery through an MCP server or connector

This is for chat apps and anything else without a command line. Google has two options:

| Server | How it connects | Keeping it read only | Docs |
|---|---|---|---|
| BigQuery remote MCP server | Add `https://bigquery.googleapis.com/mcp` as a remote MCP server in your client and sign in with your Google account | Use the `execute_sql_readonly` tool. `execute_sql` is the only one that can write | [Use the BigQuery MCP server](https://cloud.google.com/bigquery/docs/use-bigquery-mcp) |
| MCP Toolbox for Databases | Runs on your machine with its prebuilt BigQuery tools and needs `BIGQUERY_PROJECT` | Set `BIGQUERY_READONLY=true` | [googleapis/mcp-toolbox](https://github.com/googleapis/mcp-toolbox) |

The rows that a query gives go to the chat app and to the company that runs its model, so check that your client is fine with that.

The remote server needs the `roles/mcp.toolUser`, BigQuery Job User and BigQuery Data Viewer roles.

A connector only runs SQL, so you lose the playbooks, the statistical tests and the per-day maths because they're in the toolkit's
Python. The agent can still use the SQL though:

```
python3 -m toolkit.run sql contribution --engine bigquery --start 2026-11-03 --end 2026-11-30
```

That prints two queries, one for the totals in each period and one for the number of days that have data. Divide the first by
the second, otherwise a few missing days look like a drop in traffic. You can also fill in the placeholders in any of the
reports in `queries/` and run them the same way.

If your agent can run commands then use way 2, since it's the same data and you get all of the analysis.

You can also run everything yourself and give the chat app the results. `python3 -m toolkit.run pack runs/<folder>` writes a
`PACK.md` with the findings, the limits, the rows, the SQL and the rules for reporting them. It doesn't include your database. If
you add `--redact-queries` then you get a `PACK-redacted.md` that swaps each query for a label like query-001 and leaves out the
SQL.

## 4. The toolkit's own MCP server

If you have a desktop chat app that can't run commands but does speak MCP, this gives it the whole analysis as tools:
`list_playbooks`, `list_reports`, `ask`, `run_report`, `get_sql`, `check`, `render`, `dashboard` and `pack`. It runs on
your machine with nothing extra to install. `get_sql` takes the same arguments as `run_report`, so you can see the SQL behind any result. The tools can't edit your config or record periods. The app gets the results, so with a hosted model they go to the company that runs it.

For Claude Code:

```
claude mcp add web-data-toolkit -- \
  python3 /path/to/web-data-toolkit/toolkit/mcp_server.py \
  --config /path/to/web-data-toolkit/toolkit/config.json
```

For an app that reads an `mcpServers` file:

```
{"mcpServers": {"web-data-toolkit": {"command": "python3",
  "args": ["/path/to/web-data-toolkit/toolkit/mcp_server.py",
           "--config", "/path/to/web-data-toolkit/toolkit/config.json"]}}}
```

When it connects, the server tells the app how to report the results: quote the findings as they're written, keep the limits
next to the headline and don't blame a Google update just because the dates line up.

## 5. A local model

A local model can run this because the toolkit does the difficult part. The model picks a command and tells you what came
back without changing it, which sounds easy but some are much better at it than others. Test yours on the demo data before you
let it loose on your own:

```
python3 -m toolkit.agent_check --base-url http://127.0.0.1:11434/v1 --model <name>
```

It works with any OpenAI-compatible server, so Ollama, LM Studio, llama.cpp, vLLM and LiteLLM are all fine. There are three parts:

- **Routing** asks 6 questions with only AGENTS.md to go on and checks it picked the right playbook or report with the right
  dates. If a command fails, it sees the error and gets one more go.
- **Reporting** makes 6 checks on how it writes up the `traffic_change` findings. It should have the headline, the figure
  without the outlier day, the outlier day itself and the click-rate split. It shouldn't blame a Google update or include any
  numbers that aren't in the findings.
- **Traps** asks 8 questions from `evals/traps.json` that each have one number as the answer. It gets AGENTS.md and
  `kb/mistakes.md` and up to 3 rounds of commands. If it gets one wrong, you're told which mistake it made.

If you're using a local model then have `FINDINGS.md` open next to its answer, pick the model with the best
routing score and run `agent_check` again whenever you change the model or AGENTS.md.

<details markdown="1"><summary>Test cases and results for two local models</summary>

The traps use a separate copy of the demo data with extra rows for October and November 2026, so every wrong method gives a
different number. The questions are for 3-30 November 2026 unless they say otherwise:

| Case | Question | Right | Tolerance | The trap gives |
|---|---|---|---|---|
| site_position | site average position, web | 10.0 | 0.1 | 7.8 mean of row positions, 9.0 without the +1, 10.63 URL table, 9.57 mean of devices |
| page_position | average position of /a, web | 8.125 | 0.05 | 9.5 mean of row positions, 7.125 without the +1, 10.0 the site's position |
| page_share | share of web impressions on /a | 28.07% | 0.3 | 31.37% page impressions over site impressions |
| site_impressions | site impressions, web | 14,280 | 70 | 15,960 URL table, 5,600 without anonymised queries, 25,480 web and image added |
| site_ctr | site click rate, web | 3.235% | 0.1 | 2.895% URL table, 5.25% without anonymised queries, 2.033% web and image, 8.52% mean of query classes |
| combined_ctr | click rate of brand and non-brand together, web | 5.25% | 0.1 | 11.81% mean of the two click rates |
| october_november | change in web clicks, October to November | -45.24% | 0.3 | -47.0% month totals over 31 and 30 days |
| image_ctr | site click rate, image search | 0.5% | 0.05 | 2.033% web and image added, 3.235% web only |

The right answers come from the toolkit's own reports and the tests work out both those and the wrong ones again. I haven't run
a real model through the traps yet.

These are the routing and reporting results from 17 December 2026, using 4-bit MLX builds on an Apple Silicon Mac at
temperature 0:

| Model | Runs | Routing | Reporting | What went wrong |
|---|---|---|---|---|
| Qwen3-Coder-30B-A3B-Instruct | 2 | 5/6 and 3/6 | 3/6 and 5/6 | It used the wrong dates, blamed the update once and worked out an impressions percentage of its own |
| Mistral-Small-3.2-24B-Instruct-2506 | 1 | 6/6 | 4/6 | It worked out percentages of its own and left out the figure without the outlier day |

The same model got different scores on its two runs, even at temperature 0, so run it a few times.

Both models worked out numbers of their own that weren't in the findings and one of those was wrong.

</details>
