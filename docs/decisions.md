# Decisions

The architectural decisions behind v1.2, written on 17 December 2026 after the work. D13 to D17 came with v1.3 and D18 to D23 with v1.4. Each
says what was decided, why and what it costs.

| ID | Decision | Why | Cost |
|---|---|---|---|
| D1 | Playbooks hold the analysis: a fixed sequence of reports and fixed logic that write numbered findings and limits. Agents route questions and quote findings | The same question gets the same analysis whichever agent asks. Agents were the main source of wrong conclusions | New questions need a new playbook or report, not a prompt |
| D2 | The toolkit uses only the Python standard library | It runs anywhere Python 3.10 runs, with no install, for people, agents and local models | Charts are hand-written SVG; no plotting library |
| D3 | Each report is written once and translated for SQLite or BigQuery by `toolkit/dialect.py` | One source of truth for every metric on both engines | Only constructs both engines support, or a dialect helper |
| D4 | The day is the unit of every test. Weekdays are matched, whole days are swapped between the periods to test CTR and position (since v1.3.1), segments are Holm-adjusted, the change point works on ranks | Search data breaks textbook assumptions: impressions are not independent and weekdays differ | Tests need at least 7 days a period. See the search-stats skill |
| D5 | BigQuery runs through the `bq` command line as the user, with a dry run, `cost_limit_gb` and `--maximum_bytes_billed` | The user's own sign-in and a hard cost stop; no service account needed to analyse | `bq` must be installed and signed in |
| D6 | Search appearance is read from each row's `is_*` columns, not from a list | Google adds and retires appearance types; a list would drift | Not yet run on a real export (ROADMAP Next) |
| D7 | The MCP server wraps the command line in read-only tools | One code path for agents, MCP clients and people; the same checks and refusals | A subprocess per call |
| D8 | `pack` writes a file and the user decides where it goes. `--redact-queries` labels query cells, keeps page URLs and leaves the SQL out | Agents must not upload data. Queries can be personal; page URLs are the site's own | A page URL that is exactly a query's text is labelled in free-text findings |
| D9 | The demo data is the test fixture (`toolkit/demo.py`) | The tutorial's numbers are the tests' numbers, so docs cannot drift | The demo config stores an absolute path: moving the folder needs `python3 -m toolkit.demo` again |
| D10 | Docs live in the repository, not a wiki | They change with the code; `tests/test_docs.py` checks the quoted output | None found |
| D11 | Known breaks are listed per comparison: ranged breaks by overlap, step changes when they fall between the windows compared | A step between two windows a year apart makes that comparison invalid | Breaks need correct dates in the config |
| D12 | The dashboard runs its own fixed set of reports and is served on 127.0.0.1 only, rebuilt when opened (at most hourly on BigQuery). It answers only requests addressed to 127.0.0.1 or localhost, and refreshes only through a same-origin POST, at most every 5 minutes on BigQuery | Every panel has data whatever a playbook would decide; a local page needs no hosting and sends nothing anywhere; the age limit stops an open tab running up a BigQuery bill; the Host and origin checks stop another website reading the data (DNS rebinding) or forcing billed rebuilds | A rebuild per view on SQLite; BigQuery numbers can be up to an hour old |
| D13 | Google's AI figures, the full totals, the sitemaps and the index status each have their own script and table in the local database. Reports on them only run there | The bulk export doesn't have them. Mixing them into the main tables would double count | BigQuery users need a local database for these reports |
| D14 | The unit of a page test is the page. The p-value comes from shuffling pages between the groups and the interval from resampling them | Impressions on one page rise and fall together, so counting each one would make the test far too sure | It needs 10 pages in each group for a p-value |
| D15 | Any other data joins on `url_key`, a cleaned page address. An unclear match is refused | Tools write the same address in different ways and a wrong match looks like a finding | Tracking parameters stay in the key, so those rows don't match |
| D16 | Judgements such as a low CTR or a fading page come from the site's own data, allow for chance and state their limits. The forecast is chosen and given its range by testing it on the site's own past | Published averages describe other sites | Small or new sites get fewer answers |
| D17 | Queries are sorted into types and topics by words and patterns, not a model | The same query always gets the same type and it needs no install | It can't tell what a query means and the default patterns are English |
| D18 | Playbooks save each finding's figures by name in `findings.json`. The summary, website, dashboard and MCP server read those and never take a number out of a sentence | A reworded sentence can't change or lose a figure | Every new finding needs a name and figures |
| D19 | Fetching, calculating and drawing are separate modules and a test stops the last two from fetching | Each part can be read and tested by itself | More files |
| D20 | `ask opportunities` orders pages by one estimate in clicks a month and has no score. Estimates that could be for the same clicks are never added up | A score can't be checked and a total would count clicks twice | Findings with no estimate, such as pages that swap, come last |
| D21 | A change in an average is split search by search, on the same device and in the same country and weighted by the impressions a day that both periods share, 2xy / (x + y), into each search's own change, a shift between devices or countries and the change in its impressions. The parts add up to the whole change exactly and a search that didn't change has no part in it | Splitting by share of impressions blames searches that nothing happened to whenever new ones arrive. Comparing a search over all countries blames its click rate when it's only shown somewhere else. With the plain average of both periods, one leftover impression could carry half of a lost search | The parts are arithmetic and aren't tested one by one |
| D22 | A position belongs to the nearest place, a search has to move half a place to enter or leave the top 3 or 10, and one with no impressions is never counted as a fall | An average sits on the line all the time, and no impressions can mean that nobody searched | A search that Google stops showing is only in a note, so it has to be read there |
| D23 | A traffic scenario is a range from the lower and upper quarter of the site's own queries, moved towards what the query itself does now, with impressions held still. It gives no figure where the site has no click rate nearby, and there is no total over the scenarios | One figure looks like a promise, and a query can be in two scenarios | The range covers how queries differ and not whether the move will happen |

## Known debt

| Debt | Repayment |
|---|---|
| `appearance` has not run on a real BigQuery export | ROADMAP Next |
| The demo config holds an absolute database path | D9 above |
| The v1.3 reports have not run on a real BigQuery export | ROADMAP Next |
| `opportunities`, `near_page_one`, `page_queries`, `explain_metrics` and its three reports and the three ranking reports and `traffic_scenarios` have not run on a real BigQuery export | ROADMAP Next |
| The GA4 join has not been tried with a real export file | ROADMAP Next |
