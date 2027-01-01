"""Reports for the questions that need more than two periods side by side: click rate against the site's own curve, pages
that fade over months, pages that swap places, how new pages grow, a forecast, topics, query types, how much the named
queries cover and the index status. They register themselves in reports.REPORTS and follow the same rules."""
import datetime as dt
import math
import os
import re
import sqlite3
import statistics

from . import lists
from . import reports as R
from .reports import D, SITE, URL, Report, named

TOTALS, INDEX = "search_totals_daily", "index_status"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLOCK = 28                      # days: whole weeks, and 13 of them are exactly the 364 days of year over year


def only_current(cfg, start, end, compare, opts):
    a, _b = R.periods(start, end, "previous", cfg)
    return [("", a, a)]


def brand_of(cfg):
    pattern = cfg.get("query_classes", {}).get("brand_regex", "")
    return R.insensitive(pattern) if pattern else ""


def not_brand(cfg, d):
    """Leaves brand searches out, unless somebody asked for one search or for the brand ones."""
    return f" AND NOT ({d.regex('query', brand_of(cfg))})" if brand_of(cfg) and not brand_wanted(cfg) else ""


def brand_wanted(cfg):
    part = cfg.get("_part") or {}
    return "query" in part or part.get("brand") == "brand"


def brand_note(cfg):
    if brand_wanted(cfg):
        return "brand queries are in here when they match the filter"
    return "brand queries are left out: their click rate is far higher" if brand_of(cfg) else "CHECK: no brand_regex in the config, so brand queries are in here and they distort it"


def page_of(url):
    """A link to a part of a page is the same page."""
    return url.split("#")[0]


NAMED_NOTE = R.NAMED_NOTE


# ---------- click rate by position ----------

LAST_POSITION, LEAST_QUERY_IMPRESSIONS = 20, 10
KNOWN = ("SUM(CASE WHEN sum_position IS NOT NULL THEN clicks ELSE 0 END) AS clicks, SUM(CASE WHEN sum_position IS NOT NULL THEN impressions ELSE 0 END) AS impressions, "
         "SUM(sum_position) AS position_sum, SUM(impressions) AS all_impressions")


def ctr_sql(cfg, d, a, b, excluded, st):
    return (f"SELECT * FROM (SELECT url, query, {KNOWN} FROM {d.table(URL)} "
            f"WHERE {R._common(cfg, d, a, a, excluded, st)} AND {named(d)}{not_brand(cfg, d)} GROUP BY 1, 2) q WHERE all_impressions >= {LEAST_QUERY_IMPRESSIONS}")


def place(row):
    return math.floor((row["position_sum"] or 0) / row["impressions"] + 1.5)


def never_rising(cells):
    """The click rate at each position, made to fall or stay level as the position gets worse. Neighbours that rise are
    pooled, weighted by impressions (pool adjacent violators). cells is {position: (clicks, impressions, ...)}."""
    pools = []
    for position in sorted(cells):
        clicks, impressions = cells[position][:2]
        if impressions <= 0:
            continue
        pools.append([clicks, impressions, [position]])
        while len(pools) > 1 and pools[-1][0] * pools[-2][1] > pools[-2][0] * pools[-1][1]:
            clicks, impressions, positions = pools.pop()
            pools[-1] = [pools[-1][0] + clicks, pools[-1][1] + impressions, pools[-1][2] + positions]
    return {position: clicks / impressions for clicks, impressions, positions in pools for position in positions}


def expected_rate(cells, curve, at):
    """The curve between whole positions. Each point sits at the average position of its queries, so 3.3 is not read as 3."""
    points = sorted((cells[position][2] / cells[position][1] + 1, curve[position]) for position in curve)
    if at <= points[0][0]:
        return points[0][1]
    for (left, high), (right, low) in zip(points, points[1:]):
        if at <= right:
            return high + (low - high) * (at - left) / (right - left)
    return points[-1][1]


def ctr_cells(raw):
    cells, rows = {}, []
    for row in raw:
        if row["impressions"] and place(row) <= LAST_POSITION:
            cell = cells.setdefault(place(row), [0, 0, 0.0])
            for index, name in enumerate(("clicks", "impressions", "position_sum")):
                cell[index] += row[name] or 0
            rows.append(row)
    if not rows:
        raise ValueError(f"no named query has {LEAST_QUERY_IMPRESSIONS} impressions and a position of {LAST_POSITION} or better in this period")
    return cells, rows


def derive_ctr_curve(raw, cfg, a, b, excluded, ndays):
    cells, rows = ctr_cells(by_page_and_query(raw, cfg))
    curve, out = never_rising(cells), []
    for position in sorted(cells):
        clicks, impressions, _position_sum = cells[position]
        rates = sorted((row["clicks"] or 0) / row["impressions"] for row in rows if place(row) == position and row["impressions"] >= 100)
        quarter = statistics.quantiles(rates, n=4) if len(rates) >= 8 else (None, None, None)
        out.append({"position": position, "queries": sum(place(row) == position for row in rows), "impressions": impressions, "clicks": clicks,
                    "ctr": round(clicks / impressions, 4), "curve_ctr": round(curve[position], 4),
                    "low_quarter_ctr": None if quarter[0] is None else round(quarter[0], 4), "high_quarter_ctr": None if quarter[2] is None else round(quarter[2], 4)})
    return out, [brand_note(cfg), NAMED_NOTE + f" with {LEAST_QUERY_IMPRESSIONS} impressions or more",
                 "curve_ctr is ctr with any rise further down the page averaged out; the quarters show how widely queries at one position differ (100 impressions or more)"]


