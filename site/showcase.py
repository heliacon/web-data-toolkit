"""A made-up outdoor shop with enough pages and queries to show what the dashboard and the reports look like.

The tutorial uses toolkit/demo.py instead: two pages and round numbers that can be checked by hand. Nothing here is
from a real site. The numbers come from a fixed seed, so each build gives the same pictures.

What happens in the data, in November 2026: the guides lose places, the tents page gains and one day in October has
a burst of visits to one article. From 18 May 2026 a growing share of the impressions comes from AI answers."""
import datetime as dt
import json
import math
import pathlib
import random
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from toolkit import demo  # noqa: E402

SITE, HOST = "sc-domain:example.com", "www.example.com"
FIRST, LAST = dt.date(2025, 9, 1), dt.date(2026, 11, 30)
BURST = dt.date(2026, 10, 21)
GUIDES_FALL, TENTS_CLIMB = dt.date(2026, 11, 10), dt.date(2026, 11, 1)
AI_FIRST, AI_ERROR = dt.date(2026, 5, 18), ("2026-11-09", "2026-11-11")           # AI figures start, and the days Google under-counted them
# The periods the website asks about. The shop has the same month and autumn as the tutorial's data
MONTH, AUTUMN = demo.MONTH, demo.AUTUMN
SINCE_AI, LAST_28 = (AI_FIRST.isoformat(), "2026-11-29"), ("2026-11-02", "2026-11-29")      # these end on a Sunday, so every week is whole
PERIOD = ["--start", MONTH[0], "--end", MONTH[1]]
# path: [(query, impressions on a normal day, average position)]
PAGES = {
    "/": [("fernway", 420, 1.1), ("fernway outdoor", 160, 1.0), ("fernway sale", 70, 1.3)],
    "/shop/tents/": [("2 person tent", 900, 6.4), ("lightweight tent", 640, 7.1), ("backpacking tent", 520, 8.3)],
    "/shop/sleeping-bags/": [("down sleeping bag", 480, 5.2), ("3 season sleeping bag", 390, 6.0), ("sleeping bag sale", 210, 9.1)],
    "/shop/walking-boots/": [("waterproof walking boots", 820, 9.2), ("wide fit walking boots", 460, 5.8), ("leather walking boots", 380, 7.7)],
    "/shop/rucksacks/": [("40l rucksack", 410, 4.9), ("hiking rucksack", 700, 11.6), ("waterproof rucksack", 350, 8.8)],
    "/shop/stoves/": [("camping stove", 980, 13.5), ("lightweight gas stove", 260, 5.1)],
    "/shop/waterproof-jackets/": [("waterproof jacket", 1100, 15.2), ("lightweight waterproof jacket", 420, 8.0)],
    "/guides/how-to-choose-a-tent/": [("how to choose a tent", 620, 3.1), ("tent size guide", 480, 3.6), ("what size tent do i need", 390, 2.9)],
    "/guides/sleeping-bag-ratings/": [("sleeping bag temperature ratings", 540, 2.8), ("sleeping bag comfort rating", 360, 3.2)],
    "/guides/how-to-waterproof-boots/": [("how to waterproof boots", 700, 3.4), ("can you wax gore tex boots", 280, 2.6)],
    "/guides/wild-camping-scotland/": [("wild camping scotland", 850, 4.2), ("where can you wild camp in scotland", 430, 3.5)],
    "/guides/packing-list/": [("camping packing list", 760, 5.0), ("backpacking checklist", 340, 4.4)],
    "/guides/how-to-wash-a-down-jacket/": [("how to wash a down jacket", 590, 3.0), ("washing a down jacket", 310, 3.7)],
    "/help/returns/": [("fernway returns", 60, 1.2)],
    "/help/delivery/": [("fernway delivery", 45, 1.3)],
}
CTR = [.31, .16, .105, .075, .055, .042, .032, .026, .021, .018]         # by position 1 to 10, invented
WEEKDAY = [1.02, .98, .96, .97, .95, 1.06, 1.12]


def click_rate(position):
    low = int(position)
    if low >= len(CTR):
        return .008
    high = CTR[low] if low < len(CTR) else .008
    return CTR[low - 1] + (high - CTR[low - 1]) * (position - low)


def place(path, position, day):
    """Guides fall from 10 November over a week. The tents page climbs from 1 November over three weeks."""
    if path.startswith("/guides/"):
        return position + 2.4 * min(max((day - GUIDES_FALL).days, 0) / 7, 1)
    if path == "/shop/tents/":
        return position - 2.6 * min(max((day - TENTS_CLIMB).days, 0) / 21, 1)
    return position


