# WebMCP setup and 15 example prompts

WebMCP lets a compatible browser agent run Web Data Toolkit actions in the active tab.
The examples use sample data. You need a browser agent that can see the calculator tab’s WebMCP tools. Opening a separate chat and pasting the page URL does not give that chat access to the tab.

**Check access first.** With the calculator tab selected, ask your agent to list the tools it can see on this page. Look for `wdt_traffic_scenario` and `search_web_data_toolkit`. If only search appears, check which tab the agent is using. If neither appears, check the setup below before trying the examples.

## Enable WebMCP in Chrome

1. Update desktop Chrome. If WebMCP is already available, skip to step 3.
2. For Chrome's experimental preview, paste `chrome://flags/#enable-webmcp-testing` into the address bar. Set the highlighted WebMCP flag to **Enabled** and relaunch Chrome. If the option is missing, check [Chrome's WebMCP instructions](https://developer.chrome.com/docs/ai/webmcp). To undo the change, select **Default** and relaunch.
3. Open [Calculators](../site/tools/calculators.md) in another tab. [CSV analyser](../site/tools/csv-analyser.md) and [Tools for files](../site/tools/file-tools.md) also offer all 15 actions. This guide and other documentation pages offer site search only.
4. Copy the first prompt below. Switch to the calculator tab and open a browser agent that supports WebMCP for that tab. Paste the prompt into the agent. Check its tool history for `wdt_traffic_scenario`.

Enabling the browser feature doesn't install an agent. If you want an agent to run reports against a connected property, see [the Python MCP server](agents.md#3-mcp-server).

**Before using client data**, check what your agent sends to its provider. The actions calculate locally using the inputs the agent supplies. They cannot read a file you opened in the page, inspect a form or sign in to Google. The agent sees your prompt and the returned results. Use the manual tools for files you want to keep out of the chat.

## Estimate traffic and CTR

### 1. Estimate clicks at two CTRs

```
Use wdt_traffic_scenario. I have 10,000 impressions and 150 clicks.
Keep impressions fixed. At 2% and 4% CTR, how many clicks would
I get, and how many more is that than today?
```

Expect **200 to 400 clicks**, a gain of 50 to 250. The percentage inputs are 2 and 4.

### 2. Estimate CTR at a position

```
Use wdt_ctr_by_position. Three queries rank at position 5.
Each has 100 impressions. "Acme boots" got 20 clicks,
"red boots" got 10 and "blue boots" got 0.
Use only rows, targetImpressions (1000) and targetPosition (5).
Include all three queries. How many clicks should I expect?
```

Expect 100 clicks at 10% CTR. If no eligible query is near the target position, the tool withholds the estimate.

### 3. Measure brand share

```
Use wdt_brand_share with Acme as the brand. "Acme boots" has
20 clicks and "red boots" has 10. Each has 100 impressions.
What share of clicks and impressions came from brand searches?
```

Expect 66.7% of clicks and 50% of impressions. Brand spellings are literal, case-insensitive matches within the supplied searches.

## Work with searches and pages

### 4. Build a Search Console regex

```
Use wdt_query_regex with these literal inputs. Do not escape terms.
terms = ["boots", "C++"]
wholeWords = true
examples = ["Boots", "bootstraps", "C++"]
List the three match results, then show the decoded pattern
exactly as it would be pasted into Search Console.
```

The first and third examples should match. For this example, the pattern is `(^|\W)(boots|c\+\+)(\W|$)`. If your agent doubles the backslashes, copy the pattern from the [regex tool](../site/tools/calculators.md#regex-for-search-console). Check multilingual examples again if you add non-ASCII terms, which change how the builder detects word boundaries.

### 5. Group searches

```
Use wdt_group_queries on "red boots", "blue boots",
"boots for rain" and "green hat". Show each group and its size.
```

Three searches share “boots”. The fourth has no shared word. A word needs to occur in at least three searches.

### 6. Find competing pages

```
Use wdt_competing_pages. For "boots", https://example.org/a
got 60 impressions and 6 clicks. https://example.org/b got
40 impressions and 2 clicks. What percentage of impressions
did each page get?
```

Expect a 60% and 40% split. This identifies pages to investigate. It cannot establish whether the overlap hurt traffic.

## Investigate a traffic change

Prompts 7, 10, 11 and 12 use `simulation` to create sample days in the browser. The result marks them as synthetic. For real analysis, supply daily rows instead. Never use a simulation to fill gaps in an export.

### 7. Compare two periods

```
Use wdt_compare_periods with days set to 28 and simulation
starting 2026-01-01. Use 100 impressions per day, beforeClicks
10 and afterClicks 20. Compare daily clicks and impressions.
Label the result as simulated. Give the change in clicks per day
and the percentage change. Do not list individual rows.
```

Expect a rise from 10 to 20 clicks per day with unchanged impressions. Each period must contain 7 to 364 consecutive days in whole weeks.

### 8. Check Google update dates

```
Use wdt_update_overlap for 27 to 28 March 2026 inclusive.
Which Google updates in the toolkit calendar overlapped?
```

The bundled calendar lists a core update starting 27 March. Timing alone cannot explain a traffic change. The calendar is a snapshot and some end dates are unknown.

### 9. Measure traffic after a migration

```
Use wdt_migration. Map https://example.org/a to https://example.org/b.
Before the move, /a had 100 clicks and 200 impressions in 10 days.
Afterwards, /b had 80 clicks and 200 impressions in 10 days.
What percentage of daily clicks did the new URL retain?
```

Expect 80% retention, from 10 to 8 clicks per day. This compares page totals against the supplied map. It does not visit the URLs or verify redirects.

### 10. Identify content decay

```
Use wdt_content_decay with simulation only. Start on 2024-01-01
for https://example.org/a with beforeClicks 100 and afterClicks 20.
Label this as a simulation. Give the average daily clicks in each
84-day window and the percentage change between them. Can we
rule out seasonality? Compare averages only, without inferring
a trend within either window.
```

Expect an 80% fall. There is too little history to rule out seasonality. Supply at least 168 consecutive dates per page with the same dates for every page.

### 11. Check for seasonality

```
Use wdt_seasonality with simulation only. Set firstYear to 2024,
peakMonth to 6, baseClicks to 10 and peakClicks to 200.
Label the data as simulated. Give the peak month for each year.
Say whether the peak repeats. Leave out numerical levels and
statistical claims. No significance test was run.
```

Expect a recurring June peak. Use at least two complete years ending on a month's last day. Flat or all-zero years give an indeterminate result.

### 12. Run a combined diagnosis

```
Use wdt_traffic_diagnosis once with simulation. Omit daily.
Include all five inputs.
1. days: 28
2. scenario: lowCtrPct 10 and highCtrPct 25
3. simulation: start 2026-01-01, beforeClicks 10, afterClicks 20,
   impressions 100 per day. Do not list individual days.
4. brands: Acme
5. queries: "Acme boots", "red boots" and "blue boots" with
   100 impressions each and 20, 10 and 0 clicks respectively.
Answer in four short lines.
1. Simulated daily clicks before and after, with the difference.
2. Full date range across both windows and any update overlaps.
3. Group and brand click share for these three queries.
4. Later window baseline (scenario.clicks) and both scenario totals.
```

Expect 10 more clicks per day across two 28-day windows. No listed update overlaps 1 January to 25 February 2026. The later window has 560 clicks on 2,800 impressions. The scenarios give 280 and 700 clicks. The brand share of 66.7% covers only the three named queries.

## Check an export, get SQL or find a tool

### 13. Validate a CSV

```
Use wdt_validate_export with lines only. Pass each line below as
one string in the lines array, including the header. Omit csv.
Report the parsed and skipped counts and the reason for rejection.
If the tool returns an error, stop and quote the error.

Query,Clicks,Impressions
boots,10,100
hats,15,10
```

Expect one usable row and one rejected row. The hats row has more clicks than impressions. For short CSV samples, use 2–500 lines of up to 2,000 characters each. For tabs, quoted line breaks or larger tables, use the `csv` field with the original text. The total limit is one million characters. A tool error means validation did not finish.

### 14. Generate SQL

```
Use wdt_generate_sql twice. Do not write your own SQL.
First call the tool with only the question
"top queries by clicks". Wait for the results.
Then call it again without the question. Use report site_top_queries,
engine sqlite, property sc-domain:example.org, start 2026-01-01
and end 2026-01-28. Do not run the query.
In your reply, paste the complete returned SQL in a code block.
Below it, list the values of @property, @start and @end.
If either call fails, stop and report the error.
```

Expect a query with `@property`, `@start` and `@end` plus separate values to bind. For BigQuery, provide the project and dataset. Comparisons also need an earlier date range. The action prepares SQL without connecting to your database.

### 15. Find the right tool

```
Use search_web_data_toolkit to search for "regex tool".
Give me the direct link to the relevant calculator.
```

The first result should open [Regex for Search Console](../site/tools/calculators.md#regex-for-search-console).

## Troubleshoot WebMCP in Chrome

- **Only search appears.** Switch the agent to the [calculator tab](../site/tools/calculators.md). Reload it and refresh the agent's tool list.
- **The agent gives an answer without a tool call.** Check whether it supports WebMCP in the current tab. An accurate answer alone does not confirm a call.
- **The agent runs out of space listing dates.** Ask it to use the simulation input for the sample. For larger examples, use **Try it with an example** on [Tools for files](../site/tools/file-tools.md).
- **The agent says the tool is unavailable.** Check that the agent is connected to this browser and has access to the selected tab. A browser extension or an MCP server connection alone does not confirm access. Check for an actual call in the tool history. For example, the SQL prompt should produce two calls.
- **Search fails on a local preview.** The production page only allows requests to the public search index. Use a preview server configured to allow the exact local search index URL. Keep the production policy in place for deployment.
- **A date range is rejected.** Check for missing or repeated dates. Keep observed zeros. Leave missing observations unknown and choose a complete window.

To check registration without an agent, open Chrome DevTools on the calculator tab and run `(await document.modelContext.getTools()).map(tool => tool.name)` in the Console. Look for 14 names starting with `wdt_` and one called `search_web_data_toolkit`. If the method is unavailable, check [Chrome's API guide](https://developer.chrome.com/docs/ai/webmcp/imperative-api).