def derive_ctr_gap(raw, cfg, a, b, excluded, ndays, top=25, least=5, least_gap=.25):
    """What each query would get at the site's own click rate for its position. The curve leaves the query itself out."""
    cells, rows = ctr_cells(by_page_and_query(raw, cfg))
    days = R.days_read(ndays)
    full, pages, queries, higher = never_rising(cells), {}, [], []
    for row in rows:
        clicks, impressions, position = row["clicks"] or 0, row["impressions"], place(row)
        curve, rest = full, cells
        if impressions >= 100:
            rest = dict(cells)
            rest[position] = [whole - part for whole, part in zip(cells[position], (clicks, impressions, row["position_sum"] or 0))]
            curve = never_rising(rest)
            if position not in curve:           # no other query is at this position, so there is nothing to compare with
                continue
        at = (row["position_sum"] or 0) / impressions + 1
        expected = impressions * expected_rate(rest, curve, at)
        # An average of 10 is partly time on page two, so the chance test uses what one position lower would get.
        entry = {"clicks": clicks, "impressions": impressions, "expected": expected, "lower": impressions * expected_rate(rest, curve, at + 1), "position_sum": row["position_sum"] or 0}
        page = pages.setdefault(page_of(row["url"]), dict.fromkeys(entry, 0))
        for name in entry:
            page[name] += entry[name]
        queries.append((row["query"], page_of(row["url"]), entry))
        if position > 3 and min(curve) <= 3:
            gain = impressions * expected_rate(rest, curve, 3) - clicks
            if gain > 0:
                higher.append((row["query"], page_of(row["url"]), entry, gain))

    def line(level, key, page, entry, extra):
        return {"level": level, "key": key, "page": page, "clicks": entry["clicks"], "impressions": entry["impressions"], "position": round(entry["position_sum"] / entry["impressions"] + 1, 1),
                "ctr": round(entry["clicks"] / entry["impressions"], 4), "expected_ctr": round(entry["expected"] / entry["impressions"], 4), "expected_clicks": round(entry["expected"], 1),
                "missing_clicks": round(entry["expected"] - entry["clicks"], 1), "extra_clicks_at_3": extra}
    # Queries at one position differ anyway, by their kind of search and what is above them. This is the usual difference, from
    # the median so that a few very bad ones don't hide themselves.
    apart = [abs(entry["clicks"] / entry["expected"] - 1) for _query, _page, entry in queries if entry["expected"] >= 20]
    usual = min(.6, max(least_gap, 1.4826 * statistics.median(apart))) if len(apart) >= 8 else least_gap
    # A count this size moves by about its square root, so a gap of twice that is a doubt. To be listed it has to be bigger than
    # the usual difference, and so far out that chance alone would list one entry in twenty reports, however many pages or queries were tested.
    short = lambda entry, bar=2.0: entry["expected"] >= least and entry["lower"] - entry["clicks"] > bar * math.sqrt(entry["lower"])

    def listed(entry, group):
        tested = sum(other["expected"] >= least for other in group)
        return entry["clicks"] <= (1 - usual) * entry["expected"] and short(entry, max(2.0, statistics.NormalDist().inv_cdf(1 - .05 / max(1, tested))))
    all_queries = [entry for _query, _page, entry in queries]
    bad_queries = {id(entry) for entry in all_queries if short(entry) and listed(entry, all_queries)}
    out = [line("page", key, key, entry, None) for key, entry in pages.items() if short(entry) and listed(entry, pages.values())]
    out = sorted(out, key=lambda row: -row["missing_clicks"])[:top]
    out += sorted((line("query", query, page, entry, None) for query, page, entry in queries if id(entry) in bad_queries), key=lambda row: -row["missing_clicks"])[:top]
    out += [dict(line("move up", query, page, entry, round(gain, 1)), missing_clicks=None) for query, page, entry, gain in sorted(higher, key=lambda item: -item[3]) if not short(entry)][:top]
    return out, [brand_note(cfg), NAMED_NOTE + ", so a page's figures are lower than in Search Console",
                 f"clicks are for the whole period ({days} days with data); expected_clicks is what the same impressions get at your own average click rate for that position",
                 f"a page or query is listed when it gets at least {usual:.0%} fewer clicks than expected and is below what one position lower would get by more than chance, allowing for how many were tested. That is {least_gap:.0%}, or the usual difference between your queries at the same position when it is larger; it can still be the kind of search where people don't click, or a result with an AI Overview or a snippet above it, so look at the results page",
                 "move up: extra_clicks_at_3 is what the query could gain at position 3 with the impressions it has now. Queries that already fall short of their position are left out, because moving them up might not help"]


# ---------- just off page one, and the queries of each page ----------

AIM, AROUND, LEAST_AROUND = 8, (7, 8, 9), (3, 500)          # the position aimed at, the ones its click rate comes from, and the fewest queries and impressions for it


def one_name(raw, cfg):
    """A function that gives every address the name that has most impressions, so http, https and a slash at the end don't make two of one page."""
    shown, host = {}, cfg.get("host", "")
    for row in raw:
        if row["url"]:
            names = shown.setdefault(lists.url_key(page_of(row["url"]), host), {})
            names[page_of(row["url"])] = names.get(page_of(row["url"]), 0) + (row["impressions"] or 0)
    best = {key: max(names, key=lambda name: (names[name], name)) for key, names in shown.items()}
    return lambda url: best[lists.url_key(page_of(url), host)] if url else ""


def by_page_and_query(raw, cfg=None):
    """One row for each page and query. Links to a part of a page are the same page. With cfg its spellings (http, https and a slash at the end) are too."""
    merged, name_of = {}, one_name(raw, cfg) if cfg else page_of
    for row in raw:
        cell = merged.setdefault((name_of(row["url"]), row["query"]), dict(row, url=name_of(row["url"]), clicks=0, impressions=0, position_sum=0.0, placed=0))
        for name in ("clicks", "impressions", "position_sum"):
            cell[name] += row[name] or 0
        cell["placed"] += R.placed(row)
    return list(merged.values())


def derive_near_page_one(raw, cfg, a, b, excluded, ndays, top=100, least=100):
    """Queries at an average position past 10 and up to 20 and what the same impressions would bring around position 8. A query
    counts for one page only, the one Google shows most, so that its clicks are never in the list twice."""
    raw = by_page_and_query(raw, cfg)
    _cells, rows = ctr_cells(raw)
    near = [row for row in rows if place(row) in AROUND]
    shown = sum(row["impressions"] for row in near)
    if len(near) < LEAST_AROUND[0] or shown < LEAST_AROUND[1]:
        raise ValueError(f"your own click rate around position {AIM} can't be told: it takes {LEAST_AROUND[0]} queries with {LEAST_AROUND[1]} impressions at positions {AROUND[0]} to {AROUND[-1]}, "
                         f"and there are {len(near)} with {shown}")
    main = {}
    for row in raw:
        if row["impressions"] > main.get(row["query"], {"impressions": 0})["impressions"]:
            main[row["query"]] = row
    rate, out = sum(row["clicks"] for row in near) / shown, []
    for row in main.values():
        clicks, impressions = row["clicks"] or 0, row["impressions"]
        position = (row["position_sum"] or 0) / impressions + 1
        extra = impressions * rate - clicks
        if 10 < position <= 20 and impressions >= least and extra > 0:
            out.append({"query": row["query"], "page": page_of(row["url"]), "clicks": clicks, "impressions": impressions, "position": round(position, 1), "aim": AIM, "extra_clicks": round(extra, 1)})
    out.sort(key=lambda row: (-row["extra_clicks"], row["query"]))
    return out[:top], [brand_note(cfg), NAMED_NOTE,
                       f"extra_clicks is for the whole period: what the impressions it has now would bring around position {AIM}, at your own click rate for positions {AROUND[0]} to {AROUND[-1]} ({rate:.2%}), less the clicks it gets",
                       f"{len(out)} queries with {least} impressions or more are past position 10 and up to 20" + (f", the first {top} are listed" if len(out) > top else "")]


def derive_page_queries(raw, cfg, a, b, excluded, ndays, pages=1000, each=3):
    found, shown = {}, {}
    for row in by_page_and_query(raw, cfg):
        page = row["url"]
        found.setdefault(page, []).append(row)
        shown[page] = shown.get(page, 0) + row["impressions"]
    out = []
    for page in sorted(found, key=lambda page: (-shown[page], page))[:pages]:
        for row in sorted(found[page], key=lambda row: (-(row["clicks"] or 0), -row["impressions"], row["query"]))[:each]:
            out.append({"page": page, "query": row["query"], "clicks": row["clicks"] or 0, "impressions": row["impressions"], "position": round((row["position_sum"] or 0) / row["impressions"] + 1, 1)})
    return out, [brand_note(cfg), NAMED_NOTE, f"the {each} queries with the most clicks for each page" + (f", for the {pages:,} pages with the most impressions" if len(found) > pages else "")]


# ---------- fading pages ----------

