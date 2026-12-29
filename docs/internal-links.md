# Find internal linking opportunities and orphan pages

Pages that show up for the same searches are usually about the same thing, so they're good places to link from. This finds them for any
page you choose. With a crawl it also leaves out the links you already have and lists the pages that nothing links to.

The numbers on this page come from an example site with synthetic data. To follow along, create it with this and add
`--config demo/shop/mixed.json` to the commands below:

```
python3 site/showcase.py demo/shop
```

## Find pages that could link to a page

```
python3 -m toolkit.run run internal_links \
  --start 2026-11-02 --end 2026-11-29 \
  --page https://www.example.com/shop/tent-peg/
```

| page | shared_searches | similar_searches | clicks |
|---|---|---|---|
| https://www.example.com/guides/repair-tent-peg/ | 0 | 2 | 51 |
| https://www.example.com/guides/clean-tent-peg/ | 0 | 1 | 441 |

The result has example searches for each one too. A shared search is one that both pages showed up for. A similar one has two words next to each other that a search of your page has too,
such as `tent peg`. Read both pages before you add a link, because the words can match when the subject doesn't.

These are only candidates. Without a crawl nobody knows which of them link to the page already.

## Leave out the links you have

Add a list of links from a crawler, such as the All Inlinks export from Screaming Frog. It needs a column for the page with the link and one
for the page it goes to, called `source` and `destination`:

```
python3 -m toolkit.run run internal_links \
  --start 2026-11-02 --end 2026-11-29 \
  --page https://www.example.com/shop/tent-peg/ \
  --file demo/shop/links.csv
```

Images, scripts and links from a page to itself don't count. You can also put the file in your config as `"files": {"links": "links.csv"}`.

## Find orphan pages

An orphan page has no links from your other pages. This finds the ones that Google shows anyway:

```
python3 -m toolkit.run run orphan_pages \
  --start 2026-11-02 --end 2026-11-29 \
  --file demo/shop/links.csv
```

They're sorted by clicks, so the first ones are pages that do well without any help. If the crawl is missing more than a tenth of the pages
Google showed then a note tells you, because those can have links the crawler never saw.

## If it doesn't work

| What it says | What to do |
|---|---|
| `no named searches with` | Google showed the page too rarely in these dates, so use more days or check the address |
| `a crawler's list of links` | Add `--file` with the export from your crawler |
| `has no links between pages in it` | Check that you exported links and not a list of pages |
| `none of the pages in the search data are in this crawl` | The crawl is of another site or another version of it, such as a staging one |

## What this can't tell you

It doesn't say what a link would bring, because nobody can work that out from this data. It also doesn't read your pages, so it can't
suggest the words to link from.

It only uses searches with 10 impressions or more that [Google names](anonymised-queries.md). Two pages about the same thing that don't
share any of those won't be found.

