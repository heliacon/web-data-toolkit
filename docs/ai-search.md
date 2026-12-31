# How to track AI Overviews in Google Search Console

See your clicks and impressions from AI Overviews and AI Mode as a share of all your search traffic. Google gives you one figure for the two of
them and it doesn't say which searches they came from.

## What Search Console shows for AI Overviews and AI Mode

You get clicks, impressions and CTR by page, country and device from 18 May 2026. There's no split by query and Google doesn't separate
AI Overviews from AI Mode in the report or the API. On BigQuery you need the API pull as well, because the export doesn't have these figures.

## Get the generative AI data from the API

Set up the [API pull](quick-start.md#connect-with-the-api) first because this uses the same property, credentials and
database. Then run:

```
source .venv/bin/activate
cd GSC-setup
python basic_ai_pull.py
python basic_check.py
cd ..
```

The first run gets everything since 18 May 2026. After that it only gets the new days and the last week again, in case Google has
changed them. If you use the bulk export then you still need this, as well as a local database for it to go in.

If you want Google Lens and Circle to Search or Discover as well, add `webMultimodal` or `discover` to `SEARCH_TYPES` at the
top of the script. Then add `--search-type WEB_MULTIMODAL` or `--search-type DISCOVER` to the `ai_share` and
`ai_share_movers` commands below. Google doesn't split Discover by device.

## How much traffic comes from AI Overviews and AI Mode?

```
python3 -m toolkit.run run ai_share \
  --start 2026-05-18 --end 2026-11-29
```

You get a row for each week and a line that compares the start with the end. Sample output:

```
AI share of impressions: 4.54% in the first 4 full weeks (from 2026-05-18), 11.77% in the last 4 (from 2026-10-26)
AI share of clicks: 2.41% in the first 4 full weeks (from 2026-05-18), 5.45% in the last 4 (from 2026-10-26)
```

The overall figures already include the AI ones, so the share is AI divided by the total. Both halves come from the same kind of
API request. The totals in your main tables would make the share too high, since the API leaves out
[anonymised queries](../skills/search-console-data/SKILL.md#anonymised-queries) when you ask for queries.

If the share goes up, look at `ai_impressions` and `impressions` before you say why. You could be getting more AI impressions, or
the same number while everything else fell.

### Days when Google under-counted

Google under-counted AI impressions from 9 to 11 November 2026. The report marks that week in `data_error_days`, shades it on the
chart and leaves it out of the comparison. To take the days out altogether, add
`--exclude 2026-11-09,2026-11-10,2026-11-11`.

## Click-through rate from AI Overviews

`ai_ctr` is the click rate on your AI impressions and `ctr` is the rate on everything, AI included. In the sample data that's 3.4%
against 6.7% in the first week. Don't read the gap as clicks that AI took from you, because the two cover different pages and
searches. The thing to watch is whether `ctr` falls in the weeks when the AI share goes up.

## Which pages get traffic from AI Overviews?

```
python3 -m toolkit.run run ai_share_movers \
  --start 2026-10-12 --end 2026-11-08
```

Google won't show you the searches but it does show you the pages, so this compares your dates with the same number of days
before and lists the pages, countries and devices where the share moved most. The change is in percentage points, so 20% to
22% is +2. Anything with fewer than 100 impressions in either period is left out, because one or two impressions would swing
it.

These dates stop before the days that Google under-counted. If yours take them in then the report tells you which days to leave
out with `--exclude`, because they'd make every share look smaller than it was.

## Which content does best in AI search?

This adds up your page groups, so you can compare guides with product pages:

```
python3 -m toolkit.run run ai_groups \
  --start 2026-11-02 --end 2026-11-29
```

| group | ai_impressions | ai_impression_share_pct | ai_clicks | ai_ctr |
|---|---|---|---|---|
| guides | 44727 | 21.49 | 1209 | 0.027 |
| shop | 12769 | 4.52 | 195 | 0.0153 |

These dates have the days in them that Google under-counted (9 to 11 November), so the real shares are a bit higher. The report says so and gives you the `--exclude` to add.

Google reports AI visibility by page and never by search. On days when all or none of a page's impressions were from AI, the toolkit can [infer a label for its searches](conversational-queries.md#do-the-signals-find-ai-searches).
Days with a mix remain unresolved.

## Did clicks change as AI visibility increased?

You need 30 pages with 100 impressions or more in both periods, so a small site won't get a result.

Search Console can't show that one caused the other, because there's no version of the same weeks without AI Overviews. What you can see is whether CTR fell more on the pages where AI's share
of impressions rose more:

```
python3 -m toolkit.run run ai_and_clicks \
  --start 2026-11-02 --end 2026-11-29
```

It puts your pages in three groups by how much their AI share changed and shows the CTR and position of each, with a test of whether the two go together. The first note says it in words, such as "CTR improved less on pages where AI share grew more", so a link doesn't have to mean a fall.

If CTR fell and the position fell too, you've found another reason already. And even a clear link isn't proof, because Google shows AI Overviews for some kinds of search more
than others.

For visits from ChatGPT and other assistants you need [your analytics or a server log](chatgpt-traffic.md).

## Are your search queries getting more conversational?

That's about the wording of your searches and not about AI answers, so it has [a guide of its own](conversational-queries.md). Never add it to the AI share.

<details markdown="1"><summary>Use sample data</summary>

The results on this page are from a made-up shop, so don't read them as a benchmark. These commands create it on your computer and give you
the same AI share:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run run ai_share \
  --start 2026-05-18 --end 2026-11-29 \
  --config demo/shop/config.json
```

Two reports need more than the shop has. `ai_and_clicks` wants 30 pages and it has 15, while `ai_signal_check` wants days where a page was only in
AI answers.

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `no AI search data in the local database` | You haven't pulled it yet, so run `basic_ai_pull.py` |
| `a period has no AI search data` | The dates are before Google's data starts or you haven't pulled them. Pick later dates or pull again |
| `Google gave no AI impressions at all` | Google can leave the figures out if you have very few, or your site may be opted out of its generative AI features. Don't call it a 0% share |
| `nothing to check:` | The signal check needs some page and query days that were all AI and some with none. Use a longer period, though a small site may never have enough |

## What this can't tell you

- Which queries showed an AI answer, because Google leaves queries out of the AI figures.
- How much is AI Overviews and how much is AI Mode, because they come as one number.
- Your position in an AI answer, because the API doesn't return one.
- Whether AI answers took your clicks. If the AI share goes up and clicks go down then all you know is that they happened
  together. Run `ctr_drivers` to see whether click rate fell at the same position, then [work through the
  causes](../skills/seo-diagnosis/SKILL.md).
- Anything from Gemini, ChatGPT or elsewhere outside Google Search.

If you've opted out of Search generative AI features, or you don't have enough AI impressions for Google to report, then the AI
figures come back empty. The pull and the reports tell you when that happens, so don't read it as a 0% share.

## Sources

Read on 27 Dec 2026.

- [Generative AI performance report for Search](https://support.google.com/webmasters/answer/16984139): what counts, the dimensions
  and how the figures are added up.
- [Generative AI data in the Search Console API](https://developers.google.com/search/blog/2026/12/search-console-api-ai-platforms):
  the 18 May 2026 start and no queries or position.
- [Search Analytics API reference](https://developers.google.com/webmaster-tools/v1/searchanalytics/query): the `scope` parameter.
- [Data anomalies in Search Console](https://support.google.com/webmasters/answer/6211453): the days Google under-counted.