def add_day(db, rng, day, pages, kind="WEB"):
    """One day of rows for {path: [(query, impressions, position)]} in both tables."""
    n = (day - FIRST).days
    mood = WEEKDAY[day.weekday()] * rng.gauss(1, .035) * (1 + .00025 * n)
    for page, queries in pages.items():
        for query, volume, base in queries:
            burst = 9 if day == BURST and page == "/guides/wild-camping-scotland/" else 1
            position = max(1.0, place(page, base, day) + rng.gauss(0, .12))
            for device, share, lift in (("MOBILE", .64, 1.0), ("DESKTOP", .31, 1.08), ("TABLET", .05, .95)):
                for country, part in (("gbr", .82), ("irl", .11), ("usa", .07)):
                    shown = round(volume * share * part * mood * burst * rng.gauss(1, .06))
                    if shown < 1:
                        continue
                    expected = shown * click_rate(position) * lift
                    clicks = min(shown, max(0, round(rng.gauss(expected, expected ** .5 * .6))))
                    # the export stores the sum of positions counted from 0, and none for Discover
                    row = (shown, clicks, None if kind == "DISCOVER" else round((position - 1) * shown, 2))
                    db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                               (day.isoformat(), SITE, f"https://{HOST}{page}", query, 0, 0, country, kind, device, *row))
                    # by property, two pages in one web result are one impression, but both clicks count
                    more = "impressions + excluded.impressions" if kind == "DISCOVER" else "impressions"
                    db.execute("INSERT INTO searchdata_site_impression VALUES (?,?,?,?,?,?,?,?,?,?) "
                               f"ON CONFLICT DO UPDATE SET clicks = clicks + excluded.clicks, impressions = {more}",
                               (day.isoformat(), SITE, query, 0, country, kind, device, *row))


def add_ai(db):
    """Google's AI figures for the shop: a share of each page's web impressions that grows most for the guides. It has
    its own random numbers, so the rest of the shop does not change."""
    rng, start = random.Random(20260518), AI_FIRST
    db.executescript(demo.schema("basic_ai_pull.py"))
    ai = {}
    for day, url, country, device, shown, clicks in db.execute(
            "SELECT data_date, url, country, device, SUM(impressions), SUM(clicks) FROM searchdata_url_impression "
            "WHERE search_type = 'WEB' AND data_date >= ? GROUP BY 1, 2, 3, 4 ORDER BY 1, 2, 3, 4", (start.isoformat(),)).fetchall():
        grown = (dt.date.fromisoformat(day) - start).days / (LAST - start).days
        low, high = (.07, .24) if "/guides/" in url else (.02, .05) if "/shop/" in url else (.005, .01)
        share = (low + (high - low) * grown) * max(rng.gauss(1, .08), 0) * (.4 if AI_ERROR[0] <= day <= AI_ERROR[1] else 1)
        seen = min(shown, round(shown * share + rng.random() - .5))
        clicked = min(clicks, seen, round(seen * clicks / shown * .45 + rng.random() - .5)) if seen > 0 else 0
        for key in (("total", ""), ("page", url), ("country", country), ("device", device)):
            totals = ai.setdefault((day, *key), [0, 0])
            totals[0] += max(clicked, 0)
            totals[1] += max(seen, 0)
    for dimension, table, column in (("total", "site", "''"), ("country", "site", "country"), ("device", "site", "device"), ("page", "url", "url")):
        for day, value, clicks, shown in db.execute(f"SELECT data_date, {column}, SUM(clicks), SUM(impressions) FROM searchdata_{table}_impression "
                                                    "WHERE search_type = 'WEB' AND data_date >= ? GROUP BY 1, 2", (start.isoformat(),)).fetchall():
            db.execute("INSERT INTO ai_search_daily VALUES (?,?,?,?,?,?,?,?,?)", (day, SITE, "WEB", dimension, value, *ai.get((day, dimension, value), (0, 0)), clicks, shown))


def make(path):
    rng, db = random.Random(20261130), sqlite3.connect(path)
    db.executescript(demo.schema())
    for n in range((LAST - FIRST).days + 1):
        add_day(db, rng, FIRST + dt.timedelta(days=n), PAGES)
    add_ai(db)
    db.commit()
    db.close()


# Only for the report pages: rows that a report about new pages, shared queries or Discover needs before it has anything to show.
# path, query, impressions on a normal day, average position, first day, last day, search type
HISTORY = dt.date(2024, 1, 1)
EXTRAS = [
    ("/guides/camping-with-kids/", "camping with kids", 260, 6.2, "2024-03-04", None, "WEB"),
    ("/guides/camping-with-kids/", "first camping trip checklist", 120, 7.4, "2024-05-20", None, "WEB"),
    ("/guides/packing-list/", "festival packing list", 210, 8.1, "2024-06-03", None, "WEB"),
    ("/guides/sleeping-bag-ratings/", "tog rating sleeping bag", 160, 6.6, "2024-10-07", None, "WEB"),
    ("/guides/winter-camping/", "winter camping tips", 340, 12.4, "2024-11-04", None, "WEB"),
    ("/guides/winter-camping/", "camping in snow", 190, 14.1, "2025-01-13", None, "WEB"),
    ("/shop/headtorches/", "head torch", 420, 16.3, "2025-03-10", None, "WEB"),
    ("/shop/headtorches/", "rechargeable head torch", 240, 9.4, "2025-06-09", None, "WEB"),
    ("/guides/how-to-choose-a-tent/", "lightweight tent", 230, 13.2, "2025-09-15", None, "WEB"),
    ("/guides/wild-camping-scotland/", "camping stove", 150, 17.8, "2026-02-02", None, "WEB"),
    ("/shop/clearance/", "cheap camping gear", 300, 8.9, "2025-11-03", "2026-08-23", "WEB"),
    ("/guides/summer-tent-heat/", "how to keep a tent cool", 280, 5.7, "2026-04-06", "2026-08-30", "WEB"),
    ("/guides/tent-repair/", "how to repair a tent", 310, 5.1, "2026-09-07", None, "WEB"),
    ("/shop/down-jackets/", "packable down jacket", 260, 8.6, "2026-09-14", None, "WEB"),
    ("/shop/tents/", "2 person tent", 240, 9.0, "2024-01-01", None, "IMAGE"),
    ("/guides/wild-camping-scotland/", "", 900, 6.0, "2024-01-01", None, "DISCOVER"),
    ("/guides/packing-list/", "", 520, 7.0, "2024-01-01", None, "DISCOVER"),
    ("/guides/winter-camping/", "", 350, 7.0, "2024-11-04", None, "DISCOVER"),
]