def blocks(a):
    """Whole blocks of 28 days that end on the last day, oldest first."""
    count = ((a[1] - a[0]).days + 1) // BLOCK
    return [(a[1] - dt.timedelta(days=BLOCK * (count - n) - 1), a[1] - dt.timedelta(days=BLOCK * (count - n - 1))) for n in range(count)]


def block_case(d, a):
    return "CASE " + " ".join(f"WHEN data_date BETWEEN {d.date(str(first))} AND {d.date(str(last))} THEN 'b{n:03d}'" for n, (first, last) in enumerate(blocks(a))) + " END"


def plan_fading(cfg, start, end, compare, opts):
    a = (D(start), D(end))
    if len(blocks(a)) < 6:
        raise ValueError(f"fading_pages needs at least {6 * BLOCK} days, and 15 months or more is better")
    a = (blocks(a)[0][0], a[1])
    return [("", a, a)]


def fading_sql(cfg, d, a, b, excluded, st):
    return (f"SELECT url, {block_case(d, a)} AS period, SUM(clicks) AS clicks, SUM(impressions) AS impressions, SUM(sum_position) AS position_sum, "
            f"SUM(CASE WHEN sum_position IS NOT NULL THEN impressions ELSE 0 END) AS placed FROM {d.table(URL)} WHERE {R._common(cfg, d, a, a, excluded, st)} AND url <> '' GROUP BY 1, 2")


def fading_days(cfg, d, a, b, excluded, st):
    return (f"SELECT '{URL}' AS source_table, {block_case(d, a)} AS period, COUNT(DISTINCT data_date) AS days FROM {d.table(URL)} "
            f"WHERE {R._common(cfg, d, a, a, excluded, st)} GROUP BY 2")


def change(now, before):
    return round(100 * (now / before - 1), 1) + 0.0 if before else None


def derive_fading(raw, cfg, a, b, excluded, ndays, top=50, least_clicks=30, least_fall=.3):
    spans, days = blocks(a), ndays.get(URL, {})
    names = [f"b{n:03d}" for n in range(len(spans))]
    used = [n for n, name in enumerate(names) if days.get(name, 0) >= BLOCK / 2]
    had = lambda n: f"{spans[n][0]} to {spans[n][1]} has data on {days.get(names[n], 0)} of its {BLOCK} days"
    if len(used) < 6:
        raise ValueError(f"only {len(used)} of the {len(spans)} four-week blocks have data on half of their days, and it needs 6 with the last three among them")
    # 12 weeks are three blocks in a row. With a block missing, June, July and August would be June, July and November.
    latest, thin = list(range(len(spans) - 3, len(spans))), [n for n in range(len(spans)) if n not in used]
    short = [n for n in latest if n in thin]
    if short:
        raise ValueError(f"no page gets a verdict, because the latest 12 weeks aren't complete: {' and '.join(map(had, short))}, and each four weeks need half of them")
    windows = [list(range(n, n + 3)) for n in range(len(spans) - 2) if not {n, n + 1, n + 2} & set(thin)]
    if not any(window[-1] < latest[0] for window in windows):
        raise ValueError(f"no page gets a verdict, because there are no 12 weeks in a row before the latest ones to compare with: {' and '.join(map(had, thin))}, and each four weeks need half of them")
    pages, site, latest_name = {}, {n: [0, 0, 0.0, 0] for n in used}, {}
    for row in raw:
        n = int(row["period"][1:])
        if n in site:
            # A page that moved to https or got a slash at the end is still one page. It has the name it was shown with last.
            key = lists.url_key(page_of(row["url"]), cfg.get("host", ""))
            latest_name[key] = max(latest_name.get(key, (-1, 0, "")), (n, row["impressions"] or 0, page_of(row["url"])))
            cell = pages.setdefault(key, {}).setdefault(n, [0, 0, 0.0, 0])
            for target in (cell, site[n]):
                for index, name in enumerate(("clicks", "impressions", "position_sum", "placed")):
                    target[index] += row[name] or 0

    def mean(cells, which, index):
        return sum(cells.get(n, (0, 0, 0))[index] for n in which) / sum(days[names[n]] for n in which)
    out, watched = [], 0
    for key, cells in pages.items():
        url = latest_name[key][2]
        peak = max(windows, key=lambda which: mean(cells, which, 0))
        if sum(cells.get(n, (0,))[0] for n in peak) < least_clicks:
            continue
        watched += 1
        since = used[used.index(peak[1]):]
        series = [mean(cells, [n], 0) for n in since]
        before, now = mean(cells, peak, 0), mean(cells, latest, 0)
        # It has to be a big fall, still be down in each of the last three blocks and be more than the noise in the counts.
        counts = [sum(cells.get(n, (0,))[0] for n in which) for which in (peak, latest)]
        if len(since) < 4 or now > before * (1 - least_fall) or max(series[-3:]) >= min(mean(cells, [n], 0) for n in peak) or counts[0] - counts[1] < 3.5 * math.sqrt(sum(counts)):
            continue
        drops = [(earlier - later, n) for earlier, later, n in zip(series, series[1:], since[1:])]
        biggest, when = max(drops)
        when = since[since.index(when) - 1] + 1          # the clicks can have gone in the weeks without data, so the fall starts there at the earliest
        impressions = (mean(cells, peak, 1), mean(cells, latest, 1))
        placed = [[sum(cells.get(n, (0, 0, 0, 0))[index] for n in which) for index in (2, 3)] for which in (peak, latest)]
        places = [round(total / count + 1, 1) if count else None for total, count in placed]          # Discover has no positions
        last_year = [n - 13 for n in latest]
        year_ago = mean(cells, last_year, 0) if all(n in site for n in last_year) else None
        year_change = change(now, year_ago) if year_ago else None
        from_impressions = math.log(max(impressions[1], 1e-9) / impressions[0]) / math.log(max(now, 1e-9) / before) if now else 1
        out.append({"page": url, "kind": "seasonal" if year_change is not None and year_change > -100 * least_fall / 2 else "fading", "peak": f"{spans[peak[0]][0]}..{spans[peak[-1]][1]}", "clicks_per_day_peak": round(before, 2), "clicks_per_day_now": round(now, 2), "lost_per_day": round(before - now, 2),
                    "change_pct": change(now, before), "site_change_pct": change(mean(site, latest, 0), mean(site, peak, 0)),
                    "last_year_pct": year_change, "last_year_clicks_per_day": None if year_ago is None else round(year_ago, 2),       # 0: the site has data and the page had no clicks
                    "shape": "one drop" if biggest >= .6 * (max(series) - series[-1]) else "gradual", "biggest_drop": str(spans[when][0]),
                    "impressions_change_pct": change(impressions[1], impressions[0]), "position_peak": places[0], "position_now": places[1],
                    "shown_last_4_weeks": cells.get(used[-1], (0, 0))[1], "shown_last_4_weeks_pct": round(100 * mean(cells, used[-1:], 1) / impressions[0], 1),
                    "mostly": "fewer impressions" if from_impressions >= .5 else "lower position" if None not in places and round(places[1] - places[0], 2) >= 1 else "lower CTR",
                    "days_peak": sum(days[names[n]] for n in peak), "days_now": sum(days[names[n]] for n in latest)})
    out.sort(key=lambda row: (row["kind"] == "seasonal", -row["lost_per_day"]))
    seasonal = sum(row["kind"] == "seasonal" for row in out)
    notes = [f"{len(out) - seasonal} of the {watched} pages with at least {least_clicks} clicks in their best 12 weeks are fading: down {least_fall:.0%} or more from that peak and still down in each of the last three months"
             + (f". Also down, but close to the same weeks last year and so marked seasonal: {seasonal}" if seasonal else ""),
             "peak and now are 12 weeks each, in clicks per day; biggest_drop is the first day of the four weeks with the largest fall"]
    thin = [n for n in thin if n > used[0]]              # the weeks before the data starts aren't a gap
    if thin:
        notes.append(f"CHECK: {len(thin)} of the {len(spans)} four-week blocks {'has' if len(thin) == 1 else 'have'} data on less than half of {'its' if len(thin) == 1 else 'their'} days, so no best 12 weeks are taken from {'it' if len(thin) == 1 else 'them'} and a page can have been better then: "
                     + " and ".join(f"{spans[n][0]} to {spans[n][1]}" for n in thin[:3]) + (f" and {len(thin) - 3} more" if len(thin) > 3 else "") + ". A fall across such weeks has the first day without data as its biggest_drop")
    if any(days[names[n]] < BLOCK for n in used):
        notes.append(f"days_peak and days_now are the days with data, out of {3 * BLOCK}")
    if not all(n - 13 in site for n in latest):
        notes.append("CHECK: there is no data for the same weeks last year, so a seasonal page looks the same as a fading one")
    if len(out) > top:
        notes.append(f"the {top} that lost the most are listed")
    return out[:top], notes


