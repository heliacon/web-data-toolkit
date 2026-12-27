# Connect Google Search Console to Claude, Codex or any agent

The toolkit is not tied to one agent. Claude Code, Codex, Cursor, OpenCode, Goose or an app such as LM Studio can all use it, because it is
ordinary commands and text files. Your data stays in a database you own. The agent runs the toolkit's reports and tells you
what they found, so it does not have to write its own SQL or do the sums.

| Way | Use it when | What you do |
|---|---|---|
| [Coding agent](#1-any-coding-agent) | Your agent can run commands on your computer | Paste one prompt |
| [Agent skills](#2-agent-skills-for-search-console) | You want your agent to know the rules of Search Console data in every folder | Link five folders |
| [MCP server](#3-mcp-server) | Your app cannot run commands but can use MCP | Add one entry to its config |
| [Local agent](#4-local-agents) | You want the model on your computer too | Pick an agent and a local model, then test it |

You need Python 3.10 or later and access to a Search Console property. The [credentials guide](credentials.md) covers the
Google side.

## 1. Any coding agent

Open your agent in the folder you want the toolkit in and paste this:

```
Install the Web Data Toolkit from https://github.com/heliacon/web-data-toolkit.
Clone it, read AGENTS.md and follow its steps in order. They start by asking
me for my Search Console property, the data path, the credential method and
the dates, then check the install on demo data. Do not guess my answers.
Do not create Google credentials or projects for me. Tell me where the
credential file goes and wait for me to put it there.
```

Then ask in plain words. The [prompt library](prompts.md) has more, with the command each one should run:

- Why did organic traffic drop last month?
- Did the core update affect us?
- Which searches are close to page one?

## 2. Agent skills for Search Console

A skill is a folder of instructions that an agent loads when your question needs it. [Agent Skills](https://agentskills.io) is
an open standard, so the same folders work in all the agents below. The toolkit has five:

| Skill | What the agent gets from it |
|---|---|
| `gsc-analysis` | Which report or playbook answers your question |
| `search-console-data` | What clicks, impressions, CTR and position count and where totals differ |
| `seo-diagnosis` | A checklist of causes and the evidence each one needs |
| `search-stats` | How to tell a real change from normal ups and downs |
| `search-charts` | Which chart to use |

Clone the toolkit, then link the skills into the folder your agent reads. For Claude Code:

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

The toolkit has its own MCP server for Search Console data. It runs on your computer and reads the local database or
BigQuery. Any MCP client can use it. Set the toolkit up with the [quick start](quick-start.md) first. For Claude Code:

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

For Cursor, LM Studio or another app that reads an `mcpServers` file, [ways to run it](ways-to-run.md#4-the-toolkits-own-mcp-server) has the
entry to paste.

## 4. Local agents

With a local model, your searches and pages are never sent to an AI company. You need an agent and something to run the model:

| Agent | What it is | Local models through |
|---|---|---|
| [OpenCode](https://opencode.ai/docs/providers/) | Open source coding agent for the terminal | Ollama, LM Studio or vLLM |
| [Goose](https://goose-docs.ai/docs/getting-started/providers/) | Open source agent, desktop app or terminal | Ollama, LM Studio or Ramalama |
| [Cline](https://docs.cline.bot/running-models-locally/overview) | Open source coding agent for your editor | Ollama or LM Studio |
| [Codex](https://docs.ollama.com/integrations/codex) | OpenAI's coding agent | Ollama |
| [LM Studio](https://lmstudio.ai/docs/app/mcp) | Desktop app that runs the model and the chat | Itself, with the toolkit's MCP server |

The first four take the same prompt as any coding agent. With Ollama, this starts OpenCode on a model you choose:

```
ollama launch opencode
```

Two things to set:

- **Choose a local model.** Ollama also offers cloud models, which do not run on your computer.
- **Give it room.** Ollama says agents need a [context length](https://docs.ollama.com/context-length) of at least 64,000 tokens.

Local models make more mistakes when they write the answer up. In our tests on demo data both models worked out figures of
their own and one figure was wrong. Read `FINDINGS.md` next to the answer. [Test your model](ways-to-run.md#5-a-local-model) before you trust
it: one command scores it on demo data.

## What the agent sees

With a local database, the data file and your Google credentials stay on your computer. Whatever the agent reads to answer
you goes to the company that runs its model, including the queries and pages in a result. A local model keeps that on your
computer. To keep search queries out of it, run the analysis yourself and give the agent the file from `pack --redact-queries`, which replaces each query with a label.

## Check the answer

Every finding names the report it came from. Ask the agent for the SQL, or run the same command yourself: you should get the
same numbers.
