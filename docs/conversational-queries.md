# Are your search queries getting more conversational?

Track how many of your searches are worded like a question or a reply, and see how often each kind was an AI search on your site.

## See how the share changes

This looks at the wording of your searches and not at AI answers, so never add it to the [AI share](ai-search.md):

| | AI share | Conversational share |
|---|---|---|
| Where it comes from | Google's own count, through the Search Console API | The wording of your queries, matched by a pattern |
| Reports | `ai_share`, `ai_share_movers` | `conversational_share`, `conversational_queries` |
| Clicks, impressions and CTR | Yes | Yes |
| Split by query | No, because Google leaves it out | Yes |
| Split by page, country and device | Yes | Not in these reports |
| Goes back to | 18 May 2026 | The start of your data |
| Works on BigQuery | You need the API pull, because the export doesn't have it | Yes |

A search like `how to wash a down jacket` might not have had an AI answer and `down jacket` might have had one.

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

Google reports AI visibility by page and not by search. On a day when all of a page's impressions came from AI, or none of them did, the toolkit can infer a label for the searches the page had
that day. Days with a mix stay unresolved. This report uses the days with a label to score each signal:

```
python3 -m toolkit.run run ai_signal_check \
  --start 2026-05-18 --end 2026-11-29
```

| Column | What it tells you |
|---|---|
| `were_ai_pct` | How often the signal's queries were AI searches. Compare it with the `(every query)` row |
| `share_of_ai_found_pct` | How many of the AI searches the signal picked up |
| `same_pages_ai_pct` and `same_pages_other_queries_ai_pct` | The signal against the other queries on the same pages. If they're close then you're seeing which pages get AI traffic and not how people word things |

It needs the [normal API pull](quick-start.md#connect-with-the-api) in the same local database, even if you use BigQuery
for everything else.

Only some days can be labelled and they're mostly on quiet pages, so use this to choose between signals. If you want to know
how much AI traffic you get, that's what `ai_share` is for.

## What this can't tell you

It can't tell you which searches had an AI answer. The wording is a hint, the check above only covers some days and Google doesn't name every search. For
the traffic Google itself counts as AI, use [`ai_share`](ai-search.md#how-much-traffic-comes-from-ai-overviews-and-ai-mode).