# ---------- pages that swap places ----------

def switching_sql(cfg, d, a, b, excluded, st):
    where = f"{R._common(cfg, d, a, a, excluded, st)} AND {named(d)}{not_brand(cfg, d)}"
    return (f"SELECT query, url, {d.week()} AS week_start, SUM(clicks) AS clicks, SUM(impressions) AS impressions, {R.positions('sum_position')} FROM {d.table(URL)} "
            f"WHERE {where} AND query IN (SELECT query FROM {d.table(URL)} WHERE {where} GROUP BY query HAVING COUNT(DISTINCT url) > 1 AND SUM(impressions) >= 100) GROUP BY 1, 2, 3")


def derive_switching(raw, cfg, a, b, excluded, ndays, top=50, least=10, clear=.6):
    queries, name_of = {}, one_name(raw, cfg)
    for row in raw:
        cell = queries.setdefault(row["query"], {}).setdefault(str(row["week_start"])[:10], {}).setdefault(name_of(row["url"]), [0, 0, 0.0, 0])
        for index, value in enumerate((row["clicks"], row["impressions"], row["position_sum"], R.placed(row))):
            cell[index] += value or 0
    out = []
    last_week = a[1] - dt.timedelta(days=a[1].weekday()) if a else None
    unfinished = str(last_week) if a and a[1].weekday() < 6 else None
    for query, weeks in queries.items():
        led, led_weeks, shared, totals = [], [], 0, {}
        for week in sorted(weeks):
            shown = sum(cell[1] for cell in weeks[week].values())
            if shown < least:
                continue
            url, cell = max(weeks[week].items(), key=lambda item: item[1][1])
            if cell[1] < clear * shown:
                shared += 1
                continue
            led.append((url, cell))
            led_weeks.append(week)
        # The last week can be one day long. A change of leader in an unfinished week doesn't count yet.
        if unfinished and led and led_weeks[-1] == unfinished and len(led) > 1 and led[-1][0] != led[-2][0]:
            led.pop()
        for url, cell in led:
            totals[url] = [x + y for x, y in zip(totals.get(url, [0, 0, 0.0, 0]), cell)]
        led = [url for url, _cell in led]
        switches = sum(one != two for one, two in zip(led, led[1:]))
        if len(led) < 4 or not switches:
            continue
        first, second = sorted(totals, key=lambda url: -led.count(url))[:2]
        sums = [sum(cell[index] for week in weeks.values() for cell in week.values()) for index in (0, 1)]
        spot = lambda url: round(totals[url][2] / totals[url][3] + 1, 1) if totals[url][3] else None
        out.append({"query": query, "kind": "swapping" if switches >= len(set(led)) else "replaced", "switches": switches, "weeks": len(led), "shared_weeks": shared, "clicks": sums[0], "impressions": sums[1],
                    "page": first, "page_weeks": led.count(first), "page_clicks": totals[first][0], "page_position": spot(first), "page_ctr": round(totals[first][0] / totals[first][1], 4),
                    "other_page": second, "other_weeks": led.count(second), "other_clicks": totals[second][0], "other_position": spot(second), "other_ctr": round(totals[second][0] / totals[second][1], 4), "latest_page": led[-1]})
    out.sort(key=lambda row: (row["kind"] != "swapping", -row["impressions"]))
    return out[:top], [brand_note(cfg), NAMED_NOTE,
                       f"a page leads a week when it has {clear:.0%} of the query's impressions, and its clicks are from the weeks it led; weeks with fewer than {least} impressions are skipped and weeks with no clear leader are in shared_weeks",
                       "swapping: a page lost the lead and got it back. replaced: the lead moved on and never came back, which is normal after a redirect or a better page. A change of leader in a last week that isn't finished isn't counted yet",
                       f"{len(out)} queries found" + (f", the first {top} are listed" if len(out) > top else "")]


# ---------- new pages ----------

LOOK_BACK, SETTLE = 364, 28


def new_pages_days(cfg, d, a, b, excluded, st):
    """One row for each day with data, because a week with a missing day says nothing about how a page did."""
    return f"SELECT '{URL}' AS source_table, {d.day_text()} AS period, 1 AS days FROM {d.table(URL)} WHERE {R._common(cfg, d, a, a, excluded, st)} GROUP BY 2"


def new_pages_sql(cfg, d, a, b, excluded, st):
    whole = getattr(d, "counted", d).table(URL)               # with a filter, a page is still as old as it is for the whole site
    base = f"site_url = {d.string(cfg['site_url'])} AND search_type = {d.string(st)} AND data_date >= {d.date(str(a[0] - dt.timedelta(days=LOOK_BACK)))} AND data_date <= {d.date(str(a[1]))}"
    age = "DIV(DATE_DIFF(data_date, first_day, DAY), 7)" if d.engine == "bigquery" else "CAST(julianday(data_date) - julianday(first_day) AS INTEGER) / 7"
    return (f"SELECT url, {R.segment_case(cfg, d)} AS segment, first_day, {age} AS week, SUM(clicks) AS clicks, SUM(impressions) AS impressions, "
            f"(SELECT MIN(data_date) FROM {whole} WHERE {base}) AS data_start FROM {d.table(URL)} "
            f"JOIN (SELECT url AS first_url, MIN(data_date) AS first_day FROM {whole} WHERE {base} AND impressions > 0 AND url NOT LIKE '%#%' GROUP BY url "
            f"HAVING MIN(data_date) >= {d.date(str(a[0]))}) seen ON first_url = url WHERE {R._common(cfg, d, a, a, excluded, st)} GROUP BY 1, 2, 3, 4")