def history(folder):
    """The same shop from January 2024 and with EXTRAS, for the examples on the report pages. Returns its config."""
    out = pathlib.Path(folder).resolve()
    out.mkdir(parents=True, exist_ok=True)
    make(out / "history.db")
    db, early, more = sqlite3.connect(out / "history.db"), random.Random(20240101), random.Random(20240102)
    for n in range((LAST - HISTORY).days + 1):
        day = HISTORY + dt.timedelta(days=n)
        if day < FIRST:
            add_day(db, early, day, PAGES)
        for path, query, volume, position, first, last, kind in EXTRAS:
            if first <= day.isoformat() <= (last or "9999"):
                add_day(db, more, day, {path: [(query, volume, position)]}, kind)
    db.commit()
    db.close()
    cfg = config(out / "history.db")
    (out / "config.json").write_text(json.dumps(cfg, indent=2) + "\n")
    return cfg


TEST_START = dt.date(2026, 10, 5)


def make_test(folder):
    """80 made-up product pages for the page test guide, with a crawl file to join. From 5 October 2026 the pages with
    the new title get 25% more clicks from the same impressions. Nothing else changes, so the right answer is known."""
    out, rng = pathlib.Path(folder).resolve(), random.Random(20261005)
    (out / "titles.db").unlink(missing_ok=True)
    db, lines = sqlite3.connect(out / "titles.db"), ["address,title_version,words"]
    orders, luck = ["date,url,conversions,revenue"], random.Random(20261006)            # 4 orders for 100 clicks on every page, before and after
    db.executescript(demo.schema())
    for number in range(80):
        new, volume, rate = number % 2 == 1, rng.uniform(150, 900), rng.uniform(.02, .05)
        path = f"/shop/item-{number + 1:02d}/"
        lines.append(f"http://{HOST.upper()}{path.rstrip('/')},{'new' if new else 'old'},{rng.randint(80, 900)}")
        for n in range(168):
            day = TEST_START + dt.timedelta(days=n - 112)
            shown = round(volume * WEEKDAY[day.weekday()] * (1 - .0015 * n) * rng.gauss(1, .08))
            expected = shown * rate * (1.25 if new and day >= TEST_START else 1)
            clicks = min(shown, max(0, round(rng.gauss(expected, expected ** .5))))
            row = (shown, clicks, round(4.5 * shown, 2))
            sold = sum(luck.random() < .04 for _ in range(clicks))
            if sold:
                orders.append(f"{day},{path},{sold},{sold * 30}")
            db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (day.isoformat(), SITE, f"https://{HOST}{path}", f"item {number + 1}", 0, 0, "gbr", "WEB", "MOBILE", *row))
            db.execute("INSERT INTO searchdata_site_impression VALUES (?,?,?,?,?,?,?,?,?,?)", (day.isoformat(), SITE, f"item {number + 1}", 0, "gbr", "WEB", "MOBILE", *row))
    db.commit()
    db.close()
    (out / "crawl.csv").write_text("\n".join(lines) + "\n")
    (out / "orders.csv").write_text("\n".join(orders) + "\n")
    cfg = config(out / "titles.db")
    cfg["files"] = {"outcomes": str(out / "orders.csv")}
    cfg["page_data"] = [{"name": "crawl", "file": str(out / "crawl.csv"), "url": "address"}]
    cfg["tests"] = [{"name": "titles", "start": TEST_START.isoformat(), "control": "old",
                     "groups": {version: {"column": "crawl.title_version", "equals": version} for version in ("old", "new")}}]
    (out / "titles.json").write_text(json.dumps(cfg, indent=2) + "\n")


GROWTH_FIRST, GROWTH_LAST = dt.date(2025, 8, 4), dt.date(2026, 11, 29)
KIT = ("tent peg", "sleeping mat", "camping lantern", "dry bag", "walking pole", "gaiter", "bivvy bag", "tarp", "water filter", "camping stool", "base layer", "hiking sock",
       "fleece jacket", "cool box", "camping table", "headtorch", "compass", "first aid kit", "midge net", "camping pillow", "fire pit", "hammock", "softshell jacket", "sun hat")
ADVICE = ("clean", "repair", "store", "choose", "pack")


