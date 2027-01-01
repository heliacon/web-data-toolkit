# How much traffic do you get from ChatGPT and Perplexity?

Count the visits from AI assistants in a GA4 export or a server log and see which pages they went to. Visits that don't say where they
came from will be missing, so the real number is higher.

## Count them from Google Analytics

In GA4, open the Landing page report and add Session source / medium as a second column. Export every source and not only the AI ones, because the share is out of all of your
visits. Then download the CSV file and run this:

```
python3 -m toolkit.run run ai_visits \
  --start 2026-11-02 --end 2026-11-29 \
  --file visits.csv
```

Sample output:

| assistant | visits | share_of_visits_pct | per_100_google_clicks | top_page | key_events |
|---|---|---|---|---|---|
| ChatGPT | 430 | 1.45 | 1.39 | /guides/camp-coffee | 10.0 |
| Perplexity | 64 | 0.22 | 0.21 | /guides/knots | 2.0 |
| Gemini | 41 | 0.14 | 0.13 | /shop/camping-chairs | 3.0 |

`top_page` is the page with most visits, out of the ones the file names. If there's no page for some of the visits, they still count and `visits_without_page` says how many.

`per_100_google_clicks` only has clicks from the searches Google
names, so against all of them it's less.

<details markdown="1"><summary>Assistants it knows</summary>

ChatGPT, Perplexity, Gemini, Copilot, Claude, DeepSeek, Grok, Meta AI, Mistral, Poe and You.com.

</details>

## Count them from your server log

A log in the usual Apache or nginx format works too, also when it's gzipped:

```
python3 -m toolkit.run run ai_visits \
  --start 2026-11-02 --end 2026-11-29 \
  --file access.log
```

Sample output:

| assistant | what | visits | top_page |
|---|---|---|---|
| ChatGPT | visits | 8 | /guides/knots/ |
| Perplexity | visits | 3 | /guides/camp-coffee/ |
| ChatGPT | crawled for training | 14 | / |
| ChatGPT | opened for a person | 9 | /guides/knots/ |

The sample log is much smaller than the sample GA4 export, so don't compare the two tables. A
visit here is a page that somebody opened from outside your site, so clicking on from there doesn't count again.

A log also has the bots, and they're not visitors. "Opened for a person" means the assistant read your page while it was answering someone, who may never
have come to your site. Anyone can write another name in a log, so those rows aren't proof.

## Which referrals may be missing

These are only the visits that say where they came from. Some visits may be missing because the app or browser didn't send a referrer, or because somebody copied the link. Those look like direct visits. A visit with no referrer could have come from anywhere, so you can't tell how many are missing.

AI Overviews and AI Mode aren't in here at all. They're part of Google, so their clicks are in Search Console and you'll find them with
[the AI report](ai-search.md).

<details markdown="1"><summary>Use sample data</summary>

Create the sample dataset, which is a made-up site, and reproduce this result:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run run ai_visits \
  --start 2026-11-02 --end 2026-11-29 \
  --file demo/shop/visits.csv \
  --config demo/shop/growth.json
python3 -m toolkit.run run ai_visits \
  --start 2026-11-02 --end 2026-11-29 \
  --file demo/shop/access.log \
  --config demo/shop/growth.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `has no lines from` | The log is for other dates |
| `has no rows from` | The export is for other dates |
| `have the same heading` | Two columns have the same name, so delete or rename the one you don't need |
| `that's money and not a count` | The key events column has amounts in it. Export it again with the count |
| `isn't a date this can read` | Write the dates in the file as 2026-11-02 |
| `has no date and is left out` | Nobody knows which dates those visits are for. Export it again with a date in every row, or without the date column |
| `has no source and is left out` | Those visits aren't in the count or in the share. Export it again with the source in every row |
| `can't be used here` | Your file has the whole site in it, so leave out `--group`, `--device` and the other filters |
| `lines weren't in the usual log format` | Those lines are left out. If it's most of them, export from GA4 |

## What this can't tell you

It doesn't know what people asked. None of these assistants tell you that.