def derive_new_pages(raw, cfg, a, b, excluded, ndays, least=10, most_weeks=26):
    if not raw:
        raise ValueError("no page was seen for the first time in this period")
    start = max(a[0], D(str(raw[0]["data_start"])[:10]) + dt.timedelta(days=SETTLE))
    pages = {}
    for row in raw:
        first = D(str(row["first_day"])[:10])
        if first >= start:
            pages.setdefault(row["url"], (first, row["segment"], {}))[2][int(row["week"])] = (row["clicks"] or 0, row["impressions"] or 0)
    groups = {"(all new pages)": list(pages.values())}
    for page in pages.values():
        groups.setdefault(page[1], []).append(page)
    out, days = [], {D(str(period)[:10]) for period in ndays.get(URL, {})}
    whole = {(first, week): all(first + dt.timedelta(days=7 * week + n) in days for n in range(7)) for first in {page[0] for page in pages.values()} for week in range(most_weeks)}
    for group, members in groups.items():
        for week in range(most_weeks):
            # Only pages that have had the whole week, with data on each day. Others would pull the week down.
            old = [cells for first, _segment, cells in members if whole[first, week]]
            if len(old) < least:
                continue
            clicks, shown = ([cells.get(week, (0, 0))[index] for cells in old] for index in (0, 1))
            out.append({"segment": group, "week": week + 1, "pages": len(old), "still_shown_pct": R.pct(sum(value > 0 for value in shown), len(old), 1),
                        "had_a_click_pct": R.pct(sum(any(cells.get(n, (0, 0))[0] for n in range(week + 1)) for cells in old), len(old), 1),
                        "impressions_per_page": round(sum(shown) / len(old), 1), "median_impressions": statistics.median(shown),
                        "clicks_per_page": round(sum(clicks) / len(old), 2)})
    span = (a[1] - a[0]).days + 1
    missing = span - len(days)
    if not out:
        raise ValueError(f"fewer than {least} new pages have a full week of data ({len(pages)} new pages)")
    return out, [f"{len(pages)} pages were first seen from {start} to {a[1]}; pages seen in the first {SETTLE} days of the data can't be called new",
                 "week 1 starts on the first day a page had an impression, which can be later than the day it was published",
                 "each week uses only the pages that are old enough and have data for all seven days, so the number of pages goes down"
                 + (f". {missing} of the {span} days have no data or are excluded" if missing else ""),
                 "a page that moved to a new address counts as new"
                 + ("; in data from the API a page only shows up when Google names one of its queries, so quiet pages start late" if cfg.get("engine") != "bigquery" else "")]


# ---------- forecast ----------

def totals_cover(cfg, start, end, st):
    """True when the local copy has true totals (basic_totals.py) that reach the latest days and go back far enough to use:
    as far as the queries do, or the 456 days that a forecast of four weeks needs to test last year."""
    path = os.path.join(ROOT, cfg.get("sqlite_db", "GSC-setup/gsc.db"))
    if not os.path.exists(path):
        return False
    db = sqlite3.connect(path)
    try:
        ask = lambda table, what: db.execute(f"SELECT {what} FROM {table} WHERE site_url = ? AND search_type = ? AND data_date BETWEEN ? AND ?", (cfg["site_url"], st, str(start), str(end))).fetchone()
        first, last, count = ask(TOTALS, "MIN(data_date), MAX(data_date), COUNT(*)")
        if not count or count < .9 * ((D(last) - D(first)).days + 1):
            return False
        try:
            site_first, site_last = ask(SITE, "MIN(data_date), MAX(data_date)")
        except sqlite3.OperationalError:
            return True
        if not site_first:
            return True
        return (D(site_last) - D(last)).days <= 7 and (D(last) - D(first)).days + 1 >= min(456, .9 * ((D(site_last) - D(site_first)).days + 1))
    except sqlite3.OperationalError:
        return False
    finally:
        db.close()


def forecast_sql(cfg, d, a, b, excluded, st):
    table = TOTALS if d.engine == "sqlite" and not hasattr(d, "whole") and totals_cover(cfg, a[0], a[1], st) else SITE
    return f"SELECT {d.day_text()} AS day, '{table}' AS source, SUM(clicks) AS clicks FROM {d.table(table)} WHERE {R._common(cfg, d, a, a, excluded, st)} GROUP BY 1, 2"


def guesses(values, last, ahead):
    """{method: [a value for each day ahead]} from the days up to last. A method without the days it needs is left out."""
    day = lambda n: last + dt.timedelta(days=n)
    future, out = range(1, ahead + 1), {}
    recent = {}
    for n in range(28):
        if day(-n) in values:
            recent.setdefault(day(-n).weekday(), []).append(values[day(-n)])
    if len(recent) == 7:
        out["recent weeks"] = [statistics.mean(recent[day(n).weekday()]) for n in future]
    year = [values.get(day(n - 364)) for n in future]
    pairs = [(values[day(-n)], values[day(-n - 364)]) for n in range(28) if day(-n) in values and day(-n - 364) in values]
    if None not in year and len(pairs) >= 21 and sum(old for _new, old in pairs):
        growth = sum(new for new, _old in pairs) / sum(old for _new, old in pairs)
        out["last year"] = [value * growth for value in year]
        if "recent weeks" in out:
            out["both"] = [(one + two) / 2 for one, two in zip(out["recent weeks"], out["last year"])]
    return out


def fill(values):
    """A missing or excluded day gets the value of the same weekday one or two weeks before. It never looks ahead, so the
    tests stay fair. Returns the values and the days that were filled."""
    full, filled, day = dict(values), set(), min(values)
    while day < max(values):
        if day not in values:
            earlier = next((values[day - dt.timedelta(days=back)] for back in (7, 14) if day - dt.timedelta(days=back) in values), None)
            if earlier is not None:
                full[day] = earlier
                filled.add(day)
        day += dt.timedelta(days=1)
    return full, filled


