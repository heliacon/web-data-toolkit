---
name: search-charts
description: Chart rules for Google Search Console (GSC), organic traffic and rankings data - which chart answers which question (waterfall for what drove a change, trend with Google update bands, indexed year-over-year overlay, reach), a validated colour palette for light and dark, labels, tables and the mistakes to avoid. Use when charting or plotting clicks, impressions, CTR, position or a change in them in any tool - for example a chart of why clicks fell, organic traffic over time, rankings before and after an update or a year-over-year comparison.
---

# Charts for search data

Use a line for timing, a breakdown for what contributed and a comparison with its uncertainty for a change.

## Which chart answers which question
| Question | Chart | Notes |
|---|---|---|
| What drove the change? | **Waterfall** down the page: the total before, what each segment added or took away and the total now | per day, largest loss first, with the change written next to each bar |
| How did it move over time? | **Line of clicks per day by week** with Google updates and site events shaded | per day, so a short week or a missing day doesn't look like a dip |
| Is it seasonal? | **One line for each year**, with the first full week of each set to 100 | you need three years before it tells you anything |
| How does each month compare with last year? | **Paired columns**: last year wide and grey, this year in front | the same weekdays both years, 364 days apart |
| Showing for fewer pages? | **Paired bars** of different pages and queries by segment, before and now | they don't add up across segments because the same query can be in several |
| One number matters | **Stat tile** with the figure per day and the % change | for position, say that lower is higher on the page |
| Which device, country, appearance or page group moved? | **Bars either side of zero**, largest change first | don't use a waterfall if the rows overlap, as they do for search appearance |
| Ranking or presentation? | **Bars either side of zero** for the parts of `ctr_drivers` | the parts add up to the change in CTR |
| Is the change bigger than day-to-day spread? | **Daily line with the gap filled in**, then a dot for every day in each period | the line is a 7-day average; a day that's off the scale sits at the edge with its value so it doesn't flatten everything else |
| Which pages and queries gained and lost most? | **Two dots joined by a line**, before and now, for the 10 biggest changes | use the page path so the labels fit |
| Did a page move only inside the update window? | **Scatter** of the change before the update against the change during it | anything on the vertical line only moved during the update, but that's still only timing |
| How much of search is AI, or conversational? | **Lines of weekly share** on one percentage axis that starts at zero, with weeks Google under-counted shaded | the parts are shares of the same total but the signals overlap, so don't stack them |
| What click rate does each position get? How do new pages grow? | **Line along the position or the age in weeks**, from zero | a bar behind each point for the middle half, so people see how widely the queries differ |
| When did each segment change? | **A small area chart for each segment** | they each have their own scale, so say so; don't stack lots of segments in one chart |

## Rules specific to search data
- Give clicks and position a chart each, because with two y-axes you can make them look related just by changing the scale.
- Turn the position axis upside down or say that lower is better.
- Chart clicks per day and not totals when the periods are different lengths or have days missing.
- Mark the known breaks, such as impressions and position in mid September 2025, on any line that crosses them.
- Google updates only show timing, so don't label one as the cause.
- Say what you're comparing with: the dates, the search type and whether it's the period before or last year.
- Put a table behind every chart so people can get at the numbers.

## Titles and chart data
Use the question as the title, such as "Which page segments drove the change?". If a chart covers different dates from the rest, start
the title with that.

Show a change in CTR in percentage points. If you've only got one or two rows then a table's easier to read.

The labels tend to run into each other on a phone or when there are a lot of rows, so have a look at the finished chart before you
send it to anyone.

## If you're making the charts

`render` saves `chart.csv` and a Vega-Lite spec called `chart.vl.json` next to the most common charts, so you can draw them again
somewhere else.

### Colours

In every chart black is now, grey is before and yellow is what you lost. The changes have a + or - on them as well, so you can
still read them on a black and white printout.

| What | On white | On dark |
|---|---|---|
| Now and anything that went up | `#141413` | `#f0efec` |
| Before and totals | `#6f6d67`, `#8f8d86` or `#d6d5d0` for a wide bar | `#a3a19a`, `#8f8d86` or `#4a4945` |
| Anything that went down | `#ffd21f` with a `#141413` outline | `#ffd21f` |
| Grid lines | `#e4e3de` | `#30302e` |

Yellow on white only has a contrast of 1.45 to 1, so it needs that outline. Black and yellow are easy to tell apart with any kind of
colour blindness (the closest they get is a ΔE of 67 on white and 11 on dark, where 8 is the usual minimum). Keep the words in
black or grey and never yellow on white.

The hex codes are in `toolkit/colours.py`, so change them there if you want your own.

### A dashboard: the worked example

`python3 -m toolkit.run dashboard --serve` puts all of this on one page and `toolkit/dashboard.py` and `toolkit/charts.py` are the code. If you're building one
somewhere else, this is the order it goes in:

| Row | Panel | What it shows |
|---|---|---|
| 1 | Clicks, impressions, CTR and average position | the figure, the change, whether that's beyond normal variation and a small line. Click one to change the main chart |
| 2 | The main chart and the top queries | the 7-day average now and before with the gap filled in, thin lines for each day and Google updates along the top |
| 3 | What drove the change, then ranking or presentation | the segments and the parts of the CTR change, with bars either side of zero |
| 4 | Pages and queries that gained and lost most | five of each, with a minimum number of impressions so tiny pages don't fill the list |
| 5 | Top pages, countries, devices and brand | tables. A split with only one row is left out |
