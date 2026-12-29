"""What if: the clicks your searches could bring at another position or click rate, from your own numbers. Each scenario has a low and a high
figure, impressions are held still and the scenarios are never added up. The report registers itself in reports.REPORTS."""
import statistics

from . import insights as I
from . import reports as R
from .reports import NAMED_NOTE, NO_QUERIES, URL, Report, named

AIM, FROM, FELL = 8, range(11, 16), 1           # the position aimed at, the places it starts from, and the places lost before going back counts
LEAST, SURE, ENOUGH = 100, 5, 8                 # impressions of a query, expected clicks before its rate says anything, and queries for a range
LISTED = 25
TO_8, BACK, HALF = "to position 8", "back to the old position", "half the CTR gap closed"


def plan(cfg, start, end, compare, opts):
    if opts.get("search_type") in NO_QUERIES:
        raise ValueError("Discover and Google News have no positions")
    return R.plan_single(cfg, start, end, compare, opts)


def scenarios_sql(cfg, d, a, b, excluded, st):
    return (f"SELECT * FROM (SELECT url, query, {R._period_col(d, a)} AS period, SUM(clicks) AS clicks, SUM(impressions) AS impressions, SUM(sum_position) AS position_sum FROM {d.table(URL)} "
            f"WHERE {R._common(cfg, d, a, b, excluded, st)} AND sum_position IS NOT NULL AND {named(d)}{I.not_brand(cfg, d)} GROUP BY 1, 2, 3) q WHERE impressions >= {I.LEAST_QUERY_IMPRESSIONS}")


def position(row):
    return (row["position_sum"] or 0) / row["impressions"] + 1


def main_pages(rows):
    """One row for each query, for the page Google shows most, so that its clicks are never in a scenario twice."""
    main = {}
    for row in sorted(rows, key=lambda row: (-row["impressions"], row["url"])):
        main.setdefault(row["query"], row)
    return main


def usual_range(cells, curve, rows):
    """How far your own queries are from your curve: the lower and the upper quarter, as a share of what their position should bring.
    A query with most of the impressions at its place makes the curve there, so it's always close to it and says nothing."""
    expected = [(row["clicks"] or 0, row["impressions"] * I.expected_rate(cells, curve, position(row))) for row in rows if row["impressions"] <= cells[I.place(row)][1] / 2]
    shares = [clicks / clicks_expected for clicks, clicks_expected in expected if clicks_expected >= SURE]
    if len(shares) < ENOUGH:
        raise ValueError(f"a low and a high figure need {ENOUGH} queries that should get {SURE} clicks or more, and there are {len(shares)}. Use more days")
    low, _middle, high = statistics.quantiles(shares, n=4)
    return low, high


def derive_scenarios(raw, cfg, a, b, excluded, ndays):
    now, before = (I.by_page_and_query([row for row in raw if row["period"] == period]) for period in ("now", "prev"))
    cells, rows = I.ctr_cells(now)
    curve = I.never_rising(cells)
    low, high = usual_range(cells, curve, rows)
    then, found, unknown = main_pages(before), {TO_8: [], BACK: [], HALF: []}, 0

    def add(scenario, row, target, rates):
        clicks, impressions = row["clicks"] or 0, row["impressions"]
        brings = [max(clicks, impressions * min(rate, 1)) for rate in rates]
        if brings[1] > clicks:
            found[scenario].append({"scenario": scenario, "level": "query", "query": row["query"], "page": row["url"], "queries": 1, "impressions": impressions, "position": round(position(row), 1),
                                    "position_aimed_at": None if target is None else round(target, 1), "clicks": clicks, "clicks_low": brings[0], "clicks_high": brings[1]})

    for row in main_pages(now).values():
        if row["impressions"] < LEAST:
            continue
        old = then.get(row["query"])
        targets = [(TO_8, AIM)] if I.place(row) in FROM else []
        if old and old["impressions"] >= LEAST and position(row) - position(old) >= FELL:
            targets.append((BACK, position(old)))
        for scenario, target in targets:
            if not min(curve) - .5 <= target < max(curve) + .5:           # no query of yours is that high or that low now
                unknown += 1
                continue
            rate = I.expected_rate(cells, curve, target)
            add(scenario, row, target, (rate * low, rate * high))
    pages = {(row["url"], row["query"]): row for row in now}
    for gap in I.derive_ctr_gap(now, cfg, a, b, excluded, ndays, top=len(now))[0]:
        if gap["level"] == "query" and gap["impressions"] >= LEAST:
            row = pages[gap["page"], gap["key"]]
            others = [other for other in rows if other is not row]           # a big query with a bad click rate would pull down the curve it's held against
            others_cells = I.ctr_cells(others)[0]
            others_curve = I.never_rising(others_cells)
            try:
                shares = usual_range(others_cells, others_curve, others)
            except ValueError:
                unknown += 1
                continue
            own, expected = (row["clicks"] or 0) / row["impressions"], I.expected_rate(others_cells, others_curve, position(row))
            add(HALF, row, None, [own + (expected * share - own) / 2 for share in shares])
    out = []
    for scenario, entries in found.items():
        entries.sort(key=lambda row: (row["clicks"] - row["clicks_high"], row["query"], row["page"]))
        total = {name: sum(row[name] for row in entries) for name in ("queries", "impressions", "clicks", "clicks_low", "clicks_high")}
        for row in [{"scenario": scenario, "level": "all", "query": None, "page": None, "position": None, "position_aimed_at": None, **total}, *entries[:LISTED]]:
            out.append({**{name: row[name] for name in ("scenario", "level", "query", "page", "queries", "impressions", "position", "position_aimed_at", "clicks")},
                        "clicks_low": round(row["clicks_low"], 1), "clicks_high": round(row["clicks_high"], 1),
                        "extra_low": round(row["clicks_low"] - row["clicks"], 1), "extra_high": round(row["clicks_high"] - row["clicks"], 1)})
    days = ndays.get(URL, {}).get("now", 0)
    return out, ["these are what-ifs and not forecasts. Impressions are held still at what they are now, although a page that moves up is usually shown more",
                 "don't add the scenarios up, because one query can be in more than one of them",
                 f"clicks are for the whole period ({days} days with data). The rate for a position is your own click rate there now, and low and high are the lower and upper quarter of how your own queries do against it ({low:.0%} and {high:.0%}). A query never does worse than now",
                 f"to position 8 starts from places {FROM[0]} to {FROM[-1]}, and back to the old position takes the queries that are {FELL} place or more below the comparison period. Both need {LEAST} impressions or more",
                 "half the CTR gap closed takes the queries that ctr_gap lists. Some searches never get many clicks, so look at the results page first",
                 *([f"{unknown} left out, because you have too few other queries at the position to compare with"] if unknown else []),
                 *([f"the {LISTED} biggest queries of each are listed, and the row for all has every one"] if any(len(entries) > LISTED for entries in found.values()) else []),
                 I.brand_note(cfg), NAMED_NOTE, *R.day_notes(ndays, a, b, excluded, URL)]


R.REPORTS["traffic_scenarios"] = Report(scenarios_sql, derive_scenarios, "what if: the clicks from places 11 to 15 moving to 8, going back to the old position, or closing half the CTR gap, each with a low and a high figure", plan=plan, table=URL)