def derive_forecast(raw, cfg, a, b, excluded, ndays, least=6):
    ahead = int(cfg.get("_ahead") or 28)
    values = {D(str(row["day"])[:10]): row["clicks"] or 0 for row in raw}
    if not values:
        raise ValueError("no data in this range")
    last, first = max(values), min(values)
    measured, (values, filled) = values, fill(values)
    # Stand on earlier days, forecast with only what was known then and compare with what happened.
    tests, origin = [], last - dt.timedelta(days=ahead)
    while (origin - first).days >= 27:
        span = [origin + dt.timedelta(days=n) for n in range(1, ahead + 1)]
        if all(day in values for day in span) and sum(day in filled for day in span) <= max(1, ahead // 14):
            tests.append((guesses(values, origin, ahead), sum(values[day] for day in span)))
        origin -= dt.timedelta(days=7)
    now = guesses(values, last, ahead)
    methods = [name for name in now if sum(name in found for found, _actual in tests) >= least]
    if not methods:
        raise ValueError(f"not enough history to test a forecast of {ahead} days: it needs {28 + ahead + 7 * (least - 1)} days or more with no gaps, and 15 months or more to use last year")
    fair = [(found, actual) for found, actual in tests if actual and all(sum(found.get(name, [0])) > 0 for name in methods)]
    if len(fair) < least:
        raise ValueError("too few earlier periods with clicks to test a forecast against")
    error = {name: statistics.mean(abs(sum(found[name]) / actual - 1) for found, actual in fair) for name in methods}
    best = min(methods, key=error.get)
    ratios = sorted(actual / sum(found[best]) for found, actual in fair)
    total = sum(now[best])
    if not total:
        raise ValueError(f"there were no clicks in the 28 days up to {last}, so there is nothing to forecast from")
    # Each way as far as the worst miss, and at least as far as what the other methods say.
    low, high = min(ratios + [sum(now[name]) / total for name in methods]), max(ratios + [sum(now[name]) / total for name in methods])
    out = []
    for n in range(0, ahead, 7):
        part = now[best][n:n + 7]
        out.append({"from": str(last + dt.timedelta(days=n + 1)), "to": str(last + dt.timedelta(days=n + len(part))), "clicks": round(sum(part)), "low": round(sum(part) * low), "high": round(sum(part) * high)})
    out.append({"from": out[0]["from"], "to": out[-1]["to"] + " (total)", "clicks": round(total), "low": round(total * low), "high": round(total * high)})
    before = [measured.get(last - dt.timedelta(days=n)) for n in range(ahead)]
    notes = [f"method: {best}. It was the closest of {len(methods)} on {len(fair)} earlier periods of {ahead} days, with an average error of {error[best]:.1%} ("
             + ", ".join(f"{name} {error[name]:.1%}" for name in methods) + ")",
             "for the next period they say: " + ", ".join(f"{name} {sum(now[name]):,.0f}" for name in methods),
             "low and high cover the worst miss in those tests and what the other methods say. They're not a promise, and the periods overlap so there are fewer real tests than it looks",
             (f"the clicks are Google's full totals, from {first}, so they're higher than in reports that only have the queries Google names" if raw[0]["source"] == TOTALS else "the clicks are from the site table; from the API that is only the queries Google names, so run GSC-setup/basic_totals.py for the full ones up to the latest day"),
             "it assumes that things carry on as they are: it can't see an update, a release or a tracking fault coming"]
    if None not in before:
        notes.append(f"the {ahead} days before had {sum(before):,} clicks")
    then = [[values.get(last + dt.timedelta(days=n - 364)) for n in span] for span in (range(1, ahead + 1), range(1 - ahead, 1))]
    if None not in then[0] + then[1] and sum(then[1]):
        moved = sum(then[0]) / sum(then[1])
        notes.append(f"last year, clicks in these same {ahead} days were {100 * (moved - 1):+.0f}% against the {ahead} days before them, so think about whether your season repeats")
    if filled:
        notes.append(f"{len(filled)} days with no data or excluded were filled with the same weekday from the weeks before: {', '.join(str(day) for day in sorted(filled)[:5])}" + (" and more" if len(filled) > 5 else ""))
    if "last year" not in methods:
        notes.append("CHECK: there's too little history to use last year, or a gap in it, so it can't know about seasons")
    if a and last < a[1]:
        behind, skipped = (a[1] - last).days, " that isn't left out" if any(str(last) < str(day)[:10] <= str(a[1]) for day in excluded or ()) else ""
        notes.insert(0, f"CHECK: the last day with data{skipped} is {last}, {behind} day{'' if behind == 1 else 's'} before the end you asked for ({a[1]}). The forecast starts the day after it, so it's for {out[0]['from']} to {out[-2]['to']}")
    return out, notes


def plan_forecast(cfg, start, end, compare, opts):
    a = (D(start), D(end))
    if a[1] < a[0]:
        raise ValueError("end is before start")
    if opts.get("days") is not None and opts["days"] < 1:
        raise ValueError("--days needs to be 1 or more")
    return [("", a, a)]


# ---------- topics ----------

STOP = set("a an the and or of for to in on at by with from is are was be do does did can could should would will what how why when where who which i you my your me it its this that "
           "vs versus near best top not no de la le el en und der die das".split())
# These only mean something next to another word, such as sit up.
WEAK = set("up ups out off one two all new get day set buy sale cheap price use used using".split())
TOPICS, SAMPLE = 30, 50000


def topics_sql(cfg, d, a, b, excluded, st):
    return (f"SELECT query, {R._period_col(d, a)} AS period, SUM(clicks) AS clicks, SUM(impressions) AS impressions, {R.positions('sum_top_position')} FROM {d.table(SITE)} "
            f"WHERE {R._common(cfg, d, a, b, excluded, st)} AND {named(d)} GROUP BY 1, 2")


def fold(word):
    """A plural becomes its singular, so boots and boot are one topic."""
    return word[:-3] + "y" if word.endswith("ies") and len(word) > 4 else word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def phrases(query):
    """{folded phrase: as written} for the single words and the pairs of neighbours that carry meaning."""
    words = [(fold(word), word) for word in re.findall(r"[^\W_]+", query.lower())]
    found = {(one,): written for one, written in words if one not in STOP and written not in STOP and not one.isdigit() and len(one) > 1}
    for (one, first), (two, second) in zip(words, words[1:]):
        if (one,) in found and (two,) in found:
            found[one, two] = f"{first} {second}"
    return {phrase: written for phrase, written in found.items() if len(phrase) == 2 or (len(written) > 2 and written not in WEAK)}


def find_topics(weights, count=TOPICS, generic=.25):
    """Picks the phrase that covers the most impressions, takes its queries out and starts again. A word in more than a
    quarter of everything says what the site is about and not what the topic is, so it only counts as part of a pair."""
    sample = sorted(weights, key=lambda query: -weights[query])[:SAMPLE]
    held, members, spelling = {}, {}, {}
    for query in sample:
        held[query] = phrases(query)
        for phrase, written in held[query].items():
            members.setdefault(phrase, set()).add(query)
            tally = spelling.setdefault(phrase, {})
            tally[written] = tally.get(written, 0) + weights[query]
    total = sum(weights[query] for query in sample)
    size = {phrase: sum(weights[query] for query in found) for phrase, found in members.items()}
    size = {phrase: value for phrase, value in size.items() if len(members[phrase]) >= 3 and (len(phrase) == 2 or value <= generic * total)}
    chosen, left, many = [], set(sample), {phrase: len(members[phrase]) for phrase in size}
    while size and len(chosen) < count:
        phrase = max(size, key=lambda item: (size[item] * (1.5 if len(item) == 2 else 1), item))
        if size[phrase] <= 0:
            break
        if many[phrase] < 3:            # a bigger topic has taken its queries
            del size[phrase]
            continue
        chosen.append((phrase, max(spelling[phrase], key=spelling[phrase].get)))
        for query in members[phrase] & left:
            left.discard(query)
            for other in held[query]:
                if other in size:
                    size[other] -= weights[query]
                    many[other] -= 1
        del size[phrase]
    return chosen


def topic_names(weights):
    """{query: its topic} for {query: impressions}."""
    chosen, out = find_topics(weights), {}
    for query in weights:
        found = phrases(query)
        out[query] = next((written for phrase, written in chosen if phrase in found), "(no topic)")
    return out


def derive_topics(raw, cfg, a, b, excluded, ndays):
    if not raw:
        raise ValueError("no named queries in these periods")
    brand, weights = re.compile(brand_of(cfg)) if brand_of(cfg) else None, {}
    for row in raw:
        if not (brand and brand.search(row["query"])):
            weights[row["query"]] = weights.get(row["query"], 0) + (row["impressions"] or 0)
    names, topic_of, sums, held = topic_names(weights), {}, {}, {}
    for row in raw:
        query = row["query"]
        if query not in topic_of:
            topic_of[query] = names.get(query, "(brand)")
            held.setdefault(topic_of[query], []).append(query)
        cell = sums.setdefault((topic_of[query], row["period"]), [0, 0, 0.0, 0])
        for index, value in enumerate((row["clicks"], row["impressions"], row["position_sum"], R.placed(row))):
            cell[index] += value or 0
    rows = R.change_rows([{"topic": topic, "period": period, "clicks": cell[0], "impressions": cell[1], "position_sum": cell[2], "placed": cell[3]} for (topic, period), cell in sums.items()], "topic", ndays.get(SITE, {}))
    for row in rows:
        examples = sorted(held[row["topic"]], key=lambda query: (-weights.get(query, 0), query))[:3]
        row.update(queries=len(held[row["topic"]]), examples=" | ".join(examples))
    return rows, R.day_notes(ndays, a, b, excluded, SITE) + [NAMED_NOTE,
                 "each query is in one topic, so the rows add up. The topics come from words that are often in your queries, so read the examples and put the good ones in query_groups to keep them fixed"]


# ---------- query types ----------

QUERY_TYPES = {
    "order": ["follow_up", "local", "buying", "comparison", "question"],
    "patterns": {
        "follow_up": R.CONVERSATIONAL["follow_up"],
        "local": r"\b(near me|near by|nearby|open now|opening (times|hours)|directions to)\b",
        "buying": r"\b(buy|prices?|pricing|costs?|cheap|cheapest|deals?|discount|coupon|voucher|sale|order|delivery|in stock|free trial)\b",
        "comparison": r"\b(best|top|vs|versus|compare|compared|comparison|reviews?|alternatives?|difference between|better than)\b",
        "question": R.CONVERSATIONAL["question"],
    },
    "other": "other",
}


def query_types(cfg):
    grouping = {key: value for key, value in (cfg.get("query_types") or {}).items() if not key.startswith("_")} or QUERY_TYPES
    if not isinstance(grouping.get("order"), list) or not isinstance(grouping.get("patterns"), dict):
        raise ValueError('query_types in the config needs "order" (a list of names) and "patterns" (a regex for each name)')
    if brand_of(cfg) and "brand" not in grouping["order"]:
        grouping = dict(grouping, order=["brand"] + grouping["order"], patterns=dict(grouping["patterns"], brand=brand_of(cfg)))
    return grouping


def query_types_sql(cfg, d, a, b, excluded, st):
    case = R.query_group_case(dict(cfg, query_groups={"types": query_types(cfg)}), d, "types")
    return (f"SELECT {case} AS query_type, {R._period_col(d, a)} AS period, SUM(clicks) AS clicks, SUM(impressions) AS impressions, {R.positions('sum_top_position')} "
            f"FROM {d.table(SITE)} WHERE {R._common(cfg, d, a, b, excluded, st)} GROUP BY 1, 2")


def derive_query_types(raw, cfg, a, b, excluded, ndays):
    rows = R.change_rows(raw, "query_type", ndays.get(SITE, {}))
    shown = sum(row["impressions_per_day_now"] for row in rows if row["query_type"] != "anonymised")
    for row in rows:
        row["impression_share_pct"] = R.pct(row["impressions_per_day_now"], shown, 1) if row["query_type"] != "anonymised" else None
    return rows, R.day_notes(ndays, a, b, excluded, SITE) + [
        "the types come from the words in the query and the first one that matches wins, in this order: " + ", ".join(query_types(cfg)["order"]),
        "it's a set of English patterns and not a model: other means that no pattern matched. impression_share_pct is of the named queries"]


# ---------- how much the named queries cover ----------

def local_days(table):
    return lambda cfg, d, a, b, excluded, st: (f"SELECT '{table}' AS source_table, {R._period_col(d, a)} AS period, COUNT(DISTINCT data_date) AS days FROM {d.table(table)} "
                                               f"WHERE {R._common(cfg, d, a, b, excluded, st)} GROUP BY 2")


def has_table(cfg, table):
    path = os.path.join(ROOT, cfg.get("sqlite_db", "GSC-setup/gsc.db"))
    if not os.path.exists(path):
        return False
    db = sqlite3.connect(path)
    try:
        return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone())
    finally:
        db.close()


