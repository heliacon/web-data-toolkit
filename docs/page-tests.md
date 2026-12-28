# SEO A/B testing with Search Console data

If you change some of your pages and leave others alone, you can see what the change did. This compares the two groups before and
after the date you made it, using clicks, impressions, CTR, position and AI share.

It works on groups of pages and not on visitors. Google only sees one version of a page, so you can't split the traffic to one URL
like you would in a normal A/B test.

## Try it on made-up pages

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
| `interval_95` | The range the real effect could be in. A wide one means you need more pages or more time |
| `p` | How often a random split of the same pages gives a gap this big |
| `beyond_chance` | True when `p` is under 0.05 and the interval doesn't include zero |
| `earlier_gap` and `earlier_p` | The same comparison before you changed anything. It should find nothing |

If you'd only looked at the new titles before and after, you'd have said clicks went up 12%. But fewer people were searching and the
old titles fell 9% over the same days, so the titles did a lot more than that. That's what the control is for.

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

That takes the groups from a column in [a file you've joined](#join-any-data-by-url), so you can split similar pages at random. A pattern is less work, but
whole folders often move differently anyway.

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

Leave out `columns` to get all of them. Then this gives you one row for each page with everything on it:

```
python3 -m toolkit.run pages \
  --start 2026-11-02 --end 2026-11-29 \
  --config demo/shop/titles.json
```

`result.csv` has the page's Search Console figures, its segment, your columns (such as `crawl.words`) and the group it's in for each
test (such as `test.titles`). To compare pages by any of those, add `--by`:

```
python3 -m toolkit.run pages --by crawl.words \
  --start 2026-11-02 --end 2026-11-29 \
  --config demo/shop/titles.json
```

A column of numbers is put into four bands. So you can see whether long pages get a better CTR, or whether the ones with no internal
links are losing impressions. It only shows that two things go together.

### Google Analytics: which pages bring sales?

Filter the Landing page report in GA4 to Organic Search, export it as a CSV file and point the config at it. Without the filter, the key
events include visits from ads, email and everywhere else. Organic Search has other search engines in it too. The notes that GA4 puts above the table are skipped:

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

Set `host` in the config because GA4 only gives the path. Export the same dates that you use for `pages`. You'll have clicks and key events
for each page on one row, but sessions and clicks won't match because they count different things. A key event is only a sale if you set it up that way.

### Matching addresses

Different tools write the same address in different ways, so both sides are turned into a `url_key` first. It drops `http` or
`https`, the `#fragment` and the slash at the end and puts the host in lower case. It keeps the path, its capitals, the query string
and `www`, because those can be different pages.

Use `url_key` if you're joining in a spreadsheet or a database yourself. It tells you how many pages matched and it stops if a file
has two different rows for the same page.

## Get a result you can trust

- **Choose the groups before you start.** Pick similar pages and split them at random. If one group is guides and the other is
  products, they'll move differently whatever you do.
- **Use enough pages.** Under 10 in a group and you don't get a p-value. A few big pages can also decide the whole result and it
  tells you when one page has over 30% of the clicks.
- **Give it time.** Google has to crawl the pages again before anything can change. It needs a full week and several are better.
- **Look for the CHECK note.** It means the groups were already moving apart before you started, so the gap might be nothing to do
  with your change.
- **Pick the metric first.** With five of them, one can look interesting by luck.
- **Change one thing.** If you change the title and the content together then you can't tell which one did it.

If you changed the whole site then there's no control group. Use [`impact`](../RUNBOOK.md#watch-for-changes), which compares before
and after.

## How it's worked out

The unit is the page. Impressions for the same page rise and fall together, so counting each one as separate would make it far too
sure of itself.

The p-value comes from mixing up which pages are in which group 1,000 times and seeing how often that gives a gap as big. The
interval comes from picking pages at random 1,000 times, with repeats. With more than one group against the control, the p-values
are adjusted for it (Holm).

If you use the API then clicks and impressions come from `basic_ai_pull.py` when it covers the same days, because that has Google's
full figures for each page. The normal pull asks for queries, so it misses every click on a query Google doesn't name.
