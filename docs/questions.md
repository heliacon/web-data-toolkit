# Questions and the report that answers each

Choose what you want to do. Each row has a guide and a link that opens all the reports on the subject.

<!-- agents -->
Go for a playbook if there's one that fits and only write your own SQL if nothing here does. Save yours in the `custom` folder under
`queries/`, say you've done it and check the answer against `kb/answer-contract.md`. `skills/seo-diagnosis/SKILL.md` helps you work out
what the numbers mean.

<!-- /agents -->
## Find your question

| I want to | Read | See all the reports |
|---|---|---|
| Find out why traffic went up or down | [Investigate a drop](tutorial.md) | [What changed](../queries#about=What+changed) |
| Choose which pages to work on | [Pages to work on first](pages-to-work-on.md) | [Pages](../queries#about=Pages) |
| See which searches moved | [Searches that stayed, came and went](metrics-that-disagree.md#see-what-each-group-did) | [Queries](../queries#about=Queries) |
| Check whether the right page shows for a search | [The wrong page ranks](wrong-page-ranking.md) | [Pages and searches](../queries#about=Pages+and+searches) |
| Compare click rates and rankings | [CTR by position](ctr-by-position.md) | [Click rate and position](../queries#about=Click+rate+and+position) |
| See what a Google update or your own change did | [Recovery after an update](google-update-recovery.md) or [testing a change](page-tests.md) | [Updates and your changes](../queries#about=Updates+and+your+changes) |
| Compare with last year or look ahead | [Forecasts](traffic-forecast.md) or [seasons](seasonal-calendar.md) | [Trends and seasons](../queries#about=Trends+and+seasons) |
| Look at one device, country or search type | [When only one country falls](metrics-that-disagree.md#when-only-one-country-falls) | [Devices, countries and types](../queries#about=Devices%2C+countries+and+types) |
| See your traffic from AI Overviews and AI Mode | [AI Overviews](ai-search.md) | [AI search](../queries#about=AI+search) |
| Check what Google has indexed and what the data leaves out | [Index status](index-status.md) or [hidden queries](anonymised-queries.md) | [Indexing and missing data](../queries#about=Indexing+and+missing+data) |

## Run a command

Use `ask` for a guided analysis or `run` for a single report. Put `python3 -m toolkit.run` in front of each command and your dates after it:

```
python3 -m toolkit.run ask traffic_change --start 2026-11-01 --end 2026-11-28
python3 -m toolkit.run run overview --start 2026-11-01 --end 2026-11-28
```

A path that ends in `.sql` is a query you can paste into a database tool or run with `sqlfile`.

If you can't decide, run `ask diagnose` or `ask traffic_change` first and then `ask update_impact` if you think Google had something to do with it.

## Questions by goal

### What changed

[Search these reports](../queries#about=What+changed).

| Question | Run |
|---|---|
| Is this change real? When did it start? Where exactly did we lose? | `ask diagnose` (only goes deeper where the change is real) |
| Why did clicks or impressions go up or down? What happened last month? | `ask traffic_change` (add `--compare yoy` to compare with last year) |
| What happened on one day? | `run outlier_drivers --day YYYY-MM-DD` (your dates are the days to compare it with). `run outlier_days` finds the odd days |
| Which sections of my site are contributing most to growth or to decline? | `run contribution`, or `ask diagnose` to test each section |
| Am I becoming more or less dependent on brand searches? | `run query_classes` (brand, non-brand, anonymised) |
| Is a decline in clicks primarily due to a change in impressions or click rate? | `ask traffic_change` splits it and `ask diagnose` tests it |
| Is the decline concentrated in a handful of pages or spread across the site? | `run segment_drill --segment <name>` shows how much the top pages account for |
| Are unusual days distorting my comparisons? | `run outlier_days`, or `ask traffic_change` for the change with and without them |
| Which countries drove the change? | `run countries` |
| Are we showing for fewer pages or searches? Is our footprint shrinking? | `ask visibility` |
| Which parts of my site are growing in search visibility? | `run reach` and `run contribution` |
| How are we doing right now? | `dashboard --serve` (the latest 28 days against the 28 before) |
| How are all our sites doing? | `sites --configs <folder or a,b>` ([guide](monthly-seo-report.md#see-all-your-sites-on-one-page)) |
| Compare several sites | `portfolio <report> --configs <folder or a,b>` |
| What goes in the monthly report? Can it be automatic? | `ask monthly_report --month YYYY-MM` ([guide](monthly-seo-report.md)) |
| I only want one view of the data | `run overview`, `run contribution`, `run query_classes`, `run reach`, `run weekly`, `run yoy_monthly`, `run seasonality`, `run update_windows` |

### Pages

[Search these reports](../queries#about=Pages).

| Question | Run |
|---|---|
| Which pages should we work on first? | `ask opportunities` with the latest 28 days ([guide](pages-to-work-on.md)) |
| Which pages are new, lost or shrinking? | `run page_lifecycle` |
| Which pages and queries in one section moved? | `run segment_drill --segment <name>` |
| Which pages are slowly fading? | `run fading_pages` with all your data ([guide](content-decay.md)) |
| Which previously successful pages have stopped bringing traffic? | `run fading_pages`, then `run page_lifecycle` or `queries/url/url_page_movers.sql` |
| How long do new pages take to get traffic? | `run new_pages` ([guide](new-content.md)) |
| What should we do with each page? | `ask content_audit` with a sitemap or a list of your pages ([guide](content-audit.md)) |
| How do I find pages with no organic traffic? | `ask content_audit` with a list of all your pages, because Search Console only has the ones it showed ([guide](content-audit.md)) |
| Which pages could link to this one? Which have no links? | `run internal_links` and `run orphan_pages` ([guide](internal-links.md)) |
| Did our migration keep its traffic, and when did it come back? | `ask migration` with a file of old and new addresses ([guide](site-migration.md)) |
| Where did Google go from our old addresses? | `run moved_index` after an [index check of them](site-migration.md#check-the-redirects) |
| Which pages bring sales? | `pages` with a [GA4 export joined by URL](join-page-data.md#join-ga4-sessions-and-key-events) |
| How do I measure content ROI? | `run page_value` with a file of cost and revenue ([guide](content-roi.md)) |
| How do my pages compare by template, word count or anything else I know about them? | `pages --by <column>` ([join your data](join-page-data.md)) |
| How does search performance relate to conversions, revenue or crawler activity? | Export the other data with a URL column and [join it by page](join-page-data.md) |

### Queries

[Search these reports](../queries#about=Queries).

| Question | Run |
|---|---|
| Did the searches we already had change, or did others come and go? | `run query_cohorts` ([guide](metrics-that-disagree.md#see-what-each-group-did)) |
| Which queries bring each page its clicks? | `run page_queries` |
| Which topics are growing? What kinds of query do we get? | `run topics` and `run query_types` ([guide](query-topics-and-types.md)) |
| Which topics are starting to trend? | `run rising_topics` ([guide](query-topics-and-types.md#find-topics-that-are-taking-off)) |
| Which growing topics don't have a page? | `run content_gaps` ([guide](content-gaps.md)) |
| How do I find question, comparison and long-tail searches? | `run query_type_searches` ([guide](query-topics-and-types.md#see-the-searches-behind-each-type)) |
| Are people searching in a more conversational way? | `run conversational_share`, then `run conversational_queries` to see what it matched |

### Pages and searches

[Search these reports](../queries#about=Pages+and+searches).

| Question | Run |
|---|---|
| How is one page or one search doing? | `dashboard --serve`, then click it or paste it ([guide](dashboard.md#open-one-page)) |
| Are two pages competing for the same query? | `run page_switching` ([guide](keyword-cannibalisation.md)) |
| Should I combine two pages? | `run page_switching` shows whether they take turns ([guide](keyword-cannibalisation.md)), then look at both pages |
| Why is Google ranking the wrong page? | `run wrong_page` with a list of searches and pages ([guide](wrong-page-ranking.md)) |

### Click rate and position

[Search these reports](../queries#about=Click+rate+and+position).

| Question | Run |
|---|---|
| Why are impressions up but clicks down? Why did position or CTR improve while clicks fell? | `ask explain_metrics` ([guide](metrics-that-disagree.md)) |
| Why did click rate fall: ranking or presentation? | `run ctr_drivers` |
| Did click rate fall because of a device shift or a rich-result change? | `run devices` and `run appearance` (BigQuery only and its rows overlap, so don't add them up) |
| Which pages get fewer clicks than their position should bring? What's our own CTR curve? | `run ctr_gap` and `run ctr_curve` ([guide](ctr-by-position.md)) |
| How do I find high-impression keywords with no clicks? | `run ctr_gap`. It takes the position into account, because no clicks at position 40 is normal ([guide](ctr-by-position.md)) |
| Which queries are just off page one? | `run near_page_one` ([guide](ctr-by-position.md#find-queries-just-off-page-one)) |
| How many of our searches are in the top 3 and top 10, and is it changing? | `run ranking_bands` ([guide](ranking-history.md)) |
| Which searches entered or left the top 10? | `run ranking_changes` ([guide](ranking-history.md#see-what-came-in-and-what-dropped-out)) |
| Where do the searches I care about rank? | `run query_ranking` ([guide](ranking-history.md#watch-the-searches-that-matter)) |
| How many more clicks could better rankings or click rates bring? | `run traffic_scenarios` ([guide](traffic-scenarios.md)) |

### Updates and your changes

[Search these reports](../queries#about=Updates+and+your+changes).

| Question | Run |
|---|---|
| Did a Google update hit us? What changed during the update? | `ask update_impact` (start your dates a few weeks before the update) |
| Did a change in performance coincide with an update? | `ask update_impact`, plus `run update_drivers` for a control period |
| Which pages and queries moved during an update but not before it? | `run update_drivers` (`update_impact` includes it) |
| Did we recover after a Google update? | `run update_recovery` ([guide](google-update-recovery.md)) |
| Did my title changes work, or another change to some of my pages? | `test <name>` ([set up the groups](page-tests.md)) |
| I changed every page. What happened after it? What about a release or an update? | `impact` (tests the days after each event against the days before, so it can't show the cause) |
| Which SEO changes improved conversions? | `test <name>` with a file of conversions by page and day ([guide](page-tests.md#compare-conversions-and-revenue)) |
| Which pages should I test a change on? | `test new` ([guide](page-tests.md#let-it-pick-the-pages)) |
| What happened after a site migration or redesign? | `ask migration` if addresses changed ([guide](site-migration.md)). Otherwise `event add` to save the date, then `impact` |
| Are the Google update dates right? | `events sync` checks them and `--write` saves the changes |

### Trends and seasons

[Search these reports](../queries#about=Trends+and+seasons).

| Question | Run |
|---|---|
| How are we doing against last year? Is it seasonal? | `ask yoy_health` |
| How has my search footprint changed over the last five years? | `queries/url/trends/url_footprint_trend.sql` |
| When does each topic start to rise? | `run seasonal_calendar` with two full years of data ([guide](seasonal-calendar.md)) |
| What traffic should we expect next month? | `run forecast` with all your data ([guide](traffic-forecast.md)) |
| Are the latest days unusual for this time of year? | `alerts --end <latest day> --alert-drop N` (N is how big a fall, in percent, you want to hear about) |
| Can it tell me when something falls? | `alerts --alert-drop N --also all` (N is how big a fall, in percent, you want to hear about) ([guide](search-console-alerts.md)) |

### Devices, countries and types

[Search these reports](../queries#about=Devices%2C+countries+and+types).

| Question | Run |
|---|---|
| Is mobile down on the same searches where desktop isn't? | `run same_on_devices` ([guide](metrics-that-disagree.md#when-only-one-device-falls)) |
| Why did traffic fall in one country or on mobile? | `run where_it_changed` ([guide](metrics-that-disagree.md#when-only-one-country-falls)) |
| How do phones, one country or non-brand searches do by themselves? | Any report on pages and searches with `--device`, `--country` or `--brand` ([guide](dashboard.md#look-at-one-part-of-the-site)) |
| Which search type moved? | `queries/site/site_search_type_breakdown.sql`, then the playbook again with `--search-type` |

### AI search

[Search these reports](../queries#about=AI+search).

| Question | Run |
|---|---|
| How much of my search traffic is AI Overviews and AI Mode? Is it growing? | `run ai_share` (needs the [AI pull](ai-search.md#get-the-generative-ai-data-from-the-api)) |
| Which pages, countries or devices are getting more AI impressions? | `run ai_share_movers` |
| Which kinds of query are AI searches on my site? | `run ai_signal_check` |
| Are AI Overviews reducing our clicks? | Search Console can't prove it. `run ai_and_clicks` shows whether CTR fell more where AI's share grew more ([guide](ai-search.md#did-clicks-change-as-ai-visibility-increased)) |
| Which content does best in AI search? | `run ai_groups` by page group. Not by topic, because Google never gives the searches ([guide](ai-search.md#which-content-does-best-in-ai-search)) |
| How much traffic comes from ChatGPT or Perplexity? | `run ai_visits` with a GA4 export or a server log ([guide](chatgpt-traffic.md)) |

### Indexing and missing data

[Search these reports](../queries#about=Indexing+and+missing+data).

| Question | Run |
|---|---|
| Which pages aren't indexed? | `run index_status` after `GSC-setup/basic_index_check.py` ([guide](index-status.md)) |
| Which pages dropped out of the index or came in? | `run index_changes` ([guide](index-status.md#see-what-changed-between-checks)) |
| How long does indexing take? | `run index_changes` for pages you've checked more than once ([guide](index-status.md#see-what-changed-between-checks)). `run new_pages` has the time to a first impression |
| Which indexed pages get no clicks? | `run index_changes` lists them too ([guide](index-status.md#see-what-changed-between-checks)) |
| Which pages in the sitemap have no impressions? | `run sitemap_gaps` ([guide](index-status.md#compare-your-sitemap-with-what-google-shows)) |
| Are the sitemaps working? | `GSC-setup/basic_index_check.py` prints the errors and the pages it found in each one |
| How many clicks are missing from the query reports? | `run coverage` after `GSC-setup/basic_totals.py` ([guide](anonymised-queries.md)) |
| Why doesn't Search Console match GA4? | `run analytics_compare` with a GA4 export ([guide](search-console-vs-ga4.md)) |
| Are there issues with the completeness or consistency of my data? | The cross-check in `run overview`, `record` and `check`, and `GSC-setup/basic_check.py` |

### Set up

| Question | Run |
|---|---|
| What can I see from a Search Console export, without installing anything? | The [CSV analyser](../site/tools/csv-analyser.md) on the website |
| Is the brand pattern right? | `run brand_helper` lists queries that might be your brand spelt differently |
| Which URL patterns should the segments use? | `run segment_helper` shows how your URLs group together |
| I want one of the SQL reports | `sqlfile <file in queries> [--set OLD=NEW]` (fills in your property and the BigQuery date functions. The dates are in the file, so `--set` changes them and `--start` is refused) |

`python3 -m toolkit.run playbooks` lists the playbooks and `python3 -m toolkit.run list` lists every report.

## Further reading

Some of these questions come from an article of mine, [Welcome to my free all-you-can-eat SQL
buffet](https://medium.com/@petedainty/welcome-to-my-free-all-you-can-eat-sql-buffet-for-google-search-console-4e4ee981d1d5).