def coverage_sql(cfg, d, a, b, excluded, st):
    """A day that was downloaded and has no named query counts as 0. A day that was never downloaded is left out."""
    where = R._common(cfg, d, a, a, excluded, st)
    log = (f"SELECT DISTINCT data_date AS pulled FROM import_log WHERE table_name = {d.string(SITE)} AND site_url = {d.string(cfg['site_url'])} AND search_type IN ({d.string(st)}, 'ALL')"
           if has_table(cfg, "import_log") else "SELECT NULL AS pulled")
    use = "named_day IS NOT NULL OR pulled IS NOT NULL"
    total = lambda column: f"COALESCE(SUM(CASE WHEN {use} THEN {column} END), 0) AS {column}"
    return (f"SELECT {d.week('day')} AS week_start, SUM(CASE WHEN {use} THEN 1 ELSE 0 END) AS days, SUM(CASE WHEN {use} THEN 0 ELSE 1 END) AS left_out, "
            f"{total('named_clicks')}, {total('all_clicks')}, {total('named_impressions')}, {total('all_impressions')} FROM "
            f"(SELECT data_date AS day, SUM(clicks) AS all_clicks, SUM(impressions) AS all_impressions FROM {d.table(TOTALS)} WHERE {where} GROUP BY 1) t LEFT JOIN "
            f"(SELECT data_date AS named_day, SUM(CASE WHEN {named(d)} THEN clicks ELSE 0 END) AS named_clicks, SUM(CASE WHEN {named(d)} THEN impressions ELSE 0 END) AS named_impressions "
            f"FROM {d.table(SITE)} WHERE {where} GROUP BY 1) n ON named_day = day LEFT JOIN ({log}) p ON pulled = day GROUP BY 1 ORDER BY 1")


def derive_coverage(raw, cfg, a, b, excluded, ndays):
    left_out = sum(row["left_out"] for row in raw)
    raw = [row for row in raw if row["days"]]
    if not raw:
        raise ValueError("no day has both the full totals and your queries: run GSC-setup/basic_totals.py and basic_gsc_pull.py for the same days")
    out = [{"week_start": str(row["week_start"])[:10], "days": row["days"], "named_clicks": row["named_clicks"], "all_clicks": row["all_clicks"], "named_click_pct": R.pct(row["named_clicks"], row["all_clicks"], 1),
            "named_impressions": row["named_impressions"], "all_impressions": row["all_impressions"], "named_impression_pct": R.pct(row["named_impressions"], row["all_impressions"], 1)} for row in raw]
    total = [sum(row[name] or 0 for row in raw) for name in ("named_clicks", "all_clicks", "named_impressions", "all_impressions")]
    return out, [f"named queries are {R.pct(total[0], total[1], 1)}% of clicks and {R.pct(total[2], total[3], 1)}% of impressions; Google hides the rest because too few people searched for them, and on a very big site the API's row limit cuts some as well",
                 "if the share moves, a change in the query reports can be a change in what Google names and not in your traffic"] + (
                 [f"CHECK: {left_out} days have full totals but their queries were never downloaded, so they are left out"] if left_out else [])


