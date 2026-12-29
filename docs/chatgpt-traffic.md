# How much traffic do you get from ChatGPT and Perplexity?

Search Console doesn't know, because those visits don't come from Google. Your analytics or your server log does. Export either one and this counts
the visits from each AI assistant and the pages they went to.

The numbers on this page come from an example site with synthetic data. To follow along, create it with this and add
`--config demo/shop/growth.json` to the commands below:

```
python3 site/showcase.py demo/shop
```

## Count them from Google Analytics

In GA4, open the Landing page report, add Session source / medium as a second column and download the CSV file:

```
python3 -m toolkit.run run ai_visits \
  --start 2026-11-02 --end 2026-11-29 \
  --file demo/shop/visits.csv
```

| assistant | visits | share_of_visits_pct | per_100_google_clicks | top_page | key_events |
|---|---|---|---|---|---|
| ChatGPT | 430 | 1.45 | 1.39 | /guides/camp-coffee | 10.0 |
| Perplexity | 64 | 0.22 | 0.21 | /guides/knots | 2.0 |
| Gemini | 41 | 0.14 | 0.13 | /shop/camping-chairs | 3.0 |

So ChatGPT brings the example site 1.4 visits for every 100 clicks from Google. Those clicks are only from the searches Google names, so against all of them it's less. Export every source and not only the AI ones, because that's where the share comes from.

It knows ChatGPT, Perplexity, Gemini, Copilot, Claude, DeepSeek, Grok, Meta AI, Mistral, Poe and You.com.

## Count them from your server log

A log in the usual Apache or nginx format works too, also when it's gzipped:

```
python3 -m toolkit.run run ai_visits \
  --start 2026-11-02 --end 2026-11-29 \
  --file demo/shop/access.log
```

| assistant | what | visits | top_page |
|---|---|---|---|
| ChatGPT | visits | 8 | /guides/knots/ |
| Perplexity | visits | 3 | /guides/camp-coffee/ |
| ChatGPT | crawled for training | 14 | / |
| ChatGPT | opened for a person | 9 | /guides/knots/ |

This log is only a small part of the example site's traffic, so its numbers are far below the ones from GA4. With your own files they'd be closer, but never the same. A
visit here is a page that somebody opened from outside your site, so clicking on from there doesn't count again.

A log also has the bots, and they're not visitors. "Opened for a person" means the assistant read your page while it was answering someone, who may never
have come to your site. Anyone can write another name in a log, so those rows aren't proof.

## Why the real number is higher

These are only the visits that say where they came from. Apps often don't and neither does a link that somebody copied, so they look like direct visits.

AI Overviews and AI Mode aren't in here at all. They're part of Google, so their clicks are in Search Console and you'll find them with
[the AI report](ai-search.md).

## If it doesn't work

| What it says | What to do |
|---|---|
| `has no lines from` | The log is for other dates |
| `has no rows from` | The export is for other dates |
| `isn't a date this can read` | Write the dates in the file as 2026-11-02 |
| `can't be used here` | Your file has the whole site in it, so leave out `--group`, `--device` and the other filters |
| `lines weren't in the usual log format` | Those lines are left out. If it's most of them, export from GA4 |

## What this can't tell you

It doesn't know what people asked. None of these assistants tell you that.
