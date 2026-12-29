"""What if: the clicks your searches could bring at another position or click rate, from your own numbers. Each scenario has a low and a high
figure, impressions are held still and the scenarios are never added up. The report registers itself in reports.REPORTS."""
import math
import statistics

from . import insights as I
from . import reports as R
from .reports import NAMED_NOTE, NO_QUERIES, URL, Report, named

AIM, FROM, FELL = 8, range(11, 16), 1           # the position aimed at, the places it starts from, and the places lost before going back counts
LEAST, SURE, ENOUGH = 100, 5, 8                 # impressions of a query, expected clicks before its rate says anything, and queries for a range
LISTED, NEAR = 25, 2                            # queries listed for each, and how many places away a click rate may come from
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


def without(cells, row):
    """The cells of everybody else, so that a query is never compared with itself."""
    at = I.place(row)
    if at not in cells:
        return cells
    rest = [whole - part for whole, part in zip(cells[at], (row["clicks"] or 0, row["impressions"], row["position_sum"] or 0))]
    return {place: cell for place, cell in {**cells, at: rest}.items() if cell[1] > 0}


def rate_at(cells, target):
    """The click rate at a position, from the places next to it only, or None. Click rates fall steeply and then flatten, so a line drawn
    over a gap would be far too high."""
    middle = math.floor(target + .5)
    near = {place: cell for place, cell in cells.items() if abs(place - middle) <= NEAR and cell[1] >= LEAST}
    return I.expected_rate(near, I.never_rising(near), target) if any(abs(place - middle) <= 1 for place in near) else None


def usual_range(cells, rows):
    """How your own queries do against the others at their position: the lower quarter, the middle and the upper quarter as a share of the
    usual click rate, and how much that differs from query to query. A query with most of the impressions at its place has nothing to be compared with."""
    shares, chance = [], []
    for row in rows:
        rate = rate_at(cells, position(row)) if row["impressions"] <= cells[I.place(row)][1] / 2 else None
        if rate and rate * row["impressions"] >= SURE:
            shares.append((row["clicks"] or 0) / (rate * row["impressions"]))
            chance.append(1 / (rate * row["impressions"]))
    if len(shares) < ENOUGH or not statistics.median(shares):
        raise ValueError(f"a low and a high figure need {ENOUGH} queries that should get {SURE} clicks or more and share their position with others, and there are {len(shares)}. More days may help")
    low, middle, high = statistics.quantiles(shares, n=4)
    return low, middle, high, max(((high - low) / 1.35) ** 2 - statistics.median(chance), .1)          # the quarters of a bell curve are 1.35 deviations apart


def own_range(cells, usual, row):
    """The low and high share for one query. The more clicks it should have had by now, the more its own click rate counts instead of the usual one:
    a query that people hardly click at 13 won't do much better than that at 8."""
    low, middle, high, differs = usual
    rate = rate_at(without(cells, row), position(row))
    due = (rate or 0) * row["impressions"]
    if not due:
        return low, high
    own = due / (due + middle / differs)
    centre = own * (row["clicks"] or 0) / due + (1 - own) * middle
    return centre * low / middle, centre * high / middle           # as wide as for any query, because its click rate may not move along with it


def derive_scenarios(raw, cfg, a, b, excluded, ndays):
    now, before = (I.by_page_and_query([row for row in raw if row["period"] == period]) for period in ("now", "prev"))
    cells, rows = I.ctr_cells(now)
    usual = usual_range(cells, rows)
    then, found = main_pages(before), {TO_8: [], BACK: [], HALF: []}
    left_out = dict.fromkeys(("unknown", "switched", "there"), 0)
    if not before:
        del found[BACK]
    pages = {}
    for row in now:
        if row["impressions"] >= LEAST:
            pages.setdefault(row["query"], []).append(row)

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
            if old["url"] == row["url"]:
                targets.append((BACK, position(old)))
            else:                                   # another page leads now, and that alone moves the position
                left_out["switched"] += 1
        for scenario, target in targets:
            if any(other is not row and position(other) < target + .5 for other in pages[row["query"]]):
                left_out["there"] += 1
                continue
            others = without(cells, row)
            around = [other for other in rows if other is not row and abs(I.place(other) - math.floor(target + .5)) <= 1]
            rate = rate_at(others, target)
            if rate is None or len(around) < I.LEAST_AROUND[0] or sum(other["impressions"] for other in around) < I.LEAST_AROUND[1]:
                left_out["unknown"] += 1
                continue
            add(scenario, row, target, [rate * share for share in own_range(cells, usual, row)])
    by_page, gone = {(row["url"], row["query"]): row for row in now}, set()
    for gap in I.derive_ctr_gap(now, cfg, a, b, excluded, ndays, top=len(now))[0]:          # the most missing clicks first
        if gap["level"] != "query" or gap["impressions"] < LEAST or gap["key"] in gone:
            continue
        gone.add(gap["key"])
        row = by_page[gap["page"], gap["key"]]
        others = [other for other in rows if other is not row]           # a big query with a bad click rate would pull down the rate it's held against
        others_cells = I.ctr_cells(others)[0]
        rate = rate_at(others_cells, position(row))
        try:
            low, _middle, high, _differs = usual_range(others_cells, others)
        except ValueError:
            rate = None
        if rate is None:
            left_out["unknown"] += 1
            continue
        own = (row["clicks"] or 0) / row["impressions"]
        add(HALF, row, None, [own + (rate * share - own) / 2 for share in (low, high)])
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
                 f"clicks are for the whole period ({days} days with data). The rate for a position is your own click rate there now, and low and high come from the lower and upper quarter of how your own queries do against it ({usual[0]:.0%} and {usual[2]:.0%}). The more clicks a query should have had, the more its own click rate counts",
                 "low and high are not limits, and one query often ends up outside them. The rows for all are safer, and the truth is usually nearer to the low figure than to the high one",
                 f"to position 8 starts from places {FROM[0]} to {FROM[-1]}, and back to the old position takes the queries that are {FELL} place or more below the comparison period. Both need {LEAST} impressions or more",
                 "half the CTR gap closed takes the queries that ctr_gap lists, with one page for each. Some searches never get many clicks, so look at the results page first",
                 *([] if before else ["there's nothing to go back to: the comparison period has no named queries"]),
                 *(f"{left_out[why]} left out, {text}" for why, text in (("unknown", "because you have too few other queries at the position to compare with"),
                   ("switched", "because Google shows another page for the query now, so the old position was another page's"), ("there", "because another page of yours is already at that position or better")) if left_out[why]),
                 *([f"the {LISTED} biggest queries of each are listed, and the row for all has every one"] if any(len(entries) > LISTED for entries in found.values()) else []),
                 I.brand_note(cfg), NAMED_NOTE, *R.day_notes(ndays, a, b, excluded, URL)]


R.REPORTS["traffic_scenarios"] = Report(scenarios_sql, derive_scenarios, "what if: the clicks from places 11 to 15 moving to 8, going back to the old position, or closing half the CTR gap, each with a low and a high figure", plan=plan, table=URL)
