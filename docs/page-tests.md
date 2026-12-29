# SEO A/B testing with Search Console data

If you change some of your pages and leave others alone, you can see what the change did. This compares the two groups before and
after the date you made it, using clicks, impressions, CTR, position and AI share.

It has to be groups of pages because Google only sees one version of each page, so you can't split the visitors to one URL
like you would in a normal A/B test.

## Try it on example pages

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run test titles \
  --config demo/shop/titles.json
```

The example has 80 product pages and half of them got a new title on 5 October 2026. I built it so that the new titles get 25% more
clicks from the same impressions, which means we know what the answer should be.

These are the main columns:

| Metric | Old titles | New titles | `against_control` | `interval_95` | `p` | `earlier_gap` |
|---|---|---|---|---|---|---|
| Clicks a day | 639.07 to 583.3 | 605.77 to 679.89 | +23.0% | 20.1..26.1 | 0.001 | +2.1% |
| Impressions a day | 19239.3 to 17433.3 | 18349.3 to 16648.7 | +0.1% | -0.6..0.9 | 0.7483 | +0.4% |
| CTR | 0.0332 to 0.0335 | 0.033 to 0.0408 | +22.8% | 20.1..25.5 | 0.001 | +1.7% |
| Position | 5.5 to 5.5 | 5.5 to 5.5 | +0.0 places | 0.0..0.0 | 1.0 | +0.0 places |

Read it like this:

| Column | What it tells you |
|---|---|
| `before` and `after` | The group's own figures. Clicks and impressions are per day |
| `against_control` | How much more the group changed than the control did over the same days |
| `interval_95` | The range the real effect could be in, so a wide one means you need more pages or more time |
| `p` | How often a random split of the same pages gives a gap this big |
| `beyond_chance` | True when `p` is under 0.05 and the interval doesn't include zero |
| `earlier_gap` and `earlier_p` | The same comparison before you changed anything, which should find nothing |

If you'd only looked at the new titles before and after, you'd have said clicks went up 12%. But fewer people were searching
and the old titles fell 9% over the same days, so the new ones did a lot better than that and you wouldn't have known without
a control.

## Let it pick the pages

If you choose the pages yourself you'll probably choose the ones you care about, and those were going to move differently anyway. So this puts similar pages in pairs and
picks one of each pair at random. The pages of `titles.json` are in a test already, so use `--config demo/shop/growth.json` for this one:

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

That takes the groups from a column in [a file you've joined](#join-any-data-by-url), so you can split similar pages at
random. Using a folder or a pattern is less work, but whole folders often move differently anyway and then you can't tell
what your change did.

You can have as many groups as you like and three ways to say which pages are in one:

| Way | Example |
|---|---|
| A regex on the full URL | `"/shop/(boots\|tents)/"` |
| A list of URLs or paths | `["/shop/boots/", "/shop/tents/"]` |
| A column in a file you've joined | `{"column": "crawl.title_version", "equals": "new"}` |

Then run `python3 -m toolkit.run test titles`. It uses every full week since the start and the same number of weeks before it. Add
`--end` to stop earlier. `python3 -m toolkit.run test` lists your tests.

A page can't be in two groups, so it stops and tells you if one is.

## Join any data by URL

The page address is what Search Console shares with your crawler, CMS, analytics and sales data. Point the config at any CSV file
with a URL column:

```
"page_data": [
  {
    "name": "crawl",
    "file": "data/crawl.csv",
    "url": "address",
    "columns": ["title_version", "words"]
  }
]
```

The path starts from the toolkit's folder. Leave out `columns` to get all of them. Then this gives you one row for each page with everything on it:

```
python3 -m toolkit.run pages \
  --start 2026-11-02 --end 2026-11-29 \
  --config demo/shop/titles.json
```

`result.csv` has the page's Search Console figures, its segment, your own columns like `crawl.words` and the group it's in
for each test, like `test.titles`. To compare pages by any of those, add `--by`:

```
python3 -m toolkit.run pages --by crawl.words \
  --start 2026-11-02 --end 2026-11-29 \
  --config demo/shop/titles.json
