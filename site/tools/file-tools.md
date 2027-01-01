# Search Console file tools

The files are read in your browser and never sent anywhere. Choose a tool to see which columns you need.

<div class="tool-list" markdown="1">

- [Traffic drop](#traffic-drop)
- [Google updates](#google-updates-on-your-chart)
- [Competing pages](#competing-pages)
- [Content decay](#content-decay)
- [Seasonal trend](#seasonal-trend)
- [Migration](#migration)

</div>

## Traffic drop

Compares your latest weeks with the ones before. It needs `Chart.csv` or `Dates.csv` from a Search Console download, or the whole ZIP. The first row looks like `Date,Clicks,Impressions,CTR,Position`.

<div data-tool="drop"></div>

## Google updates on your chart

Puts the dates of Google's updates on your clicks by day. It needs `Chart.csv` or `Dates.csv` from a Search Console download, or the whole ZIP. The first row looks like `Date,Clicks,Impressions,CTR,Position`.

<div data-tool="updates"></div>

## Competing pages

Finds searches that show more than one of your pages. It needs the search and the page on the same row, which the download doesn't have and the [toolkit](../../docs/quick-start.md) can pull. The first row looks like `query,page,clicks,impressions,position`.

<div data-tool="competing"></div>

## Content decay

Finds pages below their peak: the best three four-week blocks in a row of each page against the latest three. It needs six blocks, with the page and the date on the same row, which the download doesn't have and the [toolkit](../../docs/quick-start.md) can pull. The first row looks like `page,date,clicks,impressions`.

<div data-tool="decay"></div>

## Seasonal trend

Compares the months of one year with the same months of the next. It needs two complete years of daily data, with a first row like `date,clicks,impressions`. Search Console keeps about 16 months, so a new pull can't give you this. It has to come from a bulk export or a pull that
has been running for long enough.

<div data-tool="seasons"></div>

## Migration

Compares pages before and after they moved. It needs two `Pages.csv` files, one from before the move and one from after, and your own list of old and new addresses. The first row of the files looks like `Top pages,Clicks,Impressions,CTR,Position`.

Several old pages can go to one new page. Put each on its own line, with both full addresses.

You get two shares of the clicks a day from before. **Moved** is what the new page has now. **Kept** adds what the old pages still get, and it's the one the
[migration report](../../docs/site-migration.md) counts.

<div data-tool="migration"></div>

## Where to go next

With saved weekly data, you can track page changes over time: [swapping pages](../../docs/keyword-cannibalisation.md),
[fading pages](../../docs/content-decay.md) and [a traffic drop](../../docs/tutorial.md).
