# SEO A/B testing with Search Console data

Compare the pages you changed with similar pages you left alone, before and after the change. Check that both groups were moving the same way
beforehand, because otherwise the gap may have nothing to do with what you did.

You test groups of pages because Google only sees one version of each page, so you can't split the visitors to one URL like you would in a
normal A/B test.

## Let it pick the pages

Choose the pages yourself and you'll probably choose the ones you care about, which were going to move differently anyway. So the toolkit pairs pages with similar recent
clicks and randomly selects one page in each pair to change. There are four steps:

**1. Look at a selection.** `--group` is one of the page groups in your config and `--start` is the day the change will go live. That has to be after your last day
of data, because the pages have to be picked before they're changed:

```
python3 -m toolkit.run test new --kind titles \
  --start 2026-12-07 --group shop
```

You get the pages to change, the ones to leave alone, the first day you can read the result and a rough idea of how much these pages move by themselves. Nothing is
saved yet.

**2. Save it.** Run the same command with `--write`, which puts the test in your config:

```
python3 -m toolkit.run test new --kind titles \
  --start 2026-12-07 --group shop --write
```

If you've pulled new data since the first run then it can pick other pages, so use the list from this run. It's in `result.csv` in the folder it names.

**3. Change the pages in the group `changed`,** all on the start date. Leave the ones in `unchanged` alone until the test is over.

**4. Read the result.** The name is the kind and the start date, unless you gave it one with `--label`:

```
python3 -m toolkit.run test titles-2026-12-07
```

It needs a full week of new data before it says anything. This test takes 4 weeks, so you get a verdict from 4 January 2027, once you've pulled the data up to 3 January.

| Kind | Look at this first | Wait at least |
|---|---|---|
| `titles` | CTR | 4 weeks |
| `links` | Position | 8 weeks |
| `refresh` | Clicks | 8 weeks |
| `schema` | CTR | 4 weeks |
| `templates` | Clicks | 6 weeks |