def make_growth(folder):
    """16 months of a made-up site for the guides on click rate, fading pages, swapping pages, new pages and forecasts. The
    answers are built in: camp coffee gets a fifth of the clicks its position should bring, best tents 2025 fades from January,
    the knots guide loses its position on 6 July, keeping cool is only seasonal, two pages take turns for camping chair and
    40 guides are new between June and August."""
    out, rng = pathlib.Path(folder).resolve(), random.Random(20250804)
    (out / "growth.db").unlink(missing_ok=True)
    db = sqlite3.connect(out / "growth.db")
    db.executescript(demo.schema())
    for script in ("basic_totals.py", "basic_index_check.py"):
        db.executescript(demo.schema(script))
    slug = lambda text: text.replace(" ", "-")
    steady = [(f"/guides/{ADVICE[n % 5]}-{slug(item)}/", f"how to {ADVICE[n % 5]} a {item}", rng.uniform(80, 420), rng.uniform(1.5, 14)) for n, item in enumerate(KIT)]
    steady += [(f"/shop/{slug(item)}/", rng.choice(("best {}", "buy {}", "{} sale", "{}", "lightweight {}")).format(item), rng.uniform(100, 600), rng.uniform(2, 16)) for item in KIT]
    steady += [("/", "fernway", 260, 1.1), ("/guides/camp-coffee/", "how to make coffee when camping", 700, 2.1)]
    new = [(f"/guides/{advice}-{slug(item)}/", f"how to {advice} a {item}", rng.uniform(150, 500), dt.date(2026, 6, 1) + dt.timedelta(days=rng.randrange(90)))
           for n, item in enumerate(KIT) for advice in (ADVICE[(n + 1) % 5], ADVICE[(n + 2) % 5])][:40]
    for n in range((GROWTH_LAST - GROWTH_FIRST).days + 1):
        day = GROWTH_FIRST + dt.timedelta(days=n)
        summer = math.cos((day.timetuple().tm_yday - 200) / 365 * 2 * math.pi)         # 1 in July and -1 in January
        mood = WEEKDAY[day.weekday()] * (1 + .25 * summer)
        rows = [(path, query, volume, position, .2 if "coffee" in path else 1) for path, query, volume, position in steady]
        faded = .92 ** (max((day - dt.date(2026, 1, 5)).days, 0) / 28)
        rows += [("/guides/best-tents-2025/", "best tents 2025", 900 * faded, 3.2, 1), ("/guides/knots/", "knots for camping", 640, 3.1 if day < dt.date(2026, 7, 6) else 9.2, 1),
                 ("/guides/keeping-cool/", "how to keep a tent cool", 800 * max(.03, summer) ** 2, 3.0, 1)]
        turn = day >= dt.date(2026, 6, 1) and (day - dt.date(2026, 6, 1)).days // 21 % 2 == 0
        rows.append(("/guides/best-camping-chairs/", "camping chair", 420, 9.5, 1) if turn else ("/shop/camping-chairs/", "camping chair", 420, 6.2, 1))
        rows.append(("/shop/trail-shoes/" if day >= dt.date(2026, 8, 17) else "/shop/trail-shoes-old/", "trail running shoes", 380, 7.4, 1))
        for path, query, volume, first in new:
            if day >= first:
                grown = 1 - math.exp(-((day - first).days + 1) / 45)
                rows.append((path, query, volume * grown, 18 - 11 * grown, 1))
        clicks_all = shown_all = 0
        for path, query, volume, position, liked in rows:
            shown = round(volume * mood * rng.gauss(1, .07))
            if shown < 1:
                continue
            place_now = max(1.0, position + rng.gauss(0, .15))
            expected = shown * click_rate(place_now) * liked
            clicks = min(shown, max(0, round(rng.gauss(expected, expected ** .5 * .7))))
            clicks_all, shown_all = clicks_all + clicks, shown_all + shown
            row = (shown, clicks, round((place_now - 1) * shown, 2))
            db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (day.isoformat(), SITE, f"https://{HOST}{path}", query, 0, 0, "gbr", "WEB", "MOBILE", *row))
            db.execute("INSERT INTO searchdata_site_impression VALUES (?,?,?,?,?,?,?,?,?,?)", (day.isoformat(), SITE, query, 0, "gbr", "WEB", "MOBILE", *row))
        db.execute("INSERT INTO search_totals_daily VALUES (?,?,?,?,?,?)", (day.isoformat(), SITE, "WEB", round(clicks_all / rng.gauss(.62, .015)), round(shown_all / rng.gauss(.71, .015)), 7.4))
    good, checked = "Submitted and indexed", "2026-12-01T09:00:00+00:00"
    pages = [row[0] for row in db.execute("SELECT DISTINCT url FROM searchdata_url_impression ORDER BY url")]
    home, states = f"https://{HOST}", {}
    states[f"{home}/shop/trail-shoes-old/"] = ("NEUTRAL", "Page with redirect", "SUCCESSFUL", f"{home}/shop/trail-shoes/", None)
    states[f"{home}/guides/pack-midge-net/"] = ("NEUTRAL", "Duplicate, Google chose different canonical than user", "SUCCESSFUL", f"{home}/guides/store-midge-net/", f"{home}/guides/pack-midge-net/")
    states[f"{home}/guides/pitching-in-wind/"] = ("NEUTRAL", "Crawled - currently not indexed", "SUCCESSFUL", None, None)
    states[f"{home}/guides/solo-camping/"] = ("NEUTRAL", "Discovered - currently not indexed", None, None, None)
    states[f"{home}/shop/roof-boxes/"] = ("FAIL", "Server error (5xx)", "SERVER_ERROR", None, None)
    for url in sorted(set(pages) | set(states)):
        verdict, state, fetched, google, page = states.get(url, ("PASS", good, "SUCCESSFUL", url, url))
        db.execute("INSERT INTO index_status VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (checked, SITE, url, verdict, state, "ALLOWED", "INDEXING_ALLOWED", fetched, "2026-11-24T06:00:00Z" if fetched else None, google, page, 1))
    # What an earlier check found. The pages with a problem dropped out since, two guides came in and one of them took at least 12 days.
    out_then = {f"{home}/guides/clean-tent-peg/": "2026-10-12", f"{home}/guides/repair-hammock/": "2026-10-20"}
    db.execute("INSERT INTO index_history SELECT * FROM index_status")
    db.execute("INSERT INTO index_history SELECT '2026-11-01T09:00:00+00:00', site_url, url, 'PASS', ?, robots_txt_state, indexing_state, page_fetch_state, last_crawl, url, url, 1 FROM index_status WHERE url NOT IN (?, ?)", (good, *out_then))
    db.execute("INSERT INTO index_history SELECT '2026-11-01T09:00:00+00:00', site_url, url, 'NEUTRAL', 'Discovered - currently not indexed', robots_txt_state, indexing_state, NULL, NULL, NULL, NULL, 1 FROM index_status WHERE url IN (?, ?)", tuple(out_then))
    in_map = [url for url in sorted(set(pages) | set(states)) if url not in (f"{home}/shop/trail-shoes-old/", f"{home}/guides/knots/", f"{home}/shop/cool-box/")]
    db.executemany("INSERT INTO sitemap_pages VALUES (?,?,?,?)", [(SITE, url, out_then.get(url, "2026-09-07") + "T09:00:00+00:00", checked) for url in in_map])
    db.execute("INSERT INTO sitemap_status VALUES (?,?,?,?,?,?,?,?,?,?,?)", (checked, SITE, f"{home}/sitemap.xml", "2026-09-07", "2026-11-30", 0, 0, 0, len(in_map), len(in_map), ""))
    db.commit()
    db.close()
    # A list of pages as a CMS writes it, and the links a crawler found. Nothing links to the knots guide.
    written = {f"{home}{path}": str(first) for path, _query, _volume, first in new}
    (out / "pages.csv").write_text("url,published\n" + "".join(f"{url},{written.get(url, '2024-05-01')}\n" for url in sorted((set(pages) | set(states) | {f"{home}/guides/checklist/", f"{home}/help/returns/"}) - {f"{home}/shop/trail-shoes-old/"})))
    links = [(home + "/", url) for url in pages if "knots" not in url and url != home + "/"] + [(f"{home}/guides/camp-coffee/", f"{home}/guides/best-tents-2025/"), (f"{home}/guides/knots/", home + "/")]
    (out / "links.csv").write_text("Type,Source,Destination\n" + "".join(f"Hyperlink,{source},{target}\n" for source, target in links))
    cfg = dict(config(out / "growth.db"), watchlist=["knots for camping", "camping chair", "best tents 2025", "tent pole repair"], files={"pages": str(out / "pages.csv"), "links": str(out / "links.csv")})          # nobody searched for the last one
    (out / "growth.json").write_text(json.dumps(cfg, indent=2) + "\n")


MIXED_FIRST, MIXED_CHANGE = dt.date(2026, 10, 5), dt.date(2026, 11, 2)


def make_mixed(folder):
    """Eight weeks of a made-up site where impressions rise and clicks fall. The answers are built in. From 2 November 36 new
    searches show up around position 16 and bring impressions with hardly any clicks. On the same day the guides start to get 45%
    fewer clicks on phones, at the places they had. Nothing changes on desktop."""
    out, rng = pathlib.Path(folder).resolve(), random.Random(20261102)
    (out / "mixed.db").unlink(missing_ok=True)
    db = sqlite3.connect(out / "mixed.db")
    db.executescript(demo.schema())
    slug = lambda text: text.replace(" ", "-")
    rows = [(f"/guides/{ADVICE[n % 5]}-{slug(item)}/", f"how to {ADVICE[n % 5]} a {item}", rng.uniform(250, 700), rng.uniform(1.8, 6), MIXED_FIRST) for n, item in enumerate(KIT)]
    rows += [(f"/shop/{slug(item)}/", f"buy {item}", rng.uniform(100, 400), rng.uniform(3, 12), MIXED_FIRST) for item in KIT] + [("/", "fernway", 300, 1.1, MIXED_FIRST)]
    rows += [(f"/guides/{ADVICE[(n + 1) % 5]}-{slug(item)}/", f"{words} {item}", rng.uniform(100, 260), rng.uniform(14, 18), MIXED_CHANGE)
             for n, item in enumerate(KIT[:18]) for words in ("why", "when to use a")]
    for n in range(56):
        day = MIXED_FIRST + dt.timedelta(days=n)
        for path, query, volume, position, first in rows:
            for device, share in (("MOBILE", .6), ("DESKTOP", .4)):
                shown = round(volume * share * WEEKDAY[day.weekday()] * rng.gauss(1, .06))
                if day < first or shown < 1:
                    continue
                place_now = max(1.0, position + rng.gauss(0, .1))
                liked = .55 if device == "MOBILE" and day >= MIXED_CHANGE and path.startswith("/guides/") else 1
                expected = shown * click_rate(place_now) * liked
                clicks = min(shown, max(0, round(rng.gauss(expected, expected ** .5 * .6))))
                row = (shown, clicks, round((place_now - 1) * shown, 2))
                db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (day.isoformat(), SITE, f"https://{HOST}{path}", query, 0, 0, "gbr", "WEB", device, *row))
                db.execute("INSERT INTO searchdata_site_impression VALUES (?,?,?,?,?,?,?,?,?,?)", (day.isoformat(), SITE, query, 0, "gbr", "WEB", device, *row))
    db.commit()
    db.close()
    (out / "mixed.json").write_text(json.dumps(config(out / "mixed.db"), indent=2) + "\n")


