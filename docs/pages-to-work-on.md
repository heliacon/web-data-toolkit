# How to find SEO quick wins in Google Search Console

Rank your pages by the extra clicks each one could bring, worked out from your own site. Use the latest 28 days and check sales or
leads before you decide which page to change.

## Get the list

It reads further back by itself where it needs to, up to 16 months:

```
python3 -m toolkit.run ask opportunities \
  --start 2026-11-02 --end 2026-11-29
```

The clicks are estimates and [you can't add them up](#dont-add-the-numbers-up). Each figure is an estimate for a month. You get a line for each of the first five pages:

| Page | More clicks a month | Why |
|---|---|---|
| https://www.example.com/guides/camp-coffee/ | 2,441 | It gets fewer clicks than its position should bring. |
| https://www.example.com/guides/best-tents-2025/ | 1,854 | It has been losing clicks for months. |
| https://www.example.com/guides/knots/ | 1,835 | It has been losing clicks for months. |
| https://www.example.com/shop/camping-chairs/ | 316 | It has been losing clicks for months. It takes turns with another of your pages. |
| https://www.example.com/shop/hiking-sock/ | 269 | It's just off page one. |

Below that are up to ten pages, each with its queries, the figures behind the estimate, the reports they came
from and what to check next.

## What it looks for

| What it says | What it means | Where the estimate comes from |
|---|---|---|
| Fewer clicks than its position should bring | Your other queries at that position get more clicks | Your own click rate for the position ([`ctr_gap`](ctr-by-position.md#find-pages-with-a-low-ctr-for-their-position)) |
| Just off page one | Its average position is past 10 and up to 20 | Your own click rate around position 8 ([`near_page_one`](ctr-by-position.md#find-queries-just-off-page-one)) |
| Losing clicks | It's well down on its best 12 weeks and on last year | Going all the way back to that best ([`fading_pages`](content-decay.md)) |
| Down from its best | The same, but your data has no last year to compare with | None, because it may only be the season |
| Takes turns with another page | Google keeps changing which of two pages it shows | None, because nobody can say what a swap costs ([`page_switching`](keyword-cannibalisation.md)) |

Seasonal pages aren't in the list if they're about where they were last year. Pages that Google hardly shows any more are named
separately, because they've usually been redirected and there's nothing left to improve.

If you've run the [index check](index-status.md), any page with an index problem says so and that's the first thing to look at.
A page that vanished because of one stays in the list, because it could be a noindex tag that somebody left on by mistake. Pages
you checked that have a problem but aren't in the list are counted at the end.

## Where a number comes from

You can check any estimate by hand from the report behind it. For the first page in the sample `ctr_gap` has these figures:

| | |
|---|---|
| Impressions in 28 days | 17,690 |
| The site's own click rate at position 2 | 15.948% |
| Clicks that would bring | 2,821 |
| Clicks it got | 574 |
| Missing in 28 days | 2,247 |
| The same for a month, which is 365 ÷ 12 days | 2,441 |

## How many days it needs

An estimate for a month needs page data on at least 7 days and on at least half of the days you asked for. With less, the list isn't made
and it says `Page data for 1 of 29 days. Monthly opportunities withheld.` A single Sunday can't tell you what a month is worth.
Index problems are still counted.

The estimates also need a position for at least half of the impressions. Without one nobody can say what click rate to expect. When part of your
data has no position then the estimate uses the days that have one, and a CHECK note says how many that is.

A page that's losing clicks is measured over 12 weeks, so that estimate has [its own rule](content-decay.md). It's still listed when you ask for only a few days and all of them have data. In `findings.json` each estimate has its
`coverage`, which is the days with page data and the days they're out of.

## Don't add the numbers up

A page that slipped from position 5 to 12 is losing clicks and it's also just off page one, but those are the same clicks. So
each page is ordered by its largest estimate and the others are only shown next to it. Two pages can be after the same clicks
too, so a total for the whole list would be too high.

The estimates assume you fix that one thing and people keep searching as much as they do now. They're good for choosing which
page to open first but I wouldn't put them in a forecast.

## Look before you change anything

Each page comes with a next check, because the list knows what happened but it can't see why. The coffee guide in the sample
gets a fifth of the clicks it should. That could be a poor title or an AI Overview sitting above it and you'll only know which
by searching for it.

Once you've made a change, note the date and leave some similar pages alone so you can [test whether it worked](page-tests.md).

<details markdown="1"><summary>Use sample data</summary>

Create the sample dataset, which is a made-up site, and reproduce this result:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run ask opportunities \
  --start 2026-11-02 --end 2026-11-29 \
  --config demo/shop/growth.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `No page stands out in these reports.` | Nothing was far enough from normal to list. Small sites often get this, so try 3 months in place of 28 days |
| `Monthly opportunities` | [Too few days](#how-many-days-it-needs) have page data. Pull the missing days, or use dates that have them |
| `around position` | You have too few queries at positions 7 to 9 to know your own click rate there. Use a longer period |
| `four-week blocks have data on half of their days` | You need about 6 months of data before it can tell that a page is fading. The rest of the list still works |
| `wasn't checked` | Run `basic_index_check.py` if you want index problems in the list |

## What this can't tell you

It doesn't know what a page earns, but you can [join your sales or leads](join-page-data.md) by address. It only sees searches you already show up for and queries that Google names. Discover and Google News have no queries or
positions, so there it can only find pages that have been losing clicks.
