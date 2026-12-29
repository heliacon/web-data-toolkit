# Get an alert when your search traffic drops

A fixed limit such as "tell me when clicks fall by 20%" goes off every weekend and every Christmas. This compares your latest days with the same weekdays in the
eight weeks before, and with what those weeks did last year.

The numbers on this page come from an example site with synthetic data. To follow along, create it with this and add
`--config demo/shop/growth.json` to the commands below:

```
python3 site/showcase.py demo/shop
```

## Check your page groups

`--alert-drop` is how big a fall has to be, in percent, before you want to hear about it:

```
python3 -m toolkit.run alerts --alert-drop 20
```

You get an alert when a page group fell by that much and it's also more than normal day-to-day variation. Add `--alert-min-clicks 10` to leave out tiny groups.

## Check the pull, the index and slow falls

`--also` looks for three problems that a page group can hide:

```
python3 -m toolkit.run alerts --alert-drop 20 --also all
```

| Check | When it tells you |
|---|---|
| `pulls` | The last day is more than 5 days old, or a day in the last 28 has no data |
| `index` | A page dropped out of Google's index between two [index checks](index-status.md#see-what-changed-between-checks) in the last 28 days |
| `falls` | A page [has been fading](content-decay.md) and the largest fall started in the last 12 weeks. It has to be down on last year too |

You can choose, such as `--also pulls,index`. If a check can't be made then it says so, because no alert and no check aren't the same thing.

## Run it every day

`alerts` ends with exit code 3 when there's something to look at, so a scheduler can act on it. `refresh` takes the same options and also tells you which alerts are new:

```
python3 -m toolkit.run refresh --alert-drop 20 --also all
```

## Send a message

Nothing leaves your computer unless you turn this on. Put a webhook from Slack or something similar in your config:

```
"notify": {
  "webhook": "https://hooks.example.com/your-own-address",
  "name": "my shop"
}
```

Then add `--notify` to `alerts` or `refresh`. The message only has counts in it, like "Search alerts for my shop: 1 page group below what was expected, 2 pages
out of the index". Your pages, searches and clicks are never in it. `name` is up to you and you can leave it out.

Anyone with the webhook address can post to your channel, so treat it like a password.

## If it doesn't work

| What it says | What to do |
|---|---|
| `are too few to tell a fall from chance` | Use more recent days with `--recent-days 14` |
| `wasn't checked` | The reason comes after it, and it's often that the index check hasn't run yet |
| `the message couldn't be sent` | Check the webhook. The alerts themselves are saved as usual |

## What this can't tell you

Search Console is two or three days behind, so this can't warn you on the day itself. It won't notice that your site is down either, and you want a separate monitor for that.
