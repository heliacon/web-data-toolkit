# Tools for Search Console files

The files are read in your browser and never sent anywhere. Each tool tells you when yours can't answer the question.

**From a Search Console download**

- [Traffic drop](#traffic-drop) and [Google updates](#google-updates-on-your-chart): `Chart.csv` or `Dates.csv`.

**Two exports plus your URL map**

- [Migration](#migration): two `Pages.csv` files, one from before the move and one from after, and your own list of old and new addresses.

**From a file with the fields together**, which the download doesn't have and the [toolkit](../../docs/quick-start.md) can pull:

- [Competing pages](#competing-pages): the search and the page on the same row.
- [Content decay](#content-decay): the page and the date on the same row.

**From stored history**

- [Seasonal trend](#seasonal-trend): two complete years of daily data. Search Console keeps about 16 months, so a new pull can't give you this. It has to come from a bulk export or a pull that
  has been running for long enough.

## Traffic drop

<div data-tool="drop"></div>

## Google updates on your chart

<div data-tool="updates"></div>

## Competing pages

<div data-tool="competing"></div>

## Content decay

<div data-tool="decay"></div>

## Seasonal trend

<div data-tool="seasons"></div>

## Migration

Several old pages can go to one new page. Put each on its own line, with both full addresses.

You get two shares of the clicks a day from before. **Moved to the new address** is what the new page has now. **Kept at both addresses** adds what the old pages still get. The
[migration report](../../docs/site-migration.md) counts the second one.

<div data-tool="migration"></div>

## Where to go next

The toolkit has the whole history, so it can follow [swapping pages](../../docs/keyword-cannibalisation.md),
[fading pages](../../docs/content-decay.md) and [a traffic drop](../../docs/tutorial.md) from week to week.
