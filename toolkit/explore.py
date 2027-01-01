"""Everything about one page or one search that needs the rest of the site to compare with. The other panels of the explorers are the
normal reports with a filter on them. The reports register themselves in reports.REPORTS."""
from . import insights as I
from . import reports as R
from . import scenarios as S
from .reports import NAMED_NOTE, URL, Report, named, same_page

LEAST, LISTED = 10, 25


def this_page(cfg):
    return cfg["_part"]["page"].split("#")[0]


def this_query(cfg):
    return R.typed(cfg["_part"]["query"])


def one_period(cfg, start, end, compare, opts):
    if opts.get("search_type") in R.NO_QUERIES:
        raise ValueError("Discover and Google News have no searches")
    return I.only_current(cfg, start, end, compare, opts)


def expected_sql(cfg, d, a, b, excluded, st):
    return I.ctr_sql(cfg, d, a, b, excluded, st)


def derive_expected(raw, cfg, a, b, excluded, ndays):
    """The clicks a page gets for each search against what your other searches get at that position."""
    cells, _rows = I.ctr_cells(raw)
    mine = [row for row in I.by_page_and_query(raw) if row["url"] == this_page(cfg)]
    if not mine:
        raise ValueError(f"no named searches with {LEAST} impressions or more for this page" + (", and brand searches are left out" if I.brand_of(cfg) and not I.brand_wanted(cfg) else ""))
    out, known = [], [0, 0, 0.0]
    for row in sorted(mine, key=lambda row: (-row["impressions"], row["query"])):
        clicks, shown, place = row["clicks"] or 0, row["impressions"], S.position(row)
        rate = S.rate_at(S.without(cells, row), place)
        if rate is not None:
            known = [known[0] + clicks, known[1] + shown, known[2] + rate * shown]
        out.append({"level": "query", "query": row["query"], "clicks": clicks, "impressions": shown, "position": round(place, 1), "ctr": round(clicks / shown, 4),
                    "expected_ctr": None if rate is None else round(rate, 4), "expected_clicks": None if rate is None else round(rate * shown, 1)})
    total = {"level": "page", "query": None, "clicks": known[0], "impressions": known[1], "position": None, "ctr": round(known[0] / known[1], 4) if known[1] else None,
             "expected_ctr": round(known[2] / known[1], 4) if known[1] else None, "expected_clicks": round(known[2], 1) if known[1] else None}
    return [total, *out[:LISTED]], [I.brand_note(cfg), NAMED_NOTE, "expected is your own click rate at that position from your other searches, and it's empty where you have too few near it. The row for the page only adds up the searches that have one",
                                    *([f"the {LISTED} searches with the most impressions are listed"] if len(out) > LISTED else [])]


def derive_expected_if_known(raw, cfg, a, b, excluded, ndays):
    """The same, unless most of this page's own impressions have no position, whatever the rest of the site has."""
    mine = [row for row in raw if row["url"].split("#")[0] == this_page(cfg)]
    every, known = (sum(row[name] or 0 for row in mine) for name in ("all_impressions", "impressions"))
    if known < R.MOSTLY * every:
        raise ValueError(f"{'only ' + format(100 * known / every, '.1f') + '%' if known else 'none'} of this page's impressions have a position in your data, and this needs {R.MOSTLY:.0%}")
    return R.from_positions(derive_expected)(raw, cfg, a, b, excluded, ndays)


def competing_sql(cfg, d, a, b, excluded, st):
    where, mine = R._common(cfg, d, a, a, excluded, st) + f" AND {named(d)}", same_page(d, this_page(cfg))
    return (f"SELECT url, query, SUM(clicks) AS clicks, SUM(impressions) AS impressions, {R.positions('sum_position')} FROM {d.table(URL)} WHERE {where} "
            f"AND query IN (SELECT query FROM {d.table(URL)} WHERE {where} AND {mine} GROUP BY query HAVING SUM(impressions) >= {LEAST}) GROUP BY 1, 2")


