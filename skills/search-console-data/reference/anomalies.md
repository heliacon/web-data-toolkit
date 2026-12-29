# Known breaks in the Search Console series

Look here before you compare two periods, because a change can come from Google's own logging and not from your site.

## Confirmed by Google

These are from Google's [Data anomalies in Search Console](https://support.google.com/webmasters/answer/6211453), read on 18 Dec 2026. It only keeps
recent entries, so have a look there for anything newer.

| Dates | What it affects | What happened | What to do when you compare |
|---|---|---|---|
| 13 May 2025 - 27 Apr 2026 | Performance | Logging error. Impressions misreported. Posted 3 Apr 2026, resolved | You can compare clicks across this window but not impressions, CTR or average position |
| 28 Feb and 1 Mar 2026 | Bulk export | Both days missing for some properties. Google says the data will not be recovered | Check whether you have both days before you work out anything per day |
| 16 - 27 Apr 2026 | Search appearance | Logging error. No impressions or clicks for Job listing and Job details | Leave these appearance types out for those dates |
| 7 - 8 May 2026 | Discover | Logging error. Discover clicks and impressions decreased | Leave these days out of Discover comparisons |
| 7 May 2026 onwards | Performance and rich result reports, FAQ rich results | FAQ rich results no longer appear in Google Search | Don't read a fall in FAQ impressions after this date as something you did |
| 21 May 2026 | Discover | Logging error. Discover clicks and impressions decreased | Leave this day out of Discover comparisons |
| 24 Jun 2026 | Discover, Generative AI in Discover | Logging error. Discover clicks and impressions decreased. Generative AI impressions decreased | Leave this day out of Discover comparisons |
| 13 Aug 2026 | Discover, Generative AI in Discover | Logging error. Discover clicks and impressions decreased. Generative AI impressions decreased | Leave this day out of Discover comparisons |
| 13 - 17 Aug 2026 | Generative AI in Search | Logging error. Generative AI impressions decreased. Google restored the data on 21 Aug | Re-import these days if pulled before 21 Aug 2026 |
| 9 - 11 Nov 2026 | Generative AI in Search | Logging error. Generative AI impressions decreased | Leave these days out of AI comparisons |
| 5 Dec 2026 onwards | Performance, branded filter | Branded query classification made more precise. Branded clicks and impressions can fall | Affects Search Console's own branded filter only, not this toolkit's brand pattern |

Google says the logging errors only affected the data and Search itself was fine.

## Reported by industry, not confirmed by Google

| Dates | What it affects | What happened | What to do when you compare |
|---|---|---|---|
| Mid September 2025 | Impressions and average position, mainly on desktop | Google stopped honouring the `num=100` results parameter. Industry analyses report fewer impressions with a better average position and think that impressions from rank trackers left the data. Google has not confirmed it. Search Engine Land has [the coverage](https://searchengineland.com/google-num100-impact-data-462231) | Don't compare impressions or average position from before mid September 2025 with anything later |

## Site changes

You'll have breaks of your own too, like a migration, a change in status codes, removed pages or new tracking. Add them to
`site_events` or `known_breaks` in the config and mention them next to any trend that crosses one.
