# Join your own page data to Search Console

Put what you know about each page next to its clicks from Google, such as its template, its word count or its sales. You need a CSV file with a
column of page addresses from your crawler, CMS, analytics or shop.

## Add your file

Point the config at the file and name the column with the address:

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

The path starts from the toolkit's folder. Leave out `columns` to get all of them.

## See everything about each page

This gives you one row for each page:

```
python3 -m toolkit.run pages \
  --start 2026-11-02 --end 2026-11-29
```

`result.csv` has the page's Search Console figures, its segment, your own columns like `crawl.words` and the group it's in
for each test, like `test.titles`. To compare pages by any of those, add `--by`:

```
python3 -m toolkit.run pages --by crawl.words \
  --start 2026-11-02 --end 2026-11-29
```

A column of numbers is put into four bands, so you can see whether long pages get a better CTR or whether the ones with no
internal links are losing impressions. That shows you the two go together but it doesn't prove that one causes the other.

## Google Analytics: which pages bring sales?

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

## Matching addresses

Different tools write the same address in different ways, so both sides are turned into a `url_key` first. It drops `http` or
`https`, the `#fragment` and the slash at the end and puts the host in lower case. The path, its capitals, the query string
and `www` stay because those can be different pages.

Use `url_key` if you're joining in a spreadsheet or a database yourself. It tells you how many pages matched and it stops if a file
has two different rows for the same page.

## If it doesn't work

| What it says | What to do |
|---|---|
| `have more than one row with different values` | Your file has the same page twice with different values. Keep one row for each page |
| `to group by (columns:` | The column name is wrong. The message lists the ones you can use |

<details markdown="1"><summary>Use sample data</summary>

These commands create a made-up site with a crawl file and join the two:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run pages --by crawl.words \
  --start 2026-11-02 --end 2026-11-29 \
  --config demo/shop/titles.json
```

</details>
