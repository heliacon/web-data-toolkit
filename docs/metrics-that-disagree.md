# Why are impressions up but clicks down?

New searches at position 16 can raise your impressions and lower your average CTR without costing you a click. So compare the searches
you had in both periods first and keep the new and lost ones apart.

## Get the explanation

```
python3 -m toolkit.run ask explain_metrics \
  --start 2026-11-02 --end 2026-11-29
```

Add `--compare yoy` if you want to compare with the same weeks last year. It starts with a summary, and this one is from the sample data:

> - Clicks fell from 1,291 to 1,060 a day.
> - That's more than normal day-to-day variation.
> - Impressions rose and clicks fell.
> - The largest part of the change in clicks is the click rate at the same place (-270.4 a day, when the whole change is -231.2).
> - Clicks fell on phone and rose on desktop.

It tests the change first. If your clicks moved by no more than they normally do, and phone and desktop didn't go different ways,
then it says so and stops there.

## The patterns it looks for

| Pattern | What could be behind it |
|---|---|
| Impressions rose and clicks fell | New searches that hardly bring clicks, plus something else that lost them |
| The average position improved and clicks fell | Low ranking searches that stopped showing you, which pulls the average up |
| The average position got worse and clicks rose | New searches further down the page, on top of the ones you had |
| CTR improved and clicks fell | Impressions that never got many clicks have gone |
| The average position held and clicks fell | The same searches shown less often, or clicked less often where they were |
| Clicks fell on one device and not on the other | Something that only changed on phones, or only on desktop |

## Read the evidence

Each explanation comes with the part of the change it accounts for. A part that goes the same way as the change is evidence for
it. One that goes the other way, or is under 10% of the change, is evidence against it. The ones it rules out are listed too, so you
can see what it looked at.

| Explanation | For | Against |
|---|---|---|
| The click rate changed at the same place | -270.4 clicks a day | |
| Different searches: 36 new and 0 lost | +7,283 impressions a day | +42.6 clicks a day |

In the sample, the new searches brought all the extra impressions and 42.6 clicks a day. The clicks were lost on searches the site
already had, at the places it already had.

Each search is compared with itself on the same device and in the same country. If Google only starts showing it to other people, say
in a country where hardly anyone clicks, then that's listed as a shift between devices or countries and not as a lower click rate.

The parts are arithmetic and they add up to the whole change. They can tell you where to look but they don't prove why it
happened.

## See what each group did

The report behind it gives you the clicks, impressions, CTR and position of each group of searches, then the same by device and by
country:

```
python3 -m toolkit.run run query_cohorts \
  --start 2026-11-02 --end 2026-11-29
```

Sample output:

| level | state | items | clicks_change_per_day | impressions_change_per_day |
|---|---|---|---|---|
| site | all | 85 | -231.25 | 7264.7 |
| site | both, same place | 49 | -273.89 | -17.9 |
| site | new | 36 | 42.64 | 7282.6 |

`both, higher` and `both, lower` are searches that moved by half a place or more, and `lost` had impressions in the earlier
period only. The sample has none of those.

## When only one device falls

Phones and desktops show up for different searches, so comparing their averages can mislead you. This only uses the searches and
pages that both of them had in both periods:

```
python3 -m toolkit.run run same_on_devices \
  --start 2026-11-02 --end 2026-11-29
```

Sample output:

| value | ctr_prev | ctr_now | position_prev | position_now |
|---|---|---|---|---|
| MOBILE | 0.072 | 0.0473 | 5.15 | 5.17 |
| DESKTOP | 0.0721 | 0.0712 | 5.16 | 5.16 |

The places are the same on both, but the phone CTR fell by a third. So I'd search for a few of them on a phone and look at what's
above the result.

## When only one country falls

Phones in one country can fall while everything else is fine, and the total hides it. This checks every device and country on the searches it had in both periods:

```
python3 -m toolkit.run run where_it_changed \
  --start 2026-11-02 --end 2026-11-29
```

You get the change for each one, how much of it is from the same searches and `on_the_same_searches`, which says what moved clicks most: impressions, position or
click rate. That's worked out search by search. In the sample data, phones in the USA lost 30.2% of their clicks through a lower position and no other pair of a country and a device moved by more than 2%.

<details markdown="1"><summary>Use sample data</summary>

The results on this page are from a made-up site, so don't read them as a benchmark. These commands create it on your computer and
give you the same ones:

```
python3 site/showcase.py demo/shop
python3 -m toolkit.run ask explain_metrics \
  --start 2026-11-02 --end 2026-11-29 \
  --config demo/shop/mixed.json
python3 -m toolkit.run run query_cohorts \
  --start 2026-11-02 --end 2026-11-29 \
  --config demo/shop/mixed.json
python3 -m toolkit.run run same_on_devices \
  --start 2026-11-02 --end 2026-11-29 \
  --config demo/shop/mixed.json
python3 -m toolkit.run run where_it_changed \
  --start 2026-11-02 --end 2026-11-29 \
  --config demo/shop/trends.json
```

</details>

## If it doesn't work

| What it says | What to do |
|---|---|
| `The numbers don't disagree` | Clicks changed and none of the six patterns fits. Use `ask traffic_change` to see what's behind it |
| `nothing for the other numbers to disagree with` | Your clicks didn't change by more than normal. Try a longer period if you think there's a slow change |
| `fewer than 7 days with data` | It needs at least a week in both periods, and four weeks is better |
| `don't have the same weekdays` | A period with an extra weekend has a lower average even if nothing changed. It happens a lot with calendar months. Run it again with the dates or the `--exclude` it suggests |
| `which these days can't tell from chance` | The position moved, but not by more than chance could. Try a longer period |
| `Known break` | Google counted something differently in your dates, so look at [what you can still compare](../skills/search-console-data/reference/anomalies.md) first. What the break affects isn't used as evidence |
| `Odd days in these dates` | Run it again with the `--exclude` it gives you and see if you get the same answer |

## What this can't tell you

It can't see how many people searched. If the same searches were shown less often then that's either fewer people looking or
Google showing you less, and [Google Trends](https://trends.google.com/trends/) is the place to check. It can't see the results page either, so a
new AI Overview and a worse title both look like a lower click rate at the same place.

A rare search can come and go by chance. It can also turn up as new or lost because Google
[started or stopped naming it](anonymised-queries.md). Discover and Google News have no queries or positions, so there it follows
pages and leaves the position out.
