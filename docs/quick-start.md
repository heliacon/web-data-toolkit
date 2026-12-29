# Quick start

Try it on the synthetic data first, since that only needs Python. After that you can connect your own Search Console
property.

## Part 1: try it on the demo data (2 minutes)

You need Python 3.10 or later and `python3 --version` tells you what you've got. The one that comes with macOS is 3.9, so
if yours is older run `./setup.sh` in the folder after you clone it, then `source .venv/bin/activate` (on Windows,
`.\setup.ps1` then `.\.venv\Scripts\Activate.ps1`). There's nothing else to install for the demo.

```
git clone https://github.com/heliacon/web-data-toolkit.git
cd web-data-toolkit
python3 -m toolkit.demo
```

This is a much smaller site than the shop on the website's home page, so that you can check the numbers by hand.

You now have `demo/demo.db` and `demo/config.json`: two years of one small site, with a spike on 20 October 2026 and a
real drop from 10 November 2026.

Ask it why clicks changed:

```
python3 -m toolkit.run ask traffic_change \
  --start 2026-11-03 --end 2026-11-30 \
  --config demo/config.json
```

It starts with a short summary:

```
- Clicks fell from 25.7 to 10.5 a day (-59.2%).
- The biggest change is in depth1 (-15.2 a day).
- Click rate accounts for -11.6 clicks a day and impressions for -3.7.
- Without the odd day (20 October 2026) the change is -30.0%.
- 3 Google updates overlap these dates. That's timing and doesn't show a cause.
```

The full findings come after it, with every number and the report each one came from:

```
1. Clicks per day 25.71 -> 10.5 (-59.2%); impressions per day 171.4 -> 150.0;
   CTR 0.15 -> 0.07; average position 4.0 -> 4.0 (lower is higher on the page).
```

`depth1` is the group of pages one folder deep, because the demo has no page groups of its own. Each run is
saved under `runs/` with its SQL, the results and a `report.html` that has the charts. The path is printed at the end, so
open that in a browser. The [tutorial](tutorial.md) carries on from here with the same data.

There's a dashboard as well:

```
python3 -m toolkit.run dashboard --serve --config demo/config.json
```

Open http://127.0.0.1:8765/ and you'll see the last 28 days against the 28 before. It reads the database again when you
refresh the page and Ctrl+C stops it. Once you've set up your own data you can leave out `--config`.

## Part 2: connect your own data

You need a Search Console property you can read and one of these:

| Path | What it does | You need |
|---|---|---|
| API | Pulls up to about 16 months of history into a local database | Search Console read access |
| BigQuery to local | Copies the bulk export into the same local database each day | The bulk export set up and a service account |
| BigQuery only | Runs the reports on the export without storing anything locally | The bulk export and the `bq` command line |

If you're not sure, start with the API to get the history and move to BigQuery to local once your export is running.

The API leaves out anonymised queries, so your totals will be lower than the chart in Search Console. The toolkit's
cross-check won't notice because both of its tables are missing the same rows. BigQuery has them, which means clicks and
impressions step up on the day you switch. Add that date to `known_breaks` in your config and don't compare across it.
With `"affects": ["clicks", "impressions", "ctr", "position"]` in the entry, `ask explain_metrics` doesn't compare those numbers across it.

Going straight to BigQuery? Skip steps 1 to 3, sign in with `gcloud init` and set `"engine": "bigquery"`, `project` and
`dataset` when you get to step 4. The [credentials page](credentials.md#5-bigquery-from-your-own-machine-with-the-toolkit)
has the details.

1. Install the packages for the pull scripts:

   ```
   ./setup.sh        # Windows: .\setup.ps1
   ```

2. Put your credential file in `GSC-setup/`. That's `client_secret.json` for OAuth or `service_account.json` for a
   service account and [credentials.md](credentials.md) shows you how to get either. Git ignores both files, so please
   don't force them in.

3. Set the property and dates at the top of `GSC-setup/basic_gsc_pull.py`. If you're using OAuth, change `AUTH_METHOD` to
   `"oauth"` as well because the default is `"service_account"`. Then pull the data (on Windows, activate with
   `.\.venv\Scripts\Activate.ps1`):

   ```
   source .venv/bin/activate
   cd GSC-setup
   python basic_gsc_pull.py
   python basic_check.py
   cd ..
   ```

4. Copy the example config and fill in your property, host and brand name:

   ```
   cp toolkit/config.example.json toolkit/config.json
   ```

5. Check the numbers before you use them:

   ```
   python3 -m toolkit.run run overview \
     --start 2026-11-01 --end 2026-11-28
   ```

   You're looking for a note that says `cross-check: ... - ok`, which means the two Search Console tables agree.

6. Ask it something. `python3 -m toolkit.run playbooks` lists the questions it knows how to answer.

## With a coding agent

### Run the agent on your own computer

A desktop or terminal agent works much better for this than one in the cloud or a browser. Your database and credentials
stay where they are, where a cloud agent would need you to upload them. OAuth also opens a browser on whichever machine
runs the pull, so it needs to be yours.

### Pick an agent

| Agent | Runs as | Get it |
|---|---|---|
| Claude Code | Terminal and inside the Claude desktop app | [Claude Code](https://code.claude.com/docs/en/overview), [Claude desktop app](https://claude.com/download) |
| Codex | Terminal | [openai/codex](https://github.com/openai/codex) |
| Cursor | Desktop code editor with an agent | [Cursor](https://cursor.com/download) |

Anything that can run commands and read files on your computer will do, including an agent on a local model.
[Test the local model first](ways-to-run.md#5-a-local-model) though.

Open the agent in the folder you want the toolkit in and paste the install prompt from the top of the
[README](../README.md). It'll read [AGENTS.md](../AGENTS.md) and take it from there. The [prompt library](prompts.md) has
plenty more for afterwards.

## Next

- [Diagnose a drop](tutorial.md) on the demo data.
- [Run everything yourself](../RUNBOOK.md) without an agent.
- [Mistakes to avoid](../kb/mistakes.md) before you send anyone a conclusion.
