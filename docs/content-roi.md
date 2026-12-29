# How do you measure the ROI of your content?

ROI is what a page earned minus what it cost, as a share of the cost. Search Console has neither of those, so you bring a file with both and this
puts them next to each page's clicks.

The numbers on this page come from an example site with synthetic data. To follow along, create it with this and add
`--config demo/shop/growth.json` to the commands below:

```
python3 site/showcase.py demo/shop
```

## Put cost and revenue next to clicks

Your CSV file needs a `url` column and one or more of `cost`, `revenue`, `conversions` and `margin`. Margin is a percentage, and here it's 40. Write 40% or 0.5% with the sign
to be sure. Without any % sign, a file where no margin is over 1 and at least one is between 0 and 1 is read as fractions, so 0.5 is 50%, and a note says so. Each row also has the `margin_pct` that was used. A page without one gets no return if the others have it. The file has to be for
the same dates as the ones you use here.

```
python3 -m toolkit.run run page_value \
  --start 2026-11-02 --end 2026-11-29 \
  --file demo/shop/value.csv
```

| page | clicks | conversions | revenue | cost | roi_pct |
|---|---|---|---|---|---|
| https://www.example.com/shop/camping-chairs/ | 215 | 65.0 | 5200.0 | 200.0 | 940.0 |
| https://www.example.com/guides/camp-coffee/ | 574 | 38.0 | 1900.0 | 300.0 | 153.3 |
| https://www.example.com/guides/best-tents-2025/ | 870 | 4.0 | 240.0 | 800.0 | -88.0 |
| https://www.example.com/guides/keeping-cool/ | 3 |  |  | 350.0 |  |

The tents guide has the most clicks and the worst ROI. But it only had 4 sales, and one more or less would change that a lot, which is why
`few_conversions` says yes. The last page has a cost and no revenue in the file. That's a gap in the file and not a loss, so it gets no ROI.

You also get a row for each page group and one for all of them. Their return and ROI only count pages with both a cost and a revenue, so you can't work them
out from the cost and revenue next to them. `pages_in_roi` says how many pages that is.

## Before you believe it

- Without a margin, `return` is revenue minus the cost in your file. What the goods cost you isn't taken off.
- If your revenue isn't only from Google's free results then ads and email are in it too.
- Most tools give the sale to the last visit. A guide that somebody read first gets nothing, even if it started everything.
- A guide can earn for years, so one that was written this month will nearly always look bad.

To find out if a change you made brought more sales, [test it against pages you left alone](page-tests.md#compare-conversions-and-revenue).

## If it doesn't work

| What it says | What to do |
|---|---|
| `needs a column called cost, revenue or conversions` | Rename the column in your file |
| `a margin is a percentage from 0 to 100` | Write 40 for 40% |
| `isn't a number for` | The cell can't be read as an amount. Write 12000 and not 12k |
| `a cost is below zero` | Write what you spent without a minus or brackets. In revenue `(120.00)` is fine and means a refund |
| `amounts in two currencies can't be added up` | Change them all to one currency |
| `none of the pages in the file are in the search data` | Compare an address in your file with one in Search Console |

## What this can't tell you

It can't tell you what a page would've earned if you'd never made it. It's your own numbers side by side, and they're as good as the file.
