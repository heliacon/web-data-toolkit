# SEO calculators

They run in your browser and send nothing.

<div class="tool-list" markdown="1">

- [CTR by position](#ctr-by-position)
- [Traffic scenario](#traffic-scenario)
- [Brand share](#brand-share)
- [Regex for Search Console](#regex-for-search-console)
- [Group your searches](#group-your-searches)
- [Compare two periods](#compare-two-periods)

</div>

## CTR by position

What your own searches get at each position, and what that would bring for a number of impressions. It needs `Queries.csv` or the whole ZIP.

<div data-tool="curve"></div>

## Traffic scenario

Enter a low and high CTR from your own data. Impressions stay fixed.

<div data-tool="scenario"></div>

## Brand share

How many of your clicks and impressions come from searches with your brand in them. It needs `Queries.csv` or the whole ZIP.

<div data-tool="brand"></div>

## Regex for Search Console

Turns a list of words into a pattern for the query filter. With **Whole words only** on, a word has to stand by itself, in any language: `tent` finds `big tent` and
not `content` or `élétent`. Adding a word never takes a match away.

<div data-tool="regex"></div>

## Group your searches

Puts searches that share a word together. Choose `Queries.csv` or the whole ZIP, or type the searches in.

<div data-tool="group"></div>

## Compare two periods

Check whether the change is larger than the usual differences between days. Periods are whole weeks. It compares the latest days with the ones before and swaps whole days between the periods
thousands of times, which is [the same test the toolkit uses](../../skills/search-stats/SKILL.md). It needs `Chart.csv`, `Dates.csv` or the whole ZIP.

<div data-tool="significance"></div>

## Where to go next

To run these calculations with a browser agent, see [WebMCP setup and prompts](../../docs/webmcp.md).

To work through a real drop, use the [tutorial](../../docs/tutorial.md).
