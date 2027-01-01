## What the toolkit found

The sample is a camping shop with made-up data. It lost {{fall}} of its Google clicks in November:

- **The guides lost {{guides}} clicks a day** while the shop pages gained {{shop}}.
- **CTR fell by {{ctr}} points** and the mix of search positions accounts for {{ranking}} of them. Next, see which searches changed position and which gained or lost impressions.
- **One busy day made it look worse.** Without the {{odd_clicks}} clicks on {{odd_day}} the fall is {{fall_without}}.
- **A Google core update started on {{update}}**, so the dates overlap. That doesn't prove it was the cause.

**What to work on first:** its page for {{next_page}}, at position {{next_position}}. These are the figures for {{days}} days:

- **Now:** {{next_clicks}} clicks from {{next_shown}} impressions.
- **Compared with:** a click rate of {{next_rate}}, which is what the shop's own searches get around position {{next_aim}}.
- **Estimate:** about {{next_would}} clicks at that rate.

 [How that list works](../docs/pages-to-work-on.md)

## Run it on your computer

You need Python 3.10 or later. This makes the same sample data and gives you the numbers above:

```
git clone --branch v1.5.1 https://github.com/heliacon/web-data-toolkit.git
cd web-data-toolkit
python3 site/showcase.py demo/shop
python3 -m toolkit.run ask traffic_change \
  --start {{start}} --end {{end}} \
  --config demo/shop/config.json
python3 -m toolkit.run dashboard --serve --config demo/shop/config.json
```

The last command prints an address to open in your browser. For your own data, [connect your property](../docs/quick-start.md#connect-with-the-api) and leave out `--config`.
