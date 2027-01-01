# How do you measure the ROI of your content?

Match what each page cost and earned with its clicks from Google over the same dates. Look at the number of sales before you rank pages by
their return, because one sale more or less can change it a lot.

## Put cost and revenue next to clicks

Your CSV file needs a `url` column and at least one of `cost`, `revenue` and `conversions`, for the same dates as the ones you use here:

| Column | What goes in it |
|---|---|
| `url` | The address of the page |
| `cost` | What you spent on it, without a minus |
| `revenue` | What it brought in, in the same currency as the cost |
| `conversions` | The number of sales or leads. It can be a fraction and it can't be below zero |
| `margin` | A percentage from 0 to 100, written with the sign as 40% or 0.5% |

The return is the revenue times the margin, minus the cost. `ROI` is that return as a percentage of the cost. In the sample below the margin is 40%, so camping
chairs is (5,200 × 40% − 200) ÷ 200, which is 940%.

Without any % sign, a file where no margin is over 1 and at least one is between 0 and 1 is read as fractions, so
0.5 is 50% and a note says so. Each row also has the `margin_pct` that was used. A page without one gets no return if the others have it.

```
python3 -m toolkit.run run page_value \
  --start 2026-11-02 --end 2026-11-29 \
  --file value.csv
```

Sample output:

| page | clicks | conversions | revenue | cost | margin_pct | roi_pct | few_conversions |
|---|---|---|---|---|---|---|---|
| https://www.example.com/shop/camping-chairs/ | 215 | 65.0 | 5200.0 | 200.0 | 40.0 | 940.0 | no |
| https://www.example.com/guides/camp-coffee/ | 574 | 38.0 | 1900.0 | 300.0 | 40.0 | 153.3 | no |
| https://www.example.com/guides/best-tents-2025/ | 870 | 4.0 | 240.0 | 800.0 | 40.0 | -88.0 | yes |
| https://www.example.com/guides/keeping-cool/ | 3 |  |  | 350.0 |  |  |  |

A page with only a few sales says yes in `few_conversions`, so don't rank it by its ROI. The last page has a cost and no revenue in the file. That's a gap in
the file and not a loss, so it gets no ROI.

You also get a row for each page group and one for all of them. Their return and ROI only count pages with both a cost and a revenue, so you can't work them
out from the cost and revenue next to them. `pages_in_roi` says how many pages that is.

`revenue_per_click` only uses pages that have a revenue in your file and were shown in Google in these dates, and `pages_in_rate` is how many that is. Revenue from a page that wasn't
shown has no clicks to go with it, so it's on its own in `revenue_not_in_search`.

## Before you believe it

- Without a margin, `return` is revenue minus the cost in your file. What the goods cost you isn't taken off.
- If your revenue isn't only from Google's free results then ads and email are in it too.
- Most tools give the sale to the last visit. A guide that somebody read first gets nothing, even if it started everything.
- A guide can earn for years, so one that was written this month will nearly always look bad.

To find out if a change you made brought more sales, [test it against pages you left alone](page-tests.md#compare-conversions-and-revenue).

<details markdown="1"><summary>Use sample data</summary>

Create the sample dataset, which is a made-up site, and reproduce this result:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run run page_value \
  --start 2026-11-02 --end 2026-11-29 \
  --file demo/shop/value.csv \
  --config demo/shop/growth.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `needs a column called cost, revenue or conversions` | Rename the column in your file |
| `a margin is a percentage from 0 to 100` | Write 40 for 40% |
| `has an amount and no address that can be read` | That row isn't in any figure. Put the address of the page in it, or leave it if it's for no page |
| `isn't a number for` | The cell can't be read as an amount. Write 12000 and not 12k |
| `have the same heading` | Two columns have the same name, so delete or rename the one you don't need |
| `that's money and not a count` | The conversions column has amounts in it. Call it `revenue` |
| `is below zero` | Take the cancelled orders off the count |
| `a cost is below zero` | Write what you spent without a minus or brackets. In revenue `(120.00)` is fine and means a refund |
| `amounts in two currencies can't be added up` | Change them all to one currency |
| `none of the pages in the file are in the search data` | Compare an address in your file with one in Search Console |

## What this can't tell you

It can't tell you what a page would've earned if you'd never made it. It's your own numbers side by side.
