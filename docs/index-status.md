# Check index status in bulk with the URL Inspection API

Search Console lets you inspect one page at a time and its page indexing report only gives examples. This asks Google about your pages in bulk, starting with the ones
that matter most. It reads your sitemaps too.

## Run the check

Set up the [API pull](quick-start.md#part-2-connect-your-own-data) first because this uses the same property, credentials and
database. Then run:

```
source .venv/bin/activate
cd GSC-setup
python basic_index_check.py
cd ..
```

It does two things:

1. **Sitemaps.** It lists the ones you've submitted with their errors and when Google last read them. Then it opens each one, so you find out if it's missing or broken.
2. **Pages.** It asks Google about 200 pages. Half are the ones with the most impressions and half are pages in your sitemap that nobody sees.

The sitemap results are printed on the screen. The report below only covers pages.

Google allows 2,000 pages a day for each property. Set `MAX_PAGES` at the top of the script to use more of it. Pages checked in the
last 28 days are skipped, so you can run it every day until you've done the whole site. If Google refuses, the script stops and keeps
what it has.

## See what's wrong

```
python3 -m toolkit.run run index_status \
  --start 2026-11-02 --end 2026-11-29
```

To try it on made-up data, run `python3 site/showcase.py demo/shop` first and add `--config demo/shop/growth.json`.

| `key` | `problem` | `clicks` | `state` |
|---|---|---|---|
| https://www.example.com/guides/pack-midge-net/ | Google chose another page | 141 | Duplicate, Google chose different canonical than user |
| https://www.example.com/guides/pitching-in-wind/ | not indexed | 0 | Crawled - currently not indexed |
| https://www.example.com/guides/solo-camping/ | not indexed | 0 | Discovered - currently not indexed |
| https://www.example.com/shop/roof-boxes/ | not indexed | 0 | Server error (5xx) |
| https://www.example.com/shop/trail-shoes-old/ | Google chose another page | 0 | Page with redirect |

The dates are for the clicks and impressions. The pages that still get the most clicks are at the top. The full result has a row for each state, when Google last crawled the page and both
canonicals.

| `problem` | What it means |
|---|---|
| `not indexed` | Google doesn't have it in the index. `state` says why |
| `its canonical is another page` | When Google last read your page, it named a different address. Check the page again, because it can be right today and wrong on the day Google came |
| `Google chose another page` | Google thinks it's a copy of another page or it was redirected there |

## What each state means

| `state` | What to do |
|---|---|
| Submitted and indexed | Nothing |
| Discovered - currently not indexed | Google knows the address but hasn't crawled it, often because it didn't want to overload your site. Check that your server is fast and link to the page from pages that get crawled |
| Crawled - currently not indexed | Google read it and left it out. Is it thin or too close to another page? |
| Duplicate, Google chose different canonical than user | Two pages look the same to Google. If they shouldn't, compare the pages and their canonical tags. The live test shows what Google gets today, but it can't tell you which page Google will choose |
| Server error (5xx) | Your server failed when Google asked. Check the logs for that day |
| URL is unknown to Google | Google has never seen it. Is it in a sitemap that Google reads? |

Lots of pages should not be indexed, such as redirects, filters and thank you pages. So don't aim for 100%.

## What this can't tell you

This is what's in Google's index and not a test of the live page, so it can be weeks behind. It also only covers the pages you
checked. Being indexed doesn't mean a page ranks for anything.