```

A column of numbers is put into four bands, so you can see whether long pages get a better CTR or whether the ones with no
internal links are losing impressions. That shows you the two go together but it doesn't prove that one causes the other.

### Google Analytics: which pages bring sales?

Filter the Landing page report in GA4 to Organic Search before you export it as a CSV file, because otherwise the key events
will include visits from ads, email and everywhere else. Organic Search includes other search engines too, so it still won't
be only Google. Then point the config at the file and it'll skip the notes that GA4 puts above the table:

```
"page_data": [
  {
    "name": "ga4",
    "file": "data/landing-pages.csv",
    "url": "Landing page",
    "columns": ["Sessions", "Key events"]
  }
]
```

GA4 only gives you the path, so set `host` in the config. Export the same dates that you use for `pages` and you'll get the
clicks and key events for each page on one row. Sessions and clicks won't match because they count different things and a
key event is only a sale if you've set it up that way.

### Matching addresses

Different tools write the same address in different ways, so both sides are turned into a `url_key` first. It drops `http` or
`https`, the `#fragment` and the slash at the end and puts the host in lower case. The path, its capitals, the query string
and `www` stay because those can be different pages.

Use `url_key` if you're joining in a spreadsheet or a database yourself. It tells you how many pages matched and it stops if a file
has two different rows for the same page.

## Compare conversions and revenue

More clicks aren't always more sales. If you have a CSV file with a row for each page and day, the test compares those too:

```
"files": {
  "outcomes": "data/orders.csv"
}
```

It needs the columns `date` and `url`, and `conversions`, `revenue` or both. Leave out the days without a sale if you like, but the file has to start before the
test's first period and go on to the end of the last one.

In the example every page sells to 4 in 100 clicks, so the 25% more clicks should bring 25% more orders. The test says 15.5%, with a range of 5.1% to 26.5%. That's right as far as it goes,
but look at how wide it is. Orders are much rarer than clicks, so they take far more pages or weeks to say anything exact.

## Get a result you can trust

- Choose the groups before you start by picking similar pages and splitting them at random. If one group is guides and the
  other is products, they'll move differently whatever you do.
- With under 10 pages in a group you don't get a p-value. A few big pages can also decide the whole result, so it tells you
  when one page has over 30% of the clicks.
- Google has to crawl the pages again before anything can change, so it needs at least a full week and several are better.
- If you get a CHECK note then the groups were already moving apart before you started, so the gap might have nothing to do
  with your change.
- Decide which metric matters before you look, because with five of them one can look interesting by luck.
- If you change the title and the content together then you can't tell which one did it.

If you changed the whole site then there's no control group, so use [`impact`](../RUNBOOK.md#watch-for-changes) to compare
before and after.

## If it doesn't work

| What it says | What to do |
|---|---|
| `in the config (tests:` | The name doesn't match. The message lists the tests you have |
| `no page with impressions in group` | The pattern doesn't match any of your URLs. Compare it with an address from `run movers` |
| `is in more than one group` | A page can only be in one group, so make the patterns narrower |
| `have more than one row with different values` | Your file has the same page twice with different values. Keep one row for each page |
| `it needs a full week or more` | The test hasn't run for a week yet or your data stops too early. Wait, or pull the latest days. Don't move the start to before your change, because that counts days when nothing had changed |
| `to group by (columns:` | The column name is wrong. The message lists the ones you can use |

## How it's worked out

Everything is counted by page. Impressions for the same page rise and fall together, so counting each one as separate would
make the test far too sure of itself.

The p-value comes from mixing up which pages are in which group 1,000 times and seeing how often that gives a gap as big. The
interval comes from picking pages at random 1,000 times, with repeats. If you test more than one group against the control
then the p-values are adjusted with Holm's method.

If you use the API then clicks and impressions come from `basic_ai_pull.py` when it covers the same days, because that has Google's
full figures for each page. The normal pull asks for queries, so it misses every click on a query Google doesn't name.