MOVED_FIRST, MOVED_ON, MOVED_LAST = dt.date(2026, 8, 10), dt.date(2026, 10, 5), dt.date(2026, 11, 29)


def make_moved(folder):
    """16 weeks of a made-up site that moves its guides from /guides/ to /learn/ on 5 October. The answers are built in: the moved pages have
    60% of their clicks in the first week and gain 10 points a week until they're all back. Three guides about tents became one page that keeps
    half. The hammock guide redirects to the home page, so it keeps nothing. The shop doesn't move."""
    out, rng = pathlib.Path(folder).resolve(), random.Random(20261005)
    (out / "moved.db").unlink(missing_ok=True)
    db = sqlite3.connect(out / "moved.db")
    db.executescript(demo.schema())
    db.executescript(demo.schema("basic_index_check.py"))
    slug, home = (lambda text: text.replace(" ", "-")), f"https://{HOST}"
    guides = [(f"/guides/{slug(item)}/", f"/learn/{slug(item)}/", f"how to use a {item}", rng.uniform(300, 700)) for item in KIT]
    tents = [(f"/guides/{name}/", "/learn/tents/", f"{name.replace('-', ' ')} guide", 500) for name in ("tent-sizes", "tent-types", "tent-seasons")]
    shop = [(f"/shop/{slug(item)}/", f"buy {item}", rng.uniform(200, 500)) for item in KIT]
    for n in range((MOVED_LAST - MOVED_FIRST).days + 1):
        day = MOVED_FIRST + dt.timedelta(days=n)
        week, rows = (day - MOVED_ON).days // 7, [(path, query, volume) for path, query, volume in shop]
        for old, new, query, volume in guides + tents:
            back = 1 if week < 0 else min(1, .6 + .1 * week) * (.5 if new == "/learn/tents/" else 1)
            if "hammock" in old and week >= 0:
                rows.append(("/", query, volume * .1))
                continue
            left = {0: .5, 1: .2}.get(week, 0) if week >= 0 else 1             # some searches still show the old address at first
            rows += [(path, query, volume * back * part) for path, part in ((old, left), (new, 1 - left)) if part]
        site = {}
        for path, query, volume in rows:
            shown = round(volume * WEEKDAY[day.weekday()] * rng.gauss(1, .03))
            if shown < 1:
                continue
            clicks = round(shown * .1)
            row = (shown, clicks, round(3.0 * shown, 2))
            db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (day.isoformat(), SITE, home + path, query, 0, 0, "gbr", "WEB", "MOBILE", *row))
            site[query] = [old + new for old, new in zip(site.get(query, (0, 0, 0)), row)]
        db.executemany("INSERT INTO searchdata_site_impression VALUES (?,?,?,?,?,?,?,?,?,?)", [(day.isoformat(), SITE, query, 0, "gbr", "WEB", "MOBILE", *row) for query, row in site.items()])
    for old, new, _query, _volume in guides + tents:
        goes = "/" if "hammock" in old else new
        db.execute("INSERT INTO index_status VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", ("2026-11-30T09:00:00+00:00", SITE, home + old, *(("NEUTRAL", "Not found (404)", "ALLOWED", "INDEXING_ALLOWED", "NOT_FOUND", "2026-11-20T06:00:00Z", None, None) if "compass" in old
                   else ("NEUTRAL", "Page with redirect", "ALLOWED", "INDEXING_ALLOWED", "SUCCESSFUL", "2026-11-20T06:00:00Z", home + goes, None)), 0))
    db.commit()
    db.close()
    (out / "moves.csv").write_text("old,new\n" + "".join(f"{home}{old},{home}{new}\n" for old, new, _query, _volume in guides + tents))
    cfg = config(out / "moved.db")
    cfg["segments"]["patterns"]["guides"] = "/(guides|learn)/"
    (out / "moved.json").write_text(json.dumps(dict(cfg, files={"moves": str(out / "moves.csv")}), indent=2) + "\n")


