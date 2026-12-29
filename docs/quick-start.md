# Quick start

Check Python, clone the repository and choose where your data comes from. You can also try a local demo first without signing in to
anything.

## Get the toolkit

You need Python 3.10 or later and `python3 --version` tells you what you've got. Clone the repository and go into its folder:

```
git clone https://github.com/heliacon/web-data-toolkit.git
cd web-data-toolkit
```

The Python that comes with macOS is 3.9. If yours is older than 3.10, run `./setup.sh` now and then `source .venv/bin/activate` (on Windows,
`.\setup.ps1` then `.\.venv\Scripts\Activate.ps1`).

Now [connect your own data](#part-2-connect-your-own-data) or try the demo below.

## Part 1: try it on the demo data (2 minutes)

There's nothing else to install for this. It makes two years of data for one small site in `demo/`:

```
python3 -m toolkit.demo
```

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

`depth1` is the group of pages one folder deep, because the demo has no page groups of its own. The full findings come after the summary, with the report each
one came from. Each run is saved under `runs/` with its SQL, the results and a `report.html` that has the charts. The path is printed at the end, so
open that in a browser. The [tutorial](tutorial.md) carries on from here with the same data.

To see the same data in the dashboard:

```
python3 -m toolkit.run dashboard --serve --config demo/config.json
```

Open http://127.0.0.1:8765/ and you'll see the last 28 days against the 28 before. It reads the database again when you
refresh the page and Ctrl+C stops it. With your own data you leave out `--config`.

## Part 2: connect your own data

Run these in the toolkit's folder. If you don't have it yet, [get the toolkit](#get-the-toolkit) first.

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

An agent on your own computer can do the setup for you. [Use it with an AI agent](agents.md) has the prompt to paste, the agents it works with
and what they get to see.

## Next

- [Diagnose a drop](tutorial.md) on the demo data.
- [Run everything yourself](../RUNBOOK.md) without an agent.
- [Mistakes to avoid](../kb/mistakes.md) before you send anyone a conclusion.
