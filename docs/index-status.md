# Check index status in bulk with the URL Inspection API

Ask Google which of your pages are indexed and check your sitemaps at the same time. One run asks about 200 pages. You get what Google has in
its index, which can be weeks behind the live page, so look at the date of the last crawl before you change anything.

## Run the check

Set up the [API pull](quick-start.md#connect-with-the-api) first because this uses the same property, credentials and
database. Then run:

```
source .venv/bin/activate
cd GSC-setup
python basic_index_check.py
cd ..
```

It starts with the sitemaps you've submitted and lists their errors and when Google last read them. Then it opens each one to
check it isn't missing or broken and prints what it found.

After that it asks Google about 200 pages. Half of them are the ones with the most impressions and the other half are pages
in your sitemap that nobody sees.

Google allows 2,000 pages a day for each property and you can raise `MAX_PAGES` at the top of the script to use more of it.
Pages checked in the last 28 days are skipped, so you can run it every day until you've done the whole site. If Google
refuses, it stops and keeps what it has.

## See what's wrong

Once the check has run, this shows you the pages with a problem. It only knows the pages you've checked, which is about 200 for each run: half are the ones with the most impressions
and half are in your sitemap and nobody sees them. So it's a sample until you've checked the whole site, and each answer is from the day of that check:

```
python3 -m toolkit.run run index_status \
  --start 2026-11-02 --end 2026-11-29
```

Sample output:

| `key` | `problem` | `clicks` | `state` |
|---|---|---|---|
| https://www.example.com/guides/pack-midge-net/ | Google chose another page | 141 | Duplicate, Google chose different canonical than user |
| https://www.example.com/guides/pitching-in-wind/ | not indexed | 0 | Crawled - currently not indexed |
| https://www.example.com/guides/solo-camping/ | not indexed | 0 | Discovered - currently not indexed |
| https://www.example.com/shop/roof-boxes/ | not indexed | 0 | Server error (5xx) |
| https://www.example.com/shop/trail-shoes-old/ | Google chose another page | 0 | Page with redirect |

The dates only apply to the clicks and impressions, so you can see which of these pages still get traffic. The full result
also has a row for each state, both canonicals and when Google last crawled the page.

| `problem` | What it means |
|---|---|
| `not indexed` | Google doesn't have it in the index and `state` says why |
| `its canonical is another page` | Your page named a different address when Google last read it. Look at the page again, because it might be right today and have been wrong on the day Google came |
| `Google chose another page` | Google thinks it's a copy of another page or it was redirected there |

## See what changed between checks

Each check is kept, so if you run the script every week you can see which pages dropped out of the index and which came in:

```
python3 -m toolkit.run run index_changes \
  --start 2026-11-02 --end 2026-11-29
```

Sample output:

| what | page | clicks | state_now | days_least | days_most |
|---|---|---|---|---|---|
| dropped out | https://www.example.com/guides/pack-midge-net/ | 141 | Duplicate, Google chose different canonical than user |  |  |
| dropped out | https://www.example.com/shop/trail-shoes-old/ | 0 | Page with redirect |  |  |
| came in | https://www.example.com/guides/clean-tent-peg/ | 531 | Submitted and indexed | 20 | 50 |

It compares the last check before your dates with the latest one, up to a week after them. `days_least` and `days_most` are how long the page took
to get in after it was first in your sitemap. The real number is somewhere between them, because it's only known at each check.

It also lists pages that are indexed and had no clicks.

## Compare your sitemap with what Google shows

```
python3 -m toolkit.run run sitemap_gaps \
  --start 2026-11-02 --end 2026-11-29
```

Sample output:

| what | page | clicks | state |
|---|---|---|---|
| shown, not in the sitemap | https://www.example.com/shop/cool-box/ | 1778 | Submitted and indexed |
| in the sitemap, not shown | https://www.example.com/shop/roof-boxes/ | 0 | Server error (5xx) |

Add the pages that are missing from your sitemap if you want them in Google. The ones that weren't shown can still be in the index.

## What each state means

| `state` | What to do |
|---|---|
| Submitted and indexed | Nothing |
| Discovered - currently not indexed | Google knows the address but hasn't crawled it, often because it didn't want to overload your site. Check that your server is fast and link to the page from pages that get crawled |
| Crawled - currently not indexed | Google read it and left it out, so check whether it's thin or too close to another page |
| Duplicate, Google chose different canonical than user | Two pages look the same to Google. If they shouldn't, compare the pages and their canonical tags. The live test shows what Google gets today, but it can't tell you which page Google will choose |
| Server error (5xx) | Your server failed when Google asked, so check the logs for that day |
| URL is unknown to Google | Google has never seen it, so check that it's in a sitemap Google reads |

Don't aim for 100%, because redirects, filters, thank you pages and others like them shouldn't be indexed.

<details markdown="1"><summary>Use sample data</summary>

The results on this page are from a made-up site. These commands create it on your computer and give you the same ones:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run run index_status \
  --start 2026-11-02 --end 2026-11-29 \
  --config demo/shop/growth.json
python3 -m toolkit.run run index_changes \
  --start 2026-11-02 --end 2026-11-29 \
  --config demo/shop/growth.json
python3 -m toolkit.run run sitemap_gaps \
  --start 2026-11-02 --end 2026-11-29 \
  --config demo/shop/growth.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `Google refused the request` | You've used up the day's checks or your login can't see this property. Run it again tomorrow and it carries on from where it stopped. If it stops straight away, check the property in your settings |
| `No sitemaps in Search Console` | Submit one in Search Console or put its address in `EXTRA_SITEMAPS` |
| `COULD NOT READ` | The script couldn't open that sitemap. Try its address in a browser |
| `no pages checked for this property` | Run `basic_index_check.py` first |
| `of them have one check only` | Run the script again in a week, because one check can't show a change |

## What this can't tell you

It only covers the pages you checked and being
indexed doesn't mean a page ranks for anything.
