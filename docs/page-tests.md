# SEO A/B testing with Search Console data

Compare the pages you changed with similar pages you left alone, before and after the change. Check that both groups were moving the same way
beforehand, because otherwise the gap may have nothing to do with what you did.

You test groups of pages because Google only sees one version of each page, so you can't split the visitors to one URL like you would in a
normal A/B test.

## Let it pick the pages

If you choose the pages yourself you'll probably choose the ones you care about, and those were going to move differently anyway. So this puts similar pages in pairs and
picks one of each pair at random:

```
python3 -m toolkit.run test new --kind titles \
  --start 2026-12-07 --group shop
```

`--start` is the day the change will go live. It has to be after your last day of data, because the pages have to be picked before they're changed.

| Kind | Look at this first | Wait at least |
|---|---|---|
| `titles` | CTR | 4 weeks |
| `links` | Position | 8 weeks |
| `refresh` | Clicks | 8 weeks |
| `schema` | CTR | 4 weeks |
| `templates` | Clicks | 6 weeks |

You get the two lists of pages, what to watch out for and how small an effect these pages could show. The weeks are a rule of thumb, because Google has to read the
pages again first. Nothing is saved in your config until you add `--write`. `--pairs 20` makes the test smaller and `--label` gives it a name.
The kind of search is saved too, so a test you pick with `--search-type IMAGE` is read on Image Search.
It picks from the whole site or one page group. For a list of your own, make it a page group in `segments`, or [set up the test yourself](#set-up-your-own).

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
| Clicks a day | 639.07 to 583.3 | 605.77 to 679.89 | +23.0% | 20.1..25.9 | 0.001 | +2.1% |
| Impressions a day | 19239.3 to 17433.3 | 18349.3 to 16648.7 | +0.1% | -0.6..0.8 | 0.7692 | +0.4% |
| CTR | 0.0332 to 0.0335 | 0.033 to 0.0408 | +22.8% | 20.1..25.5 | 0.001 | +1.7% |
| Position | 5.5 to 5.5 | 5.5 to 5.5 | +0.0 places | 0.0..0.0 | 1.0 | +0.0 places |

Read it like this:

| Column | What it tells you |
|---|---|
| `before` and `after` | The group's own figures. Clicks and impressions are per day |
| `against_control` | How much more the group changed than the control did over the same days |
| `interval_95` | The range the real effect could be in, so a wide one means you need more pages or more time |
| `p` | How often a random split of the same pages gives a gap this big |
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
the test says 15.5%, with a range of 4.6% to 26.6%.

- All the amounts have to be in one currency. It stops at the first row in another one, because the amounts are added up.
- If refunds take a total to zero or below then there's no percentage for it. You still get the other metrics.
- When your groups are lists of URLs, a page counts for its orders even if Google didn't show it in these dates. With a pattern or a column it can't be put in a group, so
  the result says how many orders that leaves out.

## Check the test before you use it

- Choose the groups before you start by picking similar pages and splitting them at random. If one group is guides and the
  other is products, they'll move differently whatever you do.
- With under 10 pages in a group you don't get a p-value. A few big pages can also decide the whole result, so it tells you
  when one page has over 30% of the clicks.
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
| `the rows before it are in` | Your orders are in two currencies. Change them to one |
| `to group by (columns:` | The column name is wrong. The message lists the ones you can use |

## How it's worked out

Everything is counted by page. Impressions for the same page rise and fall together, so counting each one as separate would
make the test far too sure of itself.

A day without data in one period is left out of the other one too, so both have the same weekdays. Without that, one missing Monday can look like a rise.

The p-value comes from mixing up which pages are in which group 1,000 times and seeing how often that gives a gap as big. When it comes close to 0.05 it does that
10,000 times. The interval comes from picking pages at random 1,000 times, with repeats. If you test more than one group against the control
then the p-values are adjusted with Holm's method.

`test new` saves its pairs in the config and the test uses them. The p-value then comes from swapping the two pages of a pair and the interval from picking
whole pairs. With 12 pairs or fewer it counts every way to swap them, so there's no chance in the p-value. That finds more when the two pages of a pair rise and fall together. In simulated tests with 20 pairs, a correlation of about
0.5 between them, 5% noise on each page and 10% that the pair shares, it found a gain of 10% in 88% of the tests, and in 50% without the pairs. With no gain at all
it was wrong in about 5%. If you change the groups by hand then change
`pairs` too, or the pairs aren't used. A test you made with v1.4.6 or earlier has no pairs saved, so it's compared as two groups.

The interval is a little too narrow in a small test. In the same simulations it held the real effect in 91% of the tests with 20 pairs, 88% with 10 and 94% with 60.

`test.json` in the folder of each result has the plan as it was used: the pages, the pairs, the days, the search type and the settings of the random draws. So you can
see later why two results differ, even if the config has changed.

If you use the API then clicks and impressions come from `basic_ai_pull.py` when it covers the same days of both periods, because that has Google's
full figures for each page. The normal pull asks for queries, so it misses every click on a query Google doesn't name.
