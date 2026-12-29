# Tools for Search Console files

Each tool needs one kind of file and tells you when yours can't answer the question. The files are read in your browser and never sent anywhere.

| Tool | The file it needs | Is it in the Search Console download? |
|---|---|---|
| Traffic drop and Google updates | Days | Yes, `Chart.csv` or `Dates.csv` |
| Competing pages | Search and page on the same row | No |
| Content decay | Page and date on the same row | No |
| Seasonal trend | Two full years of days | No, it only goes back 16 months |
| Migration | Pages from before and after, and your list of moves | Yes, `Pages.csv` twice |

For the ones that say no, the [toolkit](../../docs/quick-start.md) can pull the data and answer the question itself.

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

Several old pages can go to one new page. Put each on its own line.

<div data-tool="migration"></div>

## Where to go next

These read one file at a time. The toolkit has the whole history, so it can follow [swapping pages](../../docs/keyword-cannibalisation.md),
[fading pages](../../docs/content-decay.md) and [a traffic drop](../../docs/tutorial.md) from week to week.