YEARS_FIRST, YEARS_LAST = dt.date(2023, 12, 4), dt.date(2026, 11, 29)
SEASONS = {"tent": 28, "sleeping bag": 36, "gift": 50, "thermal": 3}        # the week of the year, counted from the first of December, in which each one peaks


def make_years(folder):
    """Three years of a made-up site where four topics have a season and two don't. SEASONS has the answers."""
    out = pathlib.Path(folder).resolve()
    (out / "years.db").unlink(missing_ok=True)
    db = sqlite3.connect(out / "years.db")
    db.executescript(demo.schema())
    words = ("best {}", "cheap {}", "{} for camping", "{} reviews")
    for n in range((YEARS_LAST - YEARS_FIRST).days + 1):
        day, (year, days) = YEARS_FIRST + dt.timedelta(days=n), divmod(n, 364)
        for topic, peak in {**SEASONS, "water filter": None, "walking pole": None}.items():
            away = 0 if peak is None else min(abs(days / 7 - peak), 52 - abs(days / 7 - peak))
            level = 1 if peak is None else .3 + 3 * math.exp(-(away / 5) ** 2)
            for place, shape in enumerate(words):
                clicks = round((14 - 2 * place) * level * (1 + .2 * year) * WEEKDAY[day.weekday()])
                row = (day.isoformat(), SITE, shape.format(topic), 0, "gbr", "WEB", "MOBILE", clicks * 12, clicks, clicks * 48)
                db.execute("INSERT INTO searchdata_site_impression VALUES (?,?,?,?,?,?,?,?,?,?)", row)
                db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (row[0], SITE, f"https://{HOST}/shop/{topic.replace(' ', '-')}/", row[2], 0, 0, "gbr", "WEB", "MOBILE", *row[7:]))
    db.commit()
    db.close()
    (out / "years.json").write_text(json.dumps(config(out / "years.db"), indent=2) + "\n")


