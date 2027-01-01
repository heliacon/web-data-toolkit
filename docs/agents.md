# Connect Google Search Console to Claude, Codex or any agent

For browser tools without a connected property, see [WebMCP setup and example prompts](webmcp.md).

Your agent has to be able to run commands and read files on your computer, or use MCP. It runs reports that are already written, so it doesn't
make up its own SQL.

| Way | Use it when | What you do |
|---|---|---|
| [Coding agent](#1-any-coding-agent) | Your agent can run commands on your computer | Paste one prompt |
| [Agent skills](#2-agent-skills-for-search-console) | You want it to understand Search Console data in every project | Link five folders |
| [MCP server](#3-mcp-server) | Your app can't run commands but can use MCP | Add an entry to its config |
| [Local agent](#4-local-agents) | You want the model on your computer too | Pick an agent and a model, then test it |

You need Python 3.10 or later and access to a Search Console property. The [credentials guide](credentials.md) covers the
Google side. I've tested this with Claude Code and some [local models](ways-to-run.md#5-a-local-model). The setup for Codex, Cursor,
OpenCode, Goose and LM Studio comes from their own documentation, so tell me if one of them has changed.

## What the agent sees

Your database and Google credentials stay on your computer, but whatever a hosted agent reads to answer you goes to the company that runs
its model. An agent in the cloud would also need you to upload your database and credentials, and OAuth opens a browser on whichever machine runs the
pull, so use one that runs on your own computer. What it reads includes the queries and pages in the results. If that's a problem you can use a [local agent](#4-local-agents), or run the
analysis yourself and give the agent the file from `pack --redact-queries`, which has a label in place of each search query.

## 1. Any coding agent

[Claude Code](https://code.claude.com/docs/en/overview) runs in the terminal and in the [Claude desktop app](https://claude.com/download),
[Codex](https://github.com/openai/codex) runs in the terminal and [Cursor](https://cursor.com/download) is a code editor. Open yours in the
folder you want the toolkit in and paste this:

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

That ends with a result on sample data. To go on with your own, use the [prompt to connect your data](prompts.md#set-up).

Then ask it whatever you like, such as:

- Why did organic traffic drop last month?
- Did the core update affect us?
- Which searches are close to page one?

The [prompt library](prompts.md) has more and tells you which command each one should run.

## 2. Agent skills for Search Console

A skill is a folder of instructions that your agent loads when a question needs it. [Agent Skills](https://agentskills.io) is
an open standard so the same folders work in all of the agents below. There are five:

| Skill | What it teaches the agent |
|---|---|
| `gsc-analysis` | Which report or playbook answers your question |
| `search-console-data` | What clicks, impressions, CTR and position count and why totals differ |
| `seo-diagnosis` | What can cause a change and how to check |
| `search-stats` | How to tell a real change from the usual ups and downs |
| `search-charts` | Which chart to use |

Clone the toolkit and link them into the folder your agent reads. For Claude Code:

```
mkdir -p ~/.claude/skills
ln -s /path/to/web-data-toolkit/skills/* ~/.claude/skills/
```

For Codex, Cursor, OpenCode, Goose and Gemini CLI:

```
mkdir -p ~/.agents/skills
ln -s /path/to/web-data-toolkit/skills/* ~/.agents/skills/
```

Cline reads `~/.cline/skills/`.

## 3. MCP server

You probably don't need this if your agent can already run commands. If it can't, the toolkit has its own MCP server that runs
on your computer and reads your local database or BigQuery. Go through the [quick start](quick-start.md) first. Then for
Claude Code:

```
claude mcp add web-data-toolkit -- \
  python3 /path/to/web-data-toolkit/toolkit/mcp_server.py \
  --config /path/to/web-data-toolkit/toolkit/config.json
```

For Codex:

```
codex mcp add web-data-toolkit -- \
  python3 /path/to/web-data-toolkit/toolkit/mcp_server.py \
  --config /path/to/web-data-toolkit/toolkit/config.json
```

Cursor, LM Studio and others read an `mcpServers` file and [ways to run it](ways-to-run.md#4-the-toolkits-own-mcp-server) has
the entry to paste in.

## 4. Local agents

If both the model and the agent run on your computer, with no cloud model as a fallback and no web tools switched on, then your searches and pages aren't sent to an AI company. You need an agent and something to
run the model:

| Agent | What it is | Local models through |
|---|---|---|
| [OpenCode](https://opencode.ai/docs/providers/) | Open source coding agent for the terminal | Ollama, LM Studio or vLLM |
| [Goose](https://goose-docs.ai/docs/getting-started/providers/) | Open source agent, desktop app or terminal | Ollama, LM Studio or Ramalama |
| [Cline](https://docs.cline.bot/running-models-locally/overview) | Open source coding agent for your editor | Ollama or LM Studio |
| [Codex](https://docs.ollama.com/integrations/codex) | OpenAI's coding agent | Ollama |
| [LM Studio](https://lmstudio.ai/docs/app/mcp) | Desktop app that runs the model and the chat | Itself, with the toolkit's MCP server |

The first four take the same prompt as any other coding agent. If you have Ollama, this starts OpenCode on a model you choose:

```
ollama launch opencode
```

Make sure you pick a local model because Ollama offers cloud ones too. Give it plenty of room as well: Ollama says agents need a
[context length](https://docs.ollama.com/context-length) of at least 64,000 tokens.

Local models get more wrong when they write up the answer. Both of the ones I tested on the demo data worked out figures of
their own and one of those was wrong, so keep `FINDINGS.md` open next to the answer.
[This command scores your model](ways-to-run.md#5-a-local-model) on the demo data before you rely on it.

## Check the answer

Every finding names the report it came from. Before you use a figure, run that report yourself or ask the agent for the SQL and see that you get
the same number. On the MCP server `get_sql` takes the same arguments as `run_report`, such as `device`, `country` and `search_type`, so the SQL is for the same part of your site.
