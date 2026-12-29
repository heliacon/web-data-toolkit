# How to track AI Overviews in Google Search Console

See your clicks and impressions from AI Overviews and AI Mode as a share of all your search traffic. Google gives you one figure for the two of
them and it doesn't say which searches they came from, so the wording of a search can't tell you whether it had an AI answer.

## What Search Console shows for AI Overviews and AI Mode

You get clicks, impressions and CTR by page, country and device from 18 May 2026. There's no split by query and Google doesn't separate
AI Overviews from AI Mode in the report or the API. On BigQuery you need the API pull as well, because the export doesn't have these figures.

To see whether people word their searches more like a conversation, use [a separate report](#are-your-search-queries-getting-more-conversational).

## Get the generative AI data from the API

Set up the [API pull](quick-start.md#part-2-connect-your-own-data) first because this uses the same property, credentials and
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

You get a row for each week and a line that compares the start with the end:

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

Google gives these figures by page and never by search, so nobody can tell you which questions you were shown for.

## Are AI Overviews taking your clicks?

Search Console can't prove it, because there's no version of the same weeks without AI Overviews. What you can see is whether CTR fell more on the pages where AI's share
of impressions rose more:

```
python3 -m toolkit.run run ai_and_clicks \
  --start 2026-11-02 --end 2026-11-29
```

It puts your pages in three groups by how much their AI share changed and shows the CTR and position of each, with a test of whether the two go together. It needs 30 pages with 100
impressions in both periods, so a small site won't get a result.

If CTR fell and the position fell too, you've found another reason already. And even a clear link isn't proof, because Google shows AI Overviews for some kinds of search more
than others.

For visits from ChatGPT and other assistants you need [your analytics or a server log](chatgpt-traffic.md).

## Are your search queries getting more conversational?

This looks at the wording of your searches and not at AI answers, so never add it to the AI share:

| | AI share | Conversational share |
|---|---|---|
| Where it comes from | Google's own count, through the Search Console API | The wording of your queries, matched by a pattern |
| Reports | `ai_share`, `ai_share_movers` | `conversational_share`, `conversational_queries` |
| Clicks, impressions and CTR | Yes | Yes |
| Split by query | No, because Google leaves it out | Yes |
| Split by page, country and device | Yes | Not in these reports |
| Goes back to | 18 May 2026 | The start of your data |
| Works on BigQuery | You need the API pull, because the export doesn't have it | Yes |

They're two different measures, so put them side by side and never add them together. A search like `how to wash a down jacket`
might not have had an AI answer and `down jacket` might have had one.


```
python3 -m toolkit.run run conversational_share \
  --start 2026-05-18 --end 2026-11-29
```

It looks for four signals and gives each one its own column, so you can see which one is moving:

| Signal | Matches | Example |
|---|---|---|
| `follow_up` | A reply with no topic in it, which only makes sense after something else was said | `yes please` |
| `question` | Starts with a question word such as how, what, can or is | `how to waterproof boots` |
| `first_person` | Someone talking about themselves or asking for help | `what size tent do i need` |
| `long` | 8 words or more | `best tent for a family of four in summer` |

A query can match more than one, so they don't add up to the `any` column.

Follow-ups are the most useful of the four. Nobody opens Google and types `yes please` or `show me pictures`, so if your
pages are getting impressions for them then someone's talking to AI Mode and it's using your page to answer.

I checked all four against Google's own AI figures on a site with about 5,000 pages:

| Queries | How often they were AI searches |
|---|---|
| Every query | 0.5% |
| `follow_up` | 97% |
| `first_person` | 70% |
| `question` | 2.8% |
| `long` | 2.1% |

So you can't tell much from a question. Even on the same pages, questions were hardly more likely to be AI than the other
queries. That's only one site and most of those searches were on quiet pages, so [check it on
yours](#do-the-signals-find-ai-searches).

People typed questions into Google long before it had AI answers, so a site full of guides starts high anyway and it's the
change over time that you're looking for. In the sample data it stays at about 18% while the AI share more than doubles.

The share is out of the queries that Google names. On the bulk export the report also shows how many impressions had no name. The
API doesn't return those at all, so there the size of the gap isn't known.

## Google Search Console regex for conversational queries

You don't need the toolkit for a quick look. In the Performance report add a query filter, choose **Custom (regex)** and paste in
one of these. They're the same patterns the report uses:

<details markdown="1"><summary>The four patterns</summary>

**Follow-ups**

```
^\W*(yes|yeah|yep|no|ok|okay|sure|please|thanks|thank|you|more|continue|next|go|on|ahead|show|me|give|send|see|a|an|the|some|any|of|it|this|that|them|these|those|can|could|would|i|need|want|to|and|with|in|do|like|another|other|again|explain|further|pictures?|pics?|images?|photos?|videos?|diagrams?|examples?)(\W+(yes|yeah|yep|no|ok|okay|sure|please|thanks|thank|you|more|continue|next|go|on|ahead|show|me|give|send|see|a|an|the|some|any|of|it|this|that|them|these|those|can|could|would|i|need|want|to|and|with|in|do|like|another|other|again|explain|further|pictures?|pics?|images?|photos?|videos?|diagrams?|examples?))*\W*$
```

**Questions**

```
^((who|what|when|where|which|why|how)(['’]?s)?|can|could|do|does|did|is|are|was|were|should)\s+\S
```

**First person and asking for help**

```
(^|\s)(i['’]?(m|ve)|i (am|have|need|want|can|should|do|get|use|was|had|would|could|will|lost|forgot|cannot|don['’]?t|can['’]?t)|(can|could|do|did|should|would|will|am|if|when|what|that|how) i|(tell|give|show|help) me)(\s|$)
```

**8 words or more**

```
^(\S+\s+){7,}\S
```

</details>

The filter hides queries that Google doesn't name, so compare it with a filter that matches every named query and not with the
total at the top of the chart. You can use `.*` for that.

### Check the patterns on your own queries

The patterns won't get everything right, since product names can run past 8 words and a song title can look like a question.
Read what they matched before you use the number:

```
python3 -m toolkit.run run conversational_queries \
  --start 2026-10-12 --end 2026-11-08
```

If it's wrong for your site, or your site isn't in English, put your own signals in `query_classes` in `toolkit/config.json`.
They replace all four defaults:

```
"query_classes": {
  "brand_regex": "acme",
  "conversational": {
    "question": "^(how|what|why|when|where|who|which)\\s",
    "compare": "\\b(vs|versus|or)\\b",
    "long": "^(\\S+\\s+){9,}\\S"
  }
}
```

Names can only have lower-case letters, digits and `_` and you can't use `any`, `all`, `named` or `not_named`. Changing a pattern
changes the whole history, so don't compare the new numbers with ones you've already reported.

## Do the signals find AI searches?

Google won't tell you which queries were AI searches, but sometimes you can work it out. If all of a page's impressions on a day
came from AI, then so did every query it had that day. If none of them did, none of the queries did either. This report uses those
days to score each signal:

```
python3 -m toolkit.run run ai_signal_check \
  --start 2026-05-18 --end 2026-11-29
```

| Column | What it tells you |
|---|---|
| `were_ai_pct` | How often the signal's queries were AI searches. Compare it with the `(every query)` row |
| `share_of_ai_found_pct` | How many of the AI searches the signal picked up |
| `same_pages_ai_pct` and `same_pages_other_queries_ai_pct` | The signal against the other queries on the same pages. If they're close then you're seeing which pages get AI traffic and not how people word things |

It needs the [normal API pull](quick-start.md#part-2-connect-your-own-data) in the same local database, even if you use BigQuery
for everything else.

Only some days can be labelled and they're mostly on quiet pages, so use this to choose between signals. If you want to know
how much AI traffic you get, that's what `ai_share` is for.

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