TRENDS_FIRST, TRENDS_LAST, CORE = dt.date(2026, 3, 2), dt.date(2026, 11, 29), dt.date(2026, 5, 21)
AWAY, HOME_AGAIN, PHONES_FALL = .55, dt.date(2026, 9, 14), dt.date(2026, 11, 2)


def make_trends(folder):
    """Nine months of a made-up site with three things built in. The guides keep 55% of their clicks from the core update on 21 May, get them back
    evenly from 13 July and have them all again on 14 September, while the shop doesn't notice. Searches for a heated vest grow by 5% a week from
    7 September, and a meteor shower is one busy week. From 2 November the shop's pages fall five places on phones in the USA and nowhere else."""
    out, rng = pathlib.Path(folder).resolve(), random.Random(20260521)
    (out / "trends.db").unlink(missing_ok=True)
    db = sqlite3.connect(out / "trends.db")
    db.executescript(demo.schema())
    slug, turn = (lambda text: text.replace(" ", "-")), dt.date(2026, 7, 13)
    rows = [(f"/guides/{ADVICE[n % 5]}-{slug(item)}/", f"how to {ADVICE[n % 5]} a {item}", rng.uniform(250, 700), rng.uniform(2, 6)) for n, item in enumerate(KIT)]
    rows += [(f"/shop/{slug(item)}/", f"buy {item}", rng.uniform(250, 600), rng.uniform(3, 6)) for item in KIT] + [("/", "fernway", 300, 1.1)]
    vests = [("/shop/base-layer/", f"{words}heated vest{more}", volume, 12) for words, more, volume in (("best ", "", 60), ("", " for hiking", 45), ("", " battery life", 30), ("", " vs heated jacket", 25))]
    stars = [("/guides/choose-a-walking-pole/", f"meteor shower {words}", 40, 11) for words in ("tonight", "times", "where to watch")]
    for n in range((TRENDS_LAST - TRENDS_FIRST).days + 1):
        day = TRENDS_FIRST + dt.timedelta(days=n)
        kept = 1 if day < CORE else AWAY if day < turn else min(1, AWAY + (1 - AWAY) * (day - turn).days / (HOME_AGAIN - turn).days)
        weeks = max((day - dt.date(2026, 9, 7)).days / 7, 0)
        today = rows + [(path, query, volume * 1.05 ** weeks, place) for path, query, volume, place in vests] + [(path, query, volume * (30 if dt.date(2026, 11, 9) <= day <= dt.date(2026, 11, 15) else 1), place) for path, query, volume, place in stars]
        for path, query, volume, position in today:
            for country, device, share in (("gbr", "MOBILE", .42), ("gbr", "DESKTOP", .28), ("usa", "MOBILE", .18), ("usa", "DESKTOP", .12)):
                shown = round(volume * share * WEEKDAY[day.weekday()] * rng.gauss(1, .06))
                if shown < 1:
                    continue
                place_now = max(1.0, position + rng.gauss(0, .1) + (5 if path.startswith("/shop/") and (country, device) == ("usa", "MOBILE") and day >= PHONES_FALL else 0))
                expected = shown * click_rate(place_now) * (kept if path.startswith("/guides/") else 1)
                clicks = min(shown, max(0, round(rng.gauss(expected, expected ** .5 * .6))))
                row = (shown, clicks, round((place_now - 1) * shown, 2))
                db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (day.isoformat(), SITE, f"https://{HOST}{path}", query, 0, 0, country, "WEB", device, *row))
                db.execute("INSERT INTO searchdata_site_impression VALUES (?,?,?,?,?,?,?,?,?,?)", (day.isoformat(), SITE, query, 0, country, "WEB", device, *row))
    db.commit()
    db.close()
    (out / "trends.json").write_text(json.dumps(config(out / "trends.db"), indent=2) + "\n")