The weeks are a rule of thumb, because Google has to read the pages again first. `--pairs 20` makes the test smaller. The kind of search is saved too, so a test you
pick with `--search-type IMAGE` is read on Image Search. Without `--group` it picks from the whole site. For a list of your own, make it a page group in `segments`
or [set up the test yourself](#set-up-your-own).

### What a result looks like

This is a test on 13 pairs of shop pages in the sample data, where nobody changed a title. So it should find nothing:

| What to look at | In this result |
|---|---|
| Status | `ready`, with 28 days in each period |
| Pairs | 13, and every pair is complete. If Google didn't show one page of a pair, a note says how many |
| Main metric | CTR. The others are exploratory |
| First day with a verdict | 30 November 2026, because the test started on 2 November |

| Metric | `against_control` | `interval_95` | `p` | `beyond_chance` |
|---|---|---|---|---|
| CTR (main metric) | +2.3% | -4.6..6.5 | 0.3656 | False |
| Clicks (exploratory) | +1.0% | -14.6..7.5 | 0.7742 | False |

The changed pages did 2.3% better and that's well inside what chance gives with 13 pairs. For the other columns see [Read the result](#read-the-result).

## Close a test

A test keeps its pages until it has an end, so no other test can use them. This gives them back:

```
python3 -m toolkit.run test close titles \
  --end 2026-11-29
```

That's the last day that counts. Nothing closes by itself, because you may want to keep watching after the planned weeks. `new` and `close` can't be names of tests.
If you have one from before v1.4.8, read it with `test --name new`.

## Read the result

These are the main columns. In this sample, 40 of 80 product pages got a new title and the data was made so that they get 25% more clicks from the same
impressions:

| Metric | Old titles | New titles | `against_control` | `interval_95` | `p` | `earlier_gap` |
|---|---|---|---|---|---|---|
| Clicks a day | 639.07 to 583.3 | 605.77 to 679.89 | +23.0% | 19.6..26.5 | 0.001 | +2.1% |
| Impressions a day | 19239.3 to 17433.3 | 18349.3 to 16648.7 | +0.1% | -0.7..0.9 | 0.7672 | +0.4% |
| CTR | 0.0332 to 0.0335 | 0.033 to 0.0408 | +22.8% | 19.8..25.9 | 0.001 | +1.7% |
| Position | 5.5 to 5.5 | 5.5 to 5.5 | +0.0 places | 0.0..0.0 | 1.0 | +0.0 places |

Read it like this:

| Column | What it tells you |
|---|---|
| `before` and `after` | The group's own figures. Clicks and impressions are per day |
| `against_control` | How much more the group changed than the control did over the same days |
| `interval_95` | The range the real effect could be in, so a wide one means you need more pages or more time. `no limit`, or `-100.0` for a fall, means that nothing on that side can be ruled out. It's empty when there's too little data for a range |
| `p` | How often a random split of the same pages gives a gap this big, next to how much the pages differ |
| `beyond_chance` | True when `p` is under 0.05 and the interval doesn't include zero. It's empty until the planned weeks are over |
| `earlier_gap` and `earlier_p` | The same comparison before you changed anything, which should find nothing |
| `status` | How far the test is, from the table below |
| `days` | How many days of each period are compared |
| `read_as` | Which metric is the main one. The others are exploratory. It's empty for a test without a main metric |

A test that's still running looks like one that's finished if you only read the figures, so only two of these have a verdict:

| `status` | What it means | Verdict |
|---|---|---|
| `ready` | The planned weeks are over. More days don't change the result, because it stops at the end of the plan | Yes |
| `no plan` | Your test doesn't say how many weeks it needs, so that's up to you | Yes |
| `interim` | The planned weeks aren't over | No |
| `stopped early` | You closed it before the planned weeks were over | No |
| `longer than planned` | You asked for more days with `--end` | No |
| `incomplete` | Fewer than 80% of the days have data in both periods | No |
| `separate analysis` | You asked for another search type than the one the pages were picked on | No |

If you'd only looked at the new titles before and after, you'd have said clicks went up 12%. But the old titles fell 9% over the same days, so the new ones did a lot better than that.

<details markdown="1"><summary>Use sample data</summary>

These commands create the 80 pages on your computer and run the same test:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run test titles \
  --config demo/shop/titles.json
```

</details>

## Set up your own

Add the test to `toolkit/config.json`. The control is the group you didn't change:

```
"tests": [
  {
    "name": "titles",
    "start": "2026-10-05",
    "control": "old",
    "groups": {
      "old": {"column": "crawl.title_version", "equals": "old"},
      "new": {"column": "crawl.title_version", "equals": "new"}
    }
  }
]
```

That takes the groups from a column in [a file you've joined](join-page-data.md), so you can split similar pages at
random. Using a folder or a pattern is less work, but whole folders often move differently anyway and then you can't tell
what your change did.

You can have as many groups as you like and three ways to say which pages are in one:

| Way | Example |
|---|---|
| A regex on the full URL | `"/shop/(boots\|tents)/"` |
| A list of URLs or paths | `["/shop/boots/", "/shop/tents/"]` |
| A column in a file you've joined | `{"column": "crawl.title_version", "equals": "new"}` |

Then run `python3 -m toolkit.run test titles`. It uses every full week since the start and the same number of weeks before it. Add
`--end` to stop earlier. `python3 -m toolkit.run test` lists your tests and says which ones are still running.

Add `"weeks": 4` and `"main_metric": "ctr"` if you know how long you'll wait and what you'll look at. A test that the toolkit picked has both.

A page can't be in two groups, so it stops and tells you if one is.

## Compare conversions and revenue

More clicks aren't always more sales. If you have a CSV file with a row for each page and day, the test compares those too:

```
"files": {
  "outcomes": "data/orders.csv"
}
```

It needs the columns `date` and `url`, and `conversions`, `revenue` or both. Leave out the days without a sale if you like, but the file has to start before the
test's first period and go on to the end of the last one.

Orders are much rarer than clicks, so they take far more pages or weeks to say anything exact. In the sample, 25% more clicks should bring 25% more orders and
the test says 15.5%, with a range of 4.8% to 27.4%.

- All the amounts have to be in one currency. It stops at the first row in another one, because the amounts are added up.
- Every row with an amount needs a date and an address that can be read. Write the year first. `2026-6-08` is fine, and `8/6/2026` isn't because it can be two dates. If one row
  can't be used then conversions and revenue get no verdict, because a row that's left out would look like a day without a sale. Clicks, CTR and position stay as they were.
  A row with nothing sold in it, or on a day outside the periods of the test, changes nothing and is only counted in a note.
- The result says how many rows were used and what they add up to, so you can compare it with your shop. If your file has a line with the total, it's checked against the rows.
- If refunds take a total to zero or below then there's no percentage for it. You still get the other metrics.
- When every group is a list of URLs, a page counts for its orders even if Google didn't show it in these dates. With a pattern or a column it can't be put in a group, so
  the result says how many orders that leaves out.

## Check the test before you use it

- Choose the groups before you start by picking similar pages and splitting them at random. If one group is guides and the
  other is products, they'll move differently whatever you do.
- With under 10 pages in a group you don't get a p-value. A few big pages can also decide the whole result, so it tells you
  when one page has over 30% of the clicks.
- When you make the groups yourself, keep them about the same size. With 10 very jumpy pages against 100 steady ones, 7% to 12% of the simulated tests gave
  a false alarm and not 5%, and a real effect is harder to see.
- Google has to crawl the pages again before anything can change, so it needs at least a full week and several are better.
- If you get a CHECK note then the groups were already moving apart before you started, so the gap might have nothing to do
  with your change.
- Decide which metric matters before you look, because with five of them one can look interesting by luck.
- If you change the title and the content together then you can't tell which one did it.
- A change can reach the control too. Links from the changed pages, a shared template or two pages that compete for the same search can move both
  groups, and then the gap isn't the effect of your change alone.
- When `beyond_chance` is false, the test couldn't tell. Look at `interval_95` before you say that the change did nothing.

If you changed the whole site then there's no control group, so use [`impact`](../RUNBOOK.md#watch-for-changes) to compare
before and after.

## Join any data by URL

To choose the groups from a column in your own file, [join the file to Search Console](join-page-data.md) first. It can be a crawl, a CMS export or
GA4.

## If it doesn't work

| What it says | What to do |
|---|---|
| `in the config (tests:` | The name doesn't match. The message lists the tests you have |
| `no page with impressions in group` | The pattern doesn't match any of your URLs. Compare it with an address from `run movers` |
| `is in more than one group` | A page can only be in one group, so make the patterns narrower |
| `have more than one row with different values` | Your file has the same page twice with different values. Keep one row for each page |
| `it needs a full week or more` | The test hasn't run for a week yet or your data stops too early. Wait, or pull the latest days. Don't move the start to before your change, because that counts days when nothing had changed |
| `more are in a test that hasn't ended` | The message names the test. [Close it](#close-a-test) if it's over |
| `can't be compared` | Some rows in your orders file have no date, address or amount that can be read. The message has the first three rows and how much they're worth. Correct them, or take out the ones that belong to no page |
| `more cells than there are headings` | Put quotes around an amount with a comma in it, such as `"1,234.50"`. If the file has a column without a heading, give it one |
| `couldn't be compared, so this test has no result yet` | The metric you chose before the start is in your orders file, and the file can't be used yet. Look at the other CHECK note |
| `and its rows add up to` | The total in your file isn't the sum of its rows, so part of the export may be missing |
| `the rows before it are in` | Your orders are in two currencies. Change them to one |
| `to group by (columns:` | The column name is wrong. The message lists the ones you can use |

## How it's worked out

Everything is counted by page. Impressions for the same page rise and fall together, so counting each one as separate would
make the test far too sure of itself.

A day without data in one period is left out of the other one too, so both have the same weekdays. Without that, one missing Monday can look like a rise.

The p-value comes from mixing up which pages are in which group 1,000 times and seeing how often that gives a gap as big. Each gap is first divided by how much the pages in its groups differ, so a small group
of pages that go up and down a lot is rarely taken for an effect. When it comes close to 0.05 it does that
10,000 times. The interval has the effects that fit your result. To see if +10% fits, it takes 10% off the changed pages and looks if what's left could be chance, with the same mixes and
the same limit of 0.05. So when the p-value is under 0.05 the interval leaves out zero. If you test more than one group against the control
then the p-values are adjusted with Holm's method. The intervals aren't, so one can leave out zero while `beyond_chance` is false. Go by `beyond_chance` then.

`test new` saves its pairs in the config and the test uses them. The p-value and the interval then come from swapping the two pages of a pair. For up to 12 pairs, the toolkit checks every possible swap. Repeating the test gives the same p-value. If you change the groups by hand then change
`pairs` too, or the pairs aren't used. Without saved pairs the two groups are compared as they are.

The pairs find more when the two pages of a pair rise and fall together. This is 2,000 simulated tests for each size, where the changed pages really got 10% more
clicks and then again where nothing changed:

| Pairs in the test | Found the 10%, with pairs | Found it, as two groups | False alarms with pairs | The 95% range had the real effect in it |
|---|---|---|---|---|
| 10 | 92.7% | 31.6% | 5.1% | 95.0% |
| 20 | 99.0% | 55.2% | 5.2% | 95.0% |
| 60 | 100.0% | 87.7% | 5.1% | 94.8% |

The range is for the test with pairs. When pairs are compared as two groups it's wider than it needs to be and held the effect in over 99% of the tests. As two groups there was a false alarm in 0.2% of the tests or fewer.

In these simulations each page moves by about 5% on its own and each pair by 10% together. That's a correlation of 0.80 between the two pages of a pair, measured on the log
of their change in clicks. Your pages can be less alike than that and then the pairs help less. `python3 tests/simulate_page_tests.py` makes the same table in a few minutes, with the same
random numbers each time.

`test.json` in the folder of each result has the plan as it was used: the pages, the pairs, the days, the search type and the settings of the random draws. So you can
see later why two results differ, even if the config has changed.

If you use the API then clicks and impressions come from `basic_ai_pull.py` when it covers the same days of both periods, because that has Google's
full figures for each page. The normal pull asks for queries, so it misses every click on a query Google doesn't name.
