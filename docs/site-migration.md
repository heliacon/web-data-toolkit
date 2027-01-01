# Did your site migration keep its traffic?

List the old and new address of each page to see what each one kept after a move. This compares clicks and doesn't follow redirects, so
[ask Google about the old addresses](#check-the-redirects) and open them yourself before you change one.

## Check the move

You need a CSV file with two columns, `old` and `new`, and one row for each address that moved. Several old pages can go to the same new one.
Start your dates on the first day after the move:

```
python3 -m toolkit.run ask migration \
  --start 2026-10-05 --end 2026-11-29 \
  --file moves.csv
```

It compares them with the same number of days before the move. If your traffic is seasonal, add `--compare yoy` to compare with last year.

In the sample data the moved pages kept 79.8% of their clicks a day while the rest of the site stayed at 100.3%. 74.8% moved to the new address and the other 5% still went to the old ones. It also finds that:

- three pages were merged into one, which kept 43.9% of their clicks
- for one old address Google chose the home page and not the page in the file
- one old address gives a 404

## See each page

```
python3 -m toolkit.run run moved_pages \
  --start 2026-10-05 --end 2026-11-29 \
  --file moves.csv
```

Sample output:

| key | clicks_per_day_before | clicks_per_day_now | kept_pct | moved_to_new_pct | old_pages | shown_instead |
|---|---|---|---|---|---|---|
| all moved pages | 1265.05 | 1009.71 | 79.8 | 74.8 | 27 |  |
| pages that didn't move | 855.04 | 857.27 | 100.3 |  |  |  |
| https://www.example.com/learn/tents/ | 151.0 | 66.36 | 43.9 | 41.2 | 3 |  |
| https://www.example.com/learn/hammock/ | 36.54 | 0.0 | 0.0 | 0.0 | 1 | https://www.example.com/ |

`kept_pct` is what was kept at both addresses and `moved_to_new_pct` is the part that moved to the new address. The old and the new address are counted together, before and after. That way the days when Google still shows some old ones don't look like
a loss. `shown_instead` is another page of yours that now shows for its searches, which can mean that a redirect goes there.

The result also has your page groups, the searches that were kept and how much of the impressions still go to the old addresses.

## See when it came back

```
python3 -m toolkit.run run moved_weeks \
  --start 2026-10-05 --end 2026-11-29 \
  --file moves.csv
```

Sample output:

| group | week | clicks_per_day | pct_of_before | from_new_address_pct |
|---|---|---|---|---|
| all moved pages | 1 | 691.86 | 54.7 | 50.1 |
| all moved pages | 5 | 1159.71 | 91.7 | 100.0 |
| all moved pages | 8 | 1151.71 | 91.0 | 100.0 |

`ask migration` calls it back when a full week reaches the old level and the week after does too. Here it hasn't,
because it's still about 9% short.

## Check the redirects

Search data can't see a redirect, so ask Google about your old addresses. Put the name of your file in `EXTRA_PAGES_FILE` at the top of
`GSC-setup/basic_index_check.py` and [run it](index-status.md). You have to do that because Google stops showing old addresses after a move and the script would
never pick them by itself. Then run this:

```
python3 -m toolkit.run run moved_index \
  --start 2026-10-05 --end 2026-11-29 \
  --file moves.csv
```

Sample output:

| what | old_page | planned | google_chose | state |
|---|---|---|---|---|
| Google chose another page | https://www.example.com/guides/hammock/ | https://www.example.com/learn/hammock/ | https://www.example.com/ | Page with redirect |
| no redirect | https://www.example.com/guides/compass/ | https://www.example.com/learn/compass/ |  | Not found (404) |

`ask migration` has these in it too. An old page that still works counts as no redirect, and so does one where Google only chose another
page as the canonical. It's what Google saw when it last read the address, so a redirect you fixed yesterday won't be in it yet. `google_chose` is the page Google
indexes and that isn't always where your redirect goes, so open the old address to see that.

<details markdown="1"><summary>Use sample data</summary>

Create the sample dataset, which is a made-up site, and reproduce this result:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run ask migration \
  --start 2026-10-05 --end 2026-11-29 \
  --file demo/shop/moves.csv \
  --config demo/shop/moved.json
python3 -m toolkit.run run moved_pages \
  --start 2026-10-05 --end 2026-11-29 \
  --file demo/shop/moves.csv \
  --config demo/shop/moved.json
python3 -m toolkit.run run moved_weeks \
  --start 2026-10-05 --end 2026-11-29 \
  --file demo/shop/moves.csv \
  --config demo/shop/moved.json
python3 -m toolkit.run run moved_index \
  --start 2026-10-05 --end 2026-11-29 \
  --file demo/shop/moves.csv \
  --config demo/shop/moved.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `this needs data from before and after the move` | Start your dates on the first day after the move and pull the weeks before it |
| `none of the pages in the file are in the data` | Compare an address in your file with one in Search Console |
| `has no old or no new address that can be read` | Those rows are left out, and clicks on those pages are counted with the pages that didn't move. Write both addresses in full or as paths |
| `goes to two addresses` | Your file has the same old address twice, so keep the row that's right |
| `are the same apart from http, https or a slash at the end` | Search Console clicks for those are counted as one page here, so there's nothing to compare |
| `goes round in a circle` | Two rows in your file send a page back to where it started |

## What this can't tell you

It can't say why a page lost clicks. A Google update in the same weeks or a change to the page itself looks the same as the move. Check
the update with `ask update_impact` and use the pages that didn't move to see how much the rest of the site changed.