def make_files(folder):
    """The files that other tools give you, for the pages of the growth site from 2 to 29 November. The answers are built in: 80 to 90 sessions for 100 clicks,
    but the tarp page has lost its tracking, the dry bag page has a third of what it should have and the walking pole page isn't in the export. The camping chair guide shows where the shop page was wanted."""
    out, rng = pathlib.Path(folder).resolve(), random.Random(20261129)
    db = sqlite3.connect(out / "growth.db")
    pages = db.execute("SELECT REPLACE(url, ?, ''), SUM(clicks) FROM searchdata_url_impression WHERE data_date BETWEEN ? AND ? GROUP BY 1 ORDER BY 2 DESC, 1", (f"https://{HOST}", *LAST_28)).fetchall()
    db.close()
    odd = {"/shop/tarp/": 0, "/shop/dry-bag/": .3}
    sessions = {page: round(clicks * rng.uniform(.8, .9) * odd.get(page, 1)) for page, clicks in pages}
    (out / "analytics.csv").write_text("# ----------------------------------------\n# Landing page\n# Organic Search\n# 20261102-20261129\n# ----------------------------------------\n\nLanding page,Sessions,Key events\n"
                                      + "".join(f"{page if page == '/' else page.rstrip('/')},{count},{round(count * .02)}\n" for page, count in sessions.items() if page != "/shop/walking-pole/") + "(not set),140,0\n/account/login,85,0\n")
    (out / "targets.csv").write_text("query,page\n" + "".join(f"{query},https://{HOST}{page}\n" for query, page in (("camping chair", "/shop/camping-chairs/"), ("trail running shoes", "/shop/trail-shoes/"), ("knots for camping", "/guides/knots/"),
                                     ("best tents 2025", "/shop/tents/"), ("tent pole repair", "/guides/repair-tent-pole/"))))
    (out / "value.csv").write_text("url,cost,revenue,conversions,margin\n" + "".join(f"https://{HOST}{page},{cost},{revenue},{sold},40\n" for page, cost, revenue, sold in (("/guides/camp-coffee/", 300, 1900, 38), ("/guides/knots/", 450, 610, 12),
                                   ("/guides/best-tents-2025/", 800, 240, 4), ("/shop/camping-chairs/", 200, 5200, 65), ("/guides/keeping-cool/", 350, "", ""))))
    (out / "visits.csv").write_text("Session source / medium,Landing page,Sessions,Key events\ngoogle / organic,/,21000,410\n(direct) / (none),/,5200,120\nchatgpt.com / referral,/guides/camp-coffee,310,9\nchatgpt.com / referral,/guides/knots,120,1\n"
                                   "perplexity.ai / referral,/guides/knots,64,2\ngemini.google.com / referral,/shop/camping-chairs,41,3\nnewsletter / email,/,2900,88\n")
    browser, line = "Mozilla/5.0 (X11; Linux x86_64)", '192.0.2.{} - - [{}/Nov/2026:09:{:02d}:00 +0000] "GET {} HTTP/1.1" {} 5120 "{}" "{}"\n'
    log = [("/guides/knots/", 200, "https://chatgpt.com/", browser)] * 6 + [("/guides/knots/?utm_source=chatgpt.com", 200, "-", browser)] * 2 + [("/guides/camp-coffee/", 200, "https://www.perplexity.ai/search", browser)] * 3
    log += [("/", 200, "https://www.google.com/", browser)] * 80 + [("/style.css", 200, "https://chatgpt.com/", browser)] * 4 + [("/old/", 404, "https://chatgpt.com/", browser)]
    log += [("/guides/knots/", 200, "-", "Mozilla/5.0; compatible; ChatGPT-User/1.0; +https://openai.com/bot")] * 9 + [("/", 200, "-", "Mozilla/5.0; compatible; GPTBot/1.2; +https://openai.com/gptbot")] * 14 + [("/", 200, "-", "Mozilla/5.0 (compatible; Googlebot/2.1)")] * 20
    (out / "access.log").write_text("".join(line.format(n % 250, f"{2 + n % 28:02d}", n % 60, *one) for n, one in enumerate(log)))
    cfg = json.loads((out / "growth.json").read_text())
    cfg["files"].update({name: str(out / f"{name}.csv") for name in ("analytics", "targets", "value", "visits")})
    (out / "growth.json").write_text(json.dumps(cfg, indent=2) + "\n")


def config(db_path):
    cfg = demo.demo_config(db_path)
    cfg["host"] = HOST
    cfg["query_classes"]["brand_regex"] = "fernway"
    cfg["segments"] = {"order": ["home", "shop", "guides", "help"], "other": "other",
                       "patterns": {"home": "^https?://{host}/?$", "shop": "/shop/", "guides": "/guides/", "help": "/help/"}}
    return cfg


def main(folder):
    out = pathlib.Path(folder).resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "shop.db").unlink(missing_ok=True)
    make(str(out / "shop.db"))
    (out / "config.json").write_text(json.dumps(config(out / "shop.db"), indent=2) + "\n")
    make_test(out)
    make_growth(out)
    make_files(out)
    make_trends(out)
    make_mixed(out)
    make_moved(out)
    make_years(out)
    return out / "config.json"


if __name__ == "__main__":
    made = main(sys.argv[1])
    print(made)
    print(f"{made.with_name('growth.json')} for the guides to CTR, fading pages, forecasts and index status\n{made.with_name('titles.json')} for the guide to page tests\n{made.with_name('mixed.json')} for the guide to numbers that disagree\n{made.with_name('moved.json')} for the guide to a site migration\n{made.with_name('years.json')} for the guide to the seasonal calendar\n{made.with_name('trends.json')} for the guides to Google updates and rising topics")
