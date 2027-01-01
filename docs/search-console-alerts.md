# Get an alert when your search traffic drops

You get an alert when a page group's clicks are at least the percentage you choose below the level expected for the time of year, and the fall is more than normal daily variation.
Search Console is two or three days behind, so it can't warn you on the day itself.

## Check your page groups

`--alert-drop` is how far below the expected clicks a group has to be, in percent, before you want to hear about it:

```
python3 -m toolkit.run alerts --alert-drop 20
```

The expected clicks come from the same weekdays in the eight weeks before, adjusted by what those weeks did last year. If clicks are 25% down and they
fell 15% at the same time last year then they're only about 12% below what's expected, so a limit of 20 doesn't alert. Without complete data from a
year earlier there's no adjustment and `seasonal_adjustment` says so. The fall also has to be more than normal day-to-day variation. Add `--alert-min-clicks 10` to leave out tiny groups.

## Check the pull, the index and slow falls

`--also` looks for three problems that a page group can hide:

```
python3 -m toolkit.run alerts --alert-drop 20 --also all
```

| Check | When it tells you |
|---|---|
| `pulls` | The last day is more than 5 days old, or a day in the last 28 has no searches or no pages |
| `index` | A page dropped out of Google's index between two [index checks](index-status.md#see-what-changed-between-checks) in the last 28 days |
| `falls` | A page [has been fading](content-decay.md) and the largest fall started in the last 12 weeks. It has to be down on last year too |

You can choose, such as `--also pulls,index`. If a check can't be made then it says so, because no alert and no check aren't the same thing.

To leave out a day that you know is wrong, add `--exclude 2026-11-10`. The page groups, the other checks and `impact` all leave it out, the same as `exclude_days` in your config.

With `--json` the page groups are in `rows`, what `--also` found is in `also` and the checks that couldn't be made are in `unchecked`. The message to a webhook stays counts only.

## Run it every day and get told

You don't need to send your data anywhere for this. Save these lines as `check-search.sh` in the toolkit's folder. They get the new days, look for problems and show a
notification on your Mac when there's something to read:

```
#!/bin/sh
cd "$(dirname "$0")" || exit 1
mkdir -p runs
PATH="$PWD/.venv/bin:$PATH"
(cd GSC-setup && python3 basic_gsc_pull.py) > runs/latest.txt 2>&1 &&
  python3 -m toolkit.run refresh --alert-drop 20 --also pulls,falls >> runs/latest.txt 2>&1
case $? in
  0) exit ;;
  3) title="Search alerts" ;;
  *) title="The search check didn't finish" ;;
esac
osascript -e "display notification \"Read runs/latest.txt\" with title \"$title\""
```

On Linux use `notify-send "$title" "Read runs/latest.txt"` as the last line. The `PATH` line is for `.venv`, where `./setup.sh` puts the packages that the pull needs. Run
the script once yourself first with `sh check-search.sh`, so you can sign in to Google if it asks and see that it works. Then add this to `crontab -e` to run it every morning at 9:

```
0 9 * * * sh /path/to/web-data-toolkit/check-search.sh
```

`refresh` always uses the latest day you have, and it says NEW beside an alert the first time and ONGOING after that. You get a notification every day until the alert is gone.
Each site only looks at its own earlier refreshes, so several sites can save to the same folder. Refreshes from before version 1.5 don't say which site they're for, so every alert is NEW once after you update.
If the pull fails or something can't be checked then the title is "The search check didn't finish". `ModuleNotFoundError` in the file means that
the packages aren't there, so run `./setup.sh`. Your computer has to be on at that time. If you use BigQuery then leave out the pull.

| Exit code | What it means |
|---|---|
| 0 | Everything you asked for was checked and there's nothing to look at |
| 3 | There are alerts |
| 1 | Something couldn't be checked, and it says what |

With `--also all`, the index check has to run too or you'll get a 1 every day. Without `--alert-drop` no page group is ever an alert.

## Send a message

No message is sent unless you turn this on. Put a webhook from Slack or something similar in your config:

```
"notify": {
  "webhook": "https://hooks.example.com/your-own-address",
  "name": "my shop"
}
```

Then add `--notify` to `alerts` or `refresh`. The message only has counts in it, like "Search alerts for my shop: 1 page group below what was expected, 2 pages
out of the index". Your pages, searches and clicks are never in it. `name` is up to you and you can leave it out.

Anyone with the webhook address can post to your channel, so treat it like a password.

<details markdown="1"><summary>Use sample data</summary>

These commands create a made-up site on your computer and check it. Its data ends on 29 November 2026, so `--also all` tells you that the last day is
more than 5 days old. The commands exit with code 3 when there's an alert:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run alerts --alert-drop 20 \
  --config demo/shop/growth.json
python3 -m toolkit.run alerts --alert-drop 20 --also all \
  --config demo/shop/growth.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `are too few to tell a fall from chance` | Use more recent days with `--recent-days 14` |
| `wasn't checked` | The reason comes after it, and it's often that the index check hasn't run yet |
| `without --alert-drop no page group is an alert` | Add how big a fall has to be, such as `--alert-drop 20` |
| `refresh always uses the latest day with data` | Use `alerts` with `--end` to look at an earlier day |
| `the message couldn't be sent` | Check the webhook. The alerts themselves are saved as usual |

## What this can't tell you

It won't notice that your site is down, so you want a separate monitor for that.
