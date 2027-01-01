# Connect Search Console data

Check Python, clone the repository and choose where your data comes from.

## Get the toolkit

You need Python 3.10 or later. Clone this release and go into its folder (or [do it without Git](install.md#install-it)):

```
git clone --branch v1.5.1 https://github.com/heliacon/web-data-toolkit.git
cd web-data-toolkit
```

Git's message about a "detached HEAD" is normal for a release. Then run the setup. It finds a Python you already have, installs the packages in the folder and shows you a result on sample data:

| System | Run this in the folder |
|---|---|
| macOS or Linux | `./setup.sh` then `source .venv/bin/activate` |
| Windows | `.\setup.ps1` then `.\.venv\Scripts\Activate.ps1` |

It changes no system software. If it stops, the message has a code and one step to repair it ([all the codes](install.md#error-codes)).

You can stop there, or choose where your data comes from:

- **[Connect with the API](#connect-with-the-api)** to pull up to about 16 months of history into a local database. Start here if you're not sure. You need a property you can
  read in Search Console.
- **[Use an existing BigQuery export](#use-an-existing-bigquery-export)** if the bulk export is already running.
- **[Try sample data](#try-sample-data)** without signing in to anything.

## Connect with the API

Run these in the toolkit's folder:

1. If you haven't run the setup yet, do it now. It installs the packages for the pull scripts:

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

Then [set up the config](#set-up-the-config) and [check the numbers](#check-the-numbers).

The API leaves out anonymised queries, so your totals will be lower than the chart in Search Console. The toolkit's
cross-check won't notice because both of its tables are missing the same rows.

## Use an existing BigQuery export

| Path | What it does | You need |
|---|---|---|
| BigQuery only | Runs the reports on the export without storing anything locally | The bulk export and the `bq` command line |
| BigQuery to local | Copies the bulk export into the local database each day | The bulk export and a service account |

### BigQuery only

1. Sign in with `gcloud init`. The [credentials page](credentials.md#5-read-an-existing-export-from-your-own-machine) has the access you need.
2. [Set up the config](#set-up-the-config) with `"engine": "bigquery"` and your `project` and `dataset` in it.
3. [Check the numbers](#check-the-numbers).

### BigQuery to local

1. Follow [Connect with the API](#connect-with-the-api) with a [service account](credentials.md#3-service-account-no-browser), but run `basic_big_query_pull.py` in place of `basic_gsc_pull.py`. It has its own settings at the top: `PROJECT`, `DATASET`, `SITE_URL` and `START_DATE`.
2. [Set up the config](#set-up-the-config). Leave `"engine"` as it is, because the reports read your local copy.
3. [Check the numbers](#check-the-numbers).

### Before you compare dates

The export only has days from when you turned it on, so many people pull the history with the API first and move to the export later. BigQuery has the
anonymised queries, which means clicks and
impressions step up on the day you switch. Add that date to `known_breaks` in your config and don't compare across it.
With `"affects": ["clicks", "impressions", "ctr", "position"]` in the entry, `ask explain_metrics` doesn't compare those numbers across it.

If you don't have the export yet, [create it](credentials.md#4-create-the-bulk-export-to-bigquery) first.

## Set up the config

However you connect, copy the example config and fill in your property, host and brand name:

```
cp toolkit/config.example.json toolkit/config.json
```

## Check the numbers

Do this before you use them:

```
python3 -m toolkit.run run overview \
  --start 2026-11-01 --end 2026-11-28
```

You're looking for a note that says `cross-check: ... - ok`, which means the two Search Console tables agree.

Then ask it something. `python3 -m toolkit.run playbooks` lists the questions it knows how to answer.

## Try sample data

The setup has already done this. To do it without the setup, you only need Python 3.10 or later. It takes two minutes, with no sign-in and nothing else to install. It makes two years of data for one small site in `demo/`:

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

## With a coding agent

An agent on your own computer can do the setup for you. [Use it with an AI agent](agents.md) has the prompt to paste, the agents it works with
and what they get to see.

## Next

- [Diagnose a drop](tutorial.md) on the demo data.
- [Run everything yourself](../RUNBOOK.md) without an agent.
- [Mistakes to avoid](../kb/mistakes.md) before you send anyone a conclusion.