# ---------- index status ----------

SAME_CHECK = 28                                 # days between two checks that can still be held next to each other


def index_sql(cfg, d, a, b, excluded, st):
    return (f"SELECT i.*, COALESCE(c.clicks, 0) AS clicks, COALESCE(c.impressions, 0) AS impressions FROM {INDEX} i LEFT JOIN (SELECT url AS clicked, SUM(clicks) AS clicks, SUM(impressions) AS impressions "
            f"FROM {URL} WHERE {R._common(cfg, d, a, a, excluded, st)} GROUP BY 1) c ON c.clicked = i.url WHERE i.site_url = {d.string(cfg['site_url'])}")


def pages_checked(cfg, d, a, b, excluded, st):
    return f"SELECT '{INDEX}' AS source_table, 'now' AS period, COUNT(*) AS days FROM {INDEX} WHERE site_url = {d.string(cfg['site_url'])}"


def index_days(cfg, d, a, b, excluded, st):
    return f"{pages_checked(cfg, d, a, b, excluded, st)}\n UNION ALL \n{R.page_days_sql(cfg, d, a, excluded, st)}"


def problem(row):
    """What is wrong with a page in the index check, or an empty string."""
    if row["verdict"] != "PASS":
        declared = row["user_canonical"]
        if declared and declared.rstrip("/") != row["url"].rstrip("/"):
            return "its canonical is another page"
        return "Google chose another page" if row["google_canonical"] and row["google_canonical"].rstrip("/") != row["url"].rstrip("/") else "not indexed"
    if row["google_canonical"] and row["google_canonical"].rstrip("/") != row["url"].rstrip("/"):
        return "Google chose another page"
    return ""


def derive_index(raw, cfg, a, b, excluded, ndays):
    if not raw:
        raise ValueError("no pages checked for this property: run GSC-setup/basic_index_check.py")
    states, listed, host, measured = {}, [], cfg.get("host", ""), R.has_page_data(ndays)
    fine = {}
    for row in raw:
        if not problem(row):
            fine.setdefault(lists.url_key(row["url"], host), []).append(row)

    def fine_elsewhere(row):
        """Whether another spelling of the page is in the index and takes the place of this one. An older check says nothing about today, and
        an address with an error of its own that Google shows more than the other one is a problem."""
        chosen = row["google_canonical"] or ""
        swapped = lists.url_key(chosen, host) == lists.url_key(row["url"], host) if chosen not in ("", row["url"]) else row["coverage_state"] == "Page with redirect"
        since = str(dt.date.fromisoformat(row["checked_at"][:10]) - dt.timedelta(days=SAME_CHECK))
        return any(other["checked_at"][:10] >= since and (swapped or measured and row["impressions"] <= other["impressions"]) for other in fine.get(lists.url_key(row["url"], host), ()))
    for row in raw:
        state = states.setdefault(row["coverage_state"] or "(no state)", [0, 0, 0])
        state[0] += 1
        state[1] += row["clicks"]
        state[2] += problem(row) != ""
        if problem(row):
            listed.append(row)
    out = [{"level": "state", "key": state, "pages": count, "problem": f"{bad} of {count}" if bad else "", "clicks": clicks if measured else None} for state, (count, clicks, bad) in sorted(states.items(), key=lambda item: -item[1][0])]
    listed.sort(key=lambda row: (-row["clicks"], -row["impressions"], row["url"]))
    out += [{"level": "page", "key": row["url"], "pages": 1, "problem": problem(row), "clicks": row["clicks"] if measured else None, "impressions": row["impressions"] if measured else None, "state": row["coverage_state"], "last_crawl": (row["last_crawl"] or "")[:10],
             "fetch": row["page_fetch_state"], "robots_txt": row["robots_txt_state"], "page_canonical": row["user_canonical"], "google_canonical": row["google_canonical"], "in_sitemap": row["in_sitemap"],
             "another_spelling_is_fine": "yes" if fine_elsewhere(row) else "no"} for row in listed]
    checked = sorted(row["checked_at"][:10] for row in raw)
    return out, [f"{len(listed)} of the {len(raw)} pages checked have a problem; the checks are from {checked[0]} to {checked[-1]}, and it's only the pages you checked and not the whole site",
                 "clicks and impressions are for your dates. Not indexed is right for some pages, such as redirects, duplicates and pages you marked noindex",
                 "another_spelling_is_fine is yes when Google has the same address in its index with https, http or a slash at the end, from a check that isn't much older, and this one was swapped for it or isn't shown more"]


MAKE_TOTALS, MAKE_INDEX = "GSC-setup/basic_totals.py", "GSC-setup/basic_index_check.py"
LOCAL_SCRIPTS = {TOTALS: MAKE_TOTALS, INDEX: MAKE_INDEX, "index_history": MAKE_INDEX, "sitemap_pages": MAKE_INDEX, "sitemap_status": MAKE_INDEX}
CURRENT_ONLY = ("ctr_curve", "ctr_gap", "near_page_one", "page_queries", "fading_pages", "page_switching", "new_pages", "forecast", "coverage", "index_status")

R.REPORTS.update({
    "ctr_curve": Report(ctr_sql, R.from_positions(derive_ctr_curve), "your own click rate at each position, without brand queries", plan=only_current, table=URL, days=R.days_with_places),
    "ctr_gap": Report(ctr_sql, R.from_positions(derive_ctr_gap), "pages and queries with fewer clicks than your own click rate for their position, and what moving up could bring", plan=only_current, table=URL, days=R.days_with_places),
    "near_page_one": Report(ctr_sql, R.from_positions(derive_near_page_one), "queries just off page one and the clicks they would bring around position 8, at your own click rate", plan=only_current, table=URL, days=R.days_with_places),
    "page_queries": Report(ctr_sql, R.from_positions(derive_page_queries, 0), "the queries that bring each page the most clicks", plan=only_current, table=URL, days=R.days_with_places),
    "fading_pages": Report(fading_sql, derive_fading, "pages that have been losing clicks for months since their best 12 weeks (give it 15 months or more)", plan=plan_fading, table=URL, days=fading_days),
    "page_switching": Report(switching_sql, derive_switching, "queries where Google keeps changing which of your pages it shows", plan=only_current, table=URL),
    "new_pages": Report(new_pages_sql, derive_new_pages, "how new pages grow, week by week since they were first seen", plan=only_current, table=URL, days=new_pages_days),
    "forecast": Report(forecast_sql, derive_forecast, "clicks for the next --days days (28), with a range from testing the method on your own past", grain="day", plan=plan_forecast),
    "topics": Report(topics_sql, derive_topics, "change by topic, with the topics found in your queries for you"),
    "query_types": Report(query_types_sql, derive_query_types, "change by type of query: brand, question, comparison, buying, local, follow-up"),
    "coverage": Report(coverage_sql, derive_coverage, "how much of your clicks and impressions the named queries hold, by week (local copy; needs basic_totals.py)", plan=only_current, table=TOTALS, days=local_days(TOTALS), local=True),
    "index_status": Report(index_sql, derive_index, "which of the pages you checked are indexed, and the ones with a problem (local copy; needs basic_index_check.py)", plan=only_current, table=INDEX, days=index_days, local=True),
})