def derive_competing(raw, cfg, a, b, excluded, ndays):
    """Your other pages that show for the searches of this one."""
    rows = I.by_page_and_query([row for row in raw if row["impressions"]])
    own = {row["query"]: row for row in rows if row["url"] == this_page(cfg)}
    pages = {}
    for row in rows:
        if row["url"] != this_page(cfg) and row["impressions"] >= LEAST:
            pages.setdefault(row["url"], []).append(row)
    out = []
    for page, shared in pages.items():
        shown = sum(row["impressions"] for row in shared)
        biggest = max(shared, key=lambda row: (row["impressions"], row["query"]))
        spot = R.average({"position_sum": sum(row["position_sum"] or 0 for row in shared), "placed": sum(R.placed(row) for row in shared)})
        out.append({"page": page, "shared_searches": len(shared), "clicks": sum(row["clicks"] or 0 for row in shared), "impressions": shown, "position": None if spot is None else round(spot, 1),
                    "ahead_on": sum(None not in (one := (R.average(row), R.average(own[row["query"]]))) and one[0] < one[1] for row in shared), "biggest_search": biggest["query"]})
    out.sort(key=lambda row: (-row["impressions"], row["page"]))
    return out[:LISTED], ["your other pages with impressions for the same searches as this one. ahead_on is how many of those searches the other page has the better average position for",
                          "two pages for one search is normal. It's only a problem if they keep swapping (page_switching) or the wrong one leads", NAMED_NOTE]


def related_sql(cfg, d, a, b, excluded, st):
    where, query = R._common(cfg, d, a, a, excluded, st) + f" AND {named(d)}", d.string(this_query(cfg))
    return (f"SELECT query, COUNT(DISTINCT url) AS pages, SUM(clicks) AS clicks, SUM(impressions) AS impressions, {R.positions('sum_position')} FROM {d.table(URL)} WHERE {where} AND query <> {query} "
            f"AND url IN (SELECT url FROM {d.table(URL)} WHERE {where} AND query = {query} GROUP BY url HAVING SUM(impressions) >= {LEAST}) GROUP BY 1 HAVING SUM(impressions) >= {LEAST}")


def derive_related(raw, cfg, a, b, excluded, ndays):
    """Other searches that the same pages show for."""
    out = [{"query": row["query"], "clicks": row["clicks"] or 0, "impressions": row["impressions"], "position": None if R.average(row) is None else round(R.average(row), 1), "shared_pages": row["pages"]} for row in raw]
    out.sort(key=lambda row: (-row["impressions"], row["query"]))
    return out[:LISTED], ["other searches that show the same pages of yours as this one", NAMED_NOTE]


def index_sql(cfg, d, a, b, excluded, st):
    return f"SELECT * FROM {d.table(I.INDEX)} WHERE site_url = {d.string(cfg['site_url'])} AND {same_page(d, this_page(cfg))}"


def derive_page_index(raw, cfg, a, b, excluded, ndays):
    if not raw:
        raise ValueError("this page hasn't been checked: run GSC-setup/basic_index_check.py")
    row = raw[0]
    return [{"state": row["coverage_state"], "problem": I.problem(row), "last_crawl": (row["last_crawl"] or "")[:10], "fetch": row["page_fetch_state"], "page_canonical": row["user_canonical"],
             "google_canonical": row["google_canonical"], "in_sitemap": row["in_sitemap"], "checked": row["checked_at"][:10]}], ["it's how the page was on the day it was checked"]


R.REPORTS.update({
    "page_expected": Report(expected_sql, derive_expected_if_known, "one page (--page): each search's click rate against your own usual one for that position", plan=one_period, table=URL, days=R.days_with_places, needs="page"),
    "page_competing": Report(competing_sql, derive_competing, "one page (--page): your other pages that show for the same searches", plan=one_period, table=URL, needs="page"),
    "page_index": Report(index_sql, derive_page_index, "one page (--page): whether it's indexed and what Google saw (local copy; needs basic_index_check.py)", plan=lambda *asked: I.only_current(*asked), table="index_status", days=lambda *asked: I.pages_checked(*asked), local=True, needs="page"),
    "query_related": Report(related_sql, derive_related, "one search (--query): other searches that show the same pages", plan=one_period, table=URL, needs="query"),
})
CURRENT_ONLY = ("page_expected", "page_competing", "page_index", "query_related")
