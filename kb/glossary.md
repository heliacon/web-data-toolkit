# Glossary

| Term | What it means here |
|---|---|
| **Per day** | A total divided by the number of days that have data in that table. Periods are always compared this way. |
| **Previous period** | The same number of days just before the current period. |
| **YoY (year over year)** | The same dates 364 days earlier, so both periods have the same weekdays. `--compare yoy` does this. |
| **Search type** | WEB, IMAGE, VIDEO, NEWS, DISCOVER or GOOGLE_NEWS. Each figure uses one, which is WEB unless you change it. |
| **Site table / URL table** | The site table counts by property and the URL table counts by page. Page impressions added up can come to more than the property total. |
| **Cross-check** | A comparison of clicks per day in the two tables. If they're more than 1% apart, look at the data before you report anything. |
| **Average position** | `1 + SUM(sum_position) / SUM(impressions)`, over the impressions with a known position. A lower number is higher on the page. |
| **Anonymised queries** | Queries that no more than a few dozen people searched for over two to three months. Google hides the text to protect them but the clicks still count in the chart total. BigQuery has them as rows with no text and the API leaves them out. |
| **Query class** | Brand, non-brand or anonymised. Brand is anything that matches the brand pattern in your config, in upper or lower case. |
| **Segment** | A group of pages that match a URL pattern in your config. If a page matches several, the first one wins. The defaults go by URL depth, so `/a` is `depth1` and `/a/b` is `depth2`. Swap them for your own page types. |
| **Contribution / share of the change** | How much of the total change per day came from one segment, as a percentage. |
| **From impressions / from click rate** | The change in clicks split in two: what you'd get from the new impressions at the old click rate, and the rest. `overview` splits the site total while `contribution` splits each segment and adds them up, so the two can differ. |
| **New, lost and kept searches** | A kept search had impressions in both periods. New and lost ones only had them in one, so they move an average without anything happening to the searches you kept. |
| **Same place** | A search whose average position moved by less than half a place between the two periods. |
| **AI share** | Clicks or impressions from AI Overviews and AI Mode divided by all clicks or impressions. It's Google's own count and the total includes it. |
| **Conversational share** | Impressions or clicks on queries worded like a conversation, divided by those on all the queries Google names. It says nothing about whether there was an AI answer. |
| **Reach** | How many different pages and queries got impressions. It can shrink while impressions stay flat. Anonymised queries can't be counted. |
| **Outlier day** | A day with clicks more than 4 scaled median absolute deviations from the median. |
| **Sensitivity** | The same comparison with the outlier days left out, shown next to the original. |
| **Update window** | The rollout dates of a Google update, from your config, compared with the same number of days before it. It only tells you about timing. |
| **Seasonality index** | The same weeks in each year with the first full week set to 100. You need three full years. |
| **Known period** | A past period with its totals saved. `check` runs it again and tells you if anything changed. |
| **Follow-up query** | A query with no topic in it, such as `yes please` or `show me pictures`. It reads like a reply in a chat, but it can also be a brand or an ordinary search such as `photos`, so it doesn't prove that AI was used. |
| **CTR curve** | The click rate your own site gets at each position, without brand queries. |
| **Extra clicks a month** | What a page or query would gain if one thing were put right and people searched as much as they do now. It uses your own click rates or the page's own past. Estimates for one page can be for the same clicks, so they're never added up. |
| **Just off page one** | A query with an average position past 10 and up to 20. |
| **Fading page** | A page that's down 30% or more from its best 12 weeks and hasn't come back. It's seasonal if it was just as low at this time last year. |
| **Position band** | Searches grouped by average position to the nearest place: 1, 2 to 3, 4 to 10, 11 to 20, 21 to 50 and 51 or more. |
| **Traffic scenario** | What your impressions would bring at another position or click rate, as a low and a high figure from your own queries. |
| **Orphan page** | A page that no other page of the site links to, as far as a crawl could see. |
| **Content gap** | A growing topic where you're past page one and none of your pages has most of the impressions. It only covers searches you already appeared for. |
| **No data, no traffic** | A page with no data is in your list and has no row in the search data. Google may still have shown it for searches it doesn't name. A page with no traffic has impressions and no clicks. |
| **Kept** | For a migration, the clicks a day of the old and new address together as a share of what they were before. |
| **Regained** | After a Google update, how much of the clicks lost at the lowest week has come back. |
| **Return** | For a page, its revenue (times the margin, if you gave one) minus its cost. |
| **Volatility** | How many places the average position of a search moves from one week to the next. |
| **Swapping** | Two pages taking turns to show for the same query. |
| **Control** | The pages you didn't change in a test. What happened to them is what would probably have happened to the others. |
| **url_key** | A page address without the parts that differ between tools, used to join other data to Search Console. |
| **Known break** | A date when a measure stops being comparable with what came before, such as impressions and position in mid September 2025. The industry reported that one and Google hasn't confirmed it. |
| **Playbook** | Several reports that run in a fixed order to answer one kind of question. |
